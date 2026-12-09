"""Provide the ORM's `Path` model."""

import functools
import itertools
import typing as t

import folium
import googlemaps as gm
import sqlalchemy as sa
from geopy import distance as geo_distance
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta
from velofy.db import utils


def _round_location(location: dict[str, float]) -> tuple[float, float]:
    """Round a Google Maps location to 7 decimals (= about 1 cm).

    Google's coordinates have 7 decimals plus some `float` noise.
    """
    return round(location["lat"], 7), round(location["lng"], 7)


class Path(meta.Base):
    """Path between two `Address`es.

    Models the path between two `Address`es, including directions
    for a `Courier` to get from one `Address` to another.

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

    # An array of latitude-longitude pairs approximating a courier's way
    _directions: orm.Mapped[list[list[float]] | None] = orm.mapped_column(
        "directions",
        psql.JSON,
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
    )

    # == Relationships ==

    first_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        foreign_keys="[Path.first_address_id, Path.city_id]",
    )

    second_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        foreign_keys="[Path.second_address_id, Path.city_id]",
        # Both relationships copy `Address.city_id` into `.city_id`
        # => They always agree as both `Address`es are in the same `.city`
        overlaps="first_address",
    )

    # == Properties ==

    @functools.cached_property
    def waypoints(self) -> list[utils.Location]:
        """The couriers' route from `.first_address` to `.second_address`.

        The returned `Location`s all relate to `.first_address.city.southwest`.

        Cached because the underlying `._directions` never change.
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
            google_maps: whether to also query the Google Maps Directions API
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

            # If there is no `Path` in the database ...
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
            google_maps: whether to also query the Google Maps Directions API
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

    def sync_with_google_maps(self) -> None:
        """Query Google Maps for the bicycle path.

        Fills in `.bicycle_distance`, `.bicycle_duration`, and `._directions`.

        `._directions` starts and ends at Google's points on the road,
        usually a few meters from `.first_address` and `.second_address`.

        This uses the Google Maps Directions API.

        See:
            https://developers.google.com/maps/documentation/directions

        Raises:
            RuntimeError: if the route's steps do not connect or form a cycle
        """
        # Data from Google Maps may already be stored
        # => Save costs and keep the stored route
        # => Make no API call then
        # Note: `is not None` because a distance of `0` is valid, too
        if self.bicycle_distance is not None:
            return

        client = gm.Client(pkg_config.GOOGLE_MAPS_API_KEY)

        response = client.directions(
            origin=self.first_address.location.lat_lng,
            destination=self.second_address.location.lat_lng,
            mode="bicycling",
            alternatives=False,
        )

        # Without "alternatives" and "waypoints",
        # the `response` has exactly one "route" with exactly one "leg"
        # See: https://developers.google.com/maps/documentation/directions/get-directions#Legs  # noqa: E501
        route = response[0]["legs"][0]

        self.bicycle_distance = route["distance"]["value"]
        self.bicycle_duration = route["duration"]["value"]

        # Each step starts where the previous one ended
        # => The points are the first step's start plus every step's end
        steps = route["steps"]
        points = [_round_location(steps[0]["start_location"])]

        for step in steps:
            if _round_location(step["start_location"]) != points[-1]:
                msg = "a step does not start where the previous one ended"
                raise RuntimeError(msg)

            points.append(_round_location(step["end_location"]))

        # Assumption: A route optimized for travel time never runs in a cycle
        if len(set(points)) < len(points):
            msg = "the route passes a point twice"
            raise RuntimeError(msg)

        self._directions = [list(point) for point in points]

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
