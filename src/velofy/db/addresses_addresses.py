"""Provide the ORM's `GooglePath` model."""

import contextlib
import datetime as dt
import functools
import itertools
import typing as t

import folium
import requests
import sqlalchemy as sa
from geopy import distance as geo_distance
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta
from velofy.db import utils


# See: https://developers.google.com/maps/documentation/routes/compute_route_directions
_ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

# The Routes API requires a field mask => Request only the fields needed
_ROUTES_API_FIELDS = (
    "routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline"
)

# Seconds to wait for a response
_ROUTES_API_TIMEOUT = 30


def _waypoint(address: db.Address) -> dict[str, t.Any]:
    """Represent an `Address` as a waypoint for the Routes API."""
    latitude, longitude = address.location.lat_lng
    return {"location": {"latLng": {"latitude": latitude, "longitude": longitude}}}


class GooglePath(meta.Base):
    """Path between two `Address`es by Google Maps.

    Models the path between two `Address`es, including directions
    for a `Courier` to get from one `Address` to another.

    There is also `routing.Path`, which OSRM calculates on the local machine:
    It is free and fast, and even knows one-way streets.
    We use that for the simulations and always use it "on the fly",
    which means we do not need to store its instances in the database.

    In contrast, a `GooglePath` costs an API call,
    which is why we always cache it in the database to be able to re-use it.
    `GooglePlath` is the reference to benchmark OSRM against.

    As the couriers are on bicycles, the paths are modeled as
    a symmetric graph (i.e., same distance in both directions).

    Implements an association pattern between `Address` and `Address`.

    See:
        https://docs.sqlalchemy.org/en/stable/orm/basic_relationships.html#association-object
    """

    __tablename__ = "addresses_addresses"

    # == Columns ==

    first_address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    second_address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # The distance is measured in meters
    air_distance: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # The distance is measured in meters
    bicycle_distance: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
    )

    # The duration is measured in seconds
    bicycle_duration: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
    )

    # All points of Google's polyline of a courier's way
    # as an array of latitude-longitude pairs
    # Note: `none_as_null` makes `None` an SQL `NULL`, not a JSON `null`
    _directions: orm.Mapped[list[list[float]] | None] = orm.mapped_column(
        "directions",
        psql.JSON(none_as_null=True),
    )

    # When the data were fetched from Google Maps, in UTC
    fetched_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "first_address_id",
            "second_address_id",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        #
        # The two `Address`es must be in the same `.city`
        sa.ForeignKeyConstraint(
            ["first_address_id", "city_id"],
            ["addresses.id", "addresses.city_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            name="fk_addresses_addresses_to_addresses_via_first_address",
        ),
        sa.ForeignKeyConstraint(
            ["second_address_id", "city_id"],
            ["addresses.id", "addresses.city_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            name="fk_addresses_addresses_to_addresses_via_second_address",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            "first_address_id < second_address_id",
            name="distances_are_symmetric_for_bicycles",
        ),
        sa.CheckConstraint(
            """
            0 <= air_distance
            AND
            air_distance <= 20000
            """,
            name="realistic_air_distance",
        ),
        sa.CheckConstraint(
            "air_distance <= bicycle_distance",
            name="air_distance_is_shortest",
        ),
        # No lower bound needed => `air_distance_is_shortest` implies it
        sa.CheckConstraint(
            "bicycle_distance <= 25000",
            name="realistic_bicycle_distance",
        ),
        sa.CheckConstraint(
            """
            0 <= bicycle_duration
            AND
            bicycle_duration <= 3600
            """,
            name="realistic_bicycle_travel_time",
        ),
        # The data from Google Maps are either all there or all missing
        sa.CheckConstraint(
            """
            num_nulls(bicycle_distance, bicycle_duration, directions, fetched_at)
            IN (0, 4)
            """,
            name="google_data_are_complete",
        ),
        sa.CheckConstraint(
            "json_array_length(directions) >= 2",
            name="directions_have_a_start_and_an_end",
        ),
    )

    # == Relationships ==

    first_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        foreign_keys="[GooglePath.first_address_id, GooglePath.city_id]",
    )

    second_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        foreign_keys="[GooglePath.second_address_id, GooglePath.city_id]",
        # Both relationships copy `Address.city_id` into `.city_id`
        # => They always agree as both `Address`es are in the same `.city`
        overlaps="first_address",
    )

    # == Properties ==

    @functools.cached_property
    def waypoints(self) -> list[utils.Location]:
        """The couriers' route from `.first_address` to `.second_address`.

        The returned `Location`s all relate to `.first_address.city.southwest`.

        Cached until the underlying `._directions` change.
        """
        if not self._directions:
            msg = "`._directions` is not set"
            raise RuntimeError(msg)

        points = [utils.Location(*point) for point in self._directions]
        for point in points:
            point.relate_to(self.first_address.city.southwest)

        return points

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `.first_address.city.map`."""
        return self.first_address.city.map

    # == Methods ==

    @classmethod
    def from_addresses(
        cls,
        *addresses: db.Address,
        google_maps: bool = False,
    ) -> list[t.Self]:
        """Calculate pair-wise paths for `Address`es.

        This is the main constructor method for the class.

        It handles the "sorting" of the `Address`es by `.id`, which is
        the logic that enforces the symmetric graph behind the paths.

        Args:
            *addresses: to calculate the pair-wise paths for;
                must contain at least two `Address`es
            google_maps: whether to also query the Google Maps Routes API
                via `.sync_with_google_maps()`;
                by default, only the `.air_distance` is calculated with `geopy`

        Returns:
            paths
        """
        paths = []

        # All 2-tuples of `Address`es suffice as the graph is symmetric ...
        for pair in itertools.combinations(addresses, 2):
            # ... which a precedence constraint for the `.id`s enforces
            first, second = sorted(pair, key=lambda address: address.id)

            # If there is no `GooglePath` in the database ...
            path = db.session.scalars(
                sa.select(cls)
                .where(cls.first_address == first)
                .where(cls.second_address == second),
            ).first()
            # ... create a new one
            if path is None:
                air_distance = geo_distance.great_circle(
                    first.location.lat_lng,
                    second.location.lat_lng,
                )

                path = cls(
                    first_address=first,
                    second_address=second,
                    air_distance=round(air_distance.meters),
                )

                db.session.add(path)
                db.session.commit()

            paths.append(path)

        if google_maps:
            for path in paths:
                path.sync_with_google_maps()

        return paths

    @classmethod
    def from_order(cls, order: db.Order, *, google_maps: bool = False) -> t.Self:
        """Calculate the path for an `Order`.

        The path goes from the `Order.pickup_address` to the `Order.delivery_address`.

        Args:
            order: to calculate the path for
            google_maps: whether to also query the Google Maps Routes API
                via `.sync_with_google_maps()`;
                by default, only the `.air_distance` is calculated with `geopy`

        Returns:
            path
        """
        return cls.from_addresses(
            order.pickup_address,
            order.delivery_address,
            google_maps=google_maps,
        )[0]

    def expire_cache(self) -> None:
        """Remove the data from Google Maps.

        Resets `.bicycle_distance`, `.bicycle_duration`, `._directions`,
        and `.fetched_at`, so that the next `.sync_with_google_maps()`
        fetches them again.
        """
        self.bicycle_distance = None
        self.bicycle_duration = None
        self._directions = None
        self.fetched_at = None

        self._forget_waypoints()

        db.session.add(self)
        db.session.commit()

    def _forget_waypoints(self) -> None:
        """Reset the `.waypoints` after a change of the `._directions`."""
        # Without a cached value, there is nothing to delete
        with contextlib.suppress(AttributeError):
            del self.waypoints

    def sync_with_google_maps(self, *, force: bool = False) -> None:
        """Query Google Maps for the bicycle path.

        Fills in `.bicycle_distance`, `.bicycle_duration`, `._directions`,
        and `.fetched_at`.

        `._directions` holds all points of Google's polyline of the route,
        which starts and ends at Google's points on the road,
        usually a few meters from `.first_address` and `.second_address`.

        This uses the "computeRoutes" method of the Google Maps Routes API.
        A failed request raises a `requests.HTTPError`.

        See:
            https://developers.google.com/maps/documentation/routes/compute_route_directions

        Args:
            force: whether to replace data that are already stored;
                they are kept if the request fails

        Raises:
            RuntimeError: if Google Maps finds no route
        """
        # Data from Google Maps may already be stored
        # => Save costs and keep the stored route
        # => Make no API call then
        # Note: `is not None` because a distance of `0` is valid, too
        if self.bicycle_distance is not None and not force:
            return

        response = requests.post(
            _ROUTES_API_URL,
            headers={
                "X-Goog-Api-Key": pkg_config.GOOGLE_MAPS_API_KEY,
                "X-Goog-FieldMask": _ROUTES_API_FIELDS,
            },
            json={
                "origin": _waypoint(self.first_address),
                "destination": _waypoint(self.second_address),
                "travelMode": "BICYCLE",
            },
            timeout=_ROUTES_API_TIMEOUT,
        )
        response.raise_for_status()

        # Without "computeAlternativeRoutes", there is at most one route
        routes = response.json().get("routes")
        if not routes:
            msg = "Google Maps found no route"
            raise RuntimeError(msg)

        route = routes[0]

        # The JSON omits fields with default values (e.g., a distance of `0`)
        self.bicycle_distance = route.get("distanceMeters", 0)

        # The duration is a string with seconds (e.g., "596s")
        duration = route.get("duration", "0s")
        self.bicycle_duration = round(float(duration.removesuffix("s")))

        points = utils.decode_polyline(route["polyline"]["encodedPolyline"])
        self._directions = [list(point) for point in points]

        self._forget_waypoints()

        self.fetched_at = dt.datetime.now(dt.UTC).replace(tzinfo=None)

        db.session.add(self)
        db.session.commit()

    def draw(  # noqa: PLR0913  # pragma: no cover
        self,
        *,
        reverse: bool = False,
        start_tooltip: str = "Start",
        end_tooltip: str = "End",
        start_color: str = "green",
        end_color: str = "red",
        path_color: str = "black",
    ) -> folium.Map:
        """Draw the `.waypoints` from `.first_address` to `.second_address`.

        Args:
            reverse: by default, `.first_address` is used as the start;
                set to `True` to make `.second_address` the start
            start_tooltip: text shown on marker at the path's start
            end_tooltip: text shown on marker at the path's end
            start_color: `folium` color for the path's start
            end_color: `folium` color for the path's end
            path_color: `folium` color along the path, which
                is the line between the `.waypoints`

        Returns:
            `.map` for convenience in interactive usage
        """
        # Without `self._directions` synced from Google Maps,
        # the `.waypoints` are not available
        self.sync_with_google_maps()

        # First, plot the couriers' path between the start and end locations,
        # so that it is below the `folium.Circle`s
        line = folium.PolyLine(
            locations=(
                self.first_address.location.lat_lng,
                *(point.lat_lng for point in self.waypoints),
                self.second_address.location.lat_lng,
            ),
            color=path_color,
            weight=2,
        )
        line.add_to(self.map)

        # Draw the path's start and end locations, possibly reversed,
        # on top of the couriers' path

        if reverse:
            start, end = self.second_address, self.first_address
        else:
            start, end = self.first_address, self.second_address

        start.draw(
            radius=5,
            color=start_color,
            fill_color=start_color,
            fill_opacity=1,
            tooltip=start_tooltip,
        )
        end.draw(
            radius=5,
            color=end_color,
            fill_color=end_color,
            fill_opacity=1,
            tooltip=end_tooltip,
        )

        return self.map
