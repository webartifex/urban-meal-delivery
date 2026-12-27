"""Provide the ORM's `City` model."""

import functools
import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config
from velofy import db
from velofy import routing
from velofy.db import meta
from velofy.db import utils


class City(meta.Base):
    """A city in which the platform operates."""

    __tablename__ = "cities"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        autoincrement=False,  # because the IDs come from the original data
    )

    name: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=10),
    )

    kml: orm.Mapped[str] = orm.mapped_column(
        sa.UnicodeText,
    )

    # -- Viewport --

    center_latitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    center_longitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    northeast_latitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    northeast_longitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    southwest_latitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    southwest_longitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    initial_zoom: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
    )

    # == Relationships ==

    addresses: orm.Mapped[list[db.Address]] = orm.relationship(
        "Address",
        back_populates="city",
    )

    grids: orm.Mapped[list[db.Grid]] = orm.relationship(
        "Grid",
        back_populates="city",
    )

    replays: orm.Mapped[list[db.ReplaySimulation]] = orm.relationship(
        "ReplaySimulation",
        back_populates="city",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({self.name})>"

    # == Properties ==

    @functools.cached_property
    def center(self) -> utils.Location:
        """Location of the city's center.

        Cached because the underlying columns never change.
        """
        return utils.Location(self.center_latitude, self.center_longitude)

    @functools.cached_property
    def northeast(self) -> utils.Location:
        """The city's northeast corner of the Google Maps viewport.

        Cached because the underlying columns never change.
        """
        return utils.Location(self.northeast_latitude, self.northeast_longitude)

    @functools.cached_property
    def southwest(self) -> utils.Location:
        """The city's southwest corner of the Google Maps viewport.

        Cached because the underlying columns never change.
        """
        return utils.Location(self.southwest_latitude, self.southwest_longitude)

    @property
    def total_x(self) -> int:
        """The horizontal distance from the city's west to east end in meters.

        The city borders refer to the Google Maps viewport.
        """
        return self.northeast.easting - self.southwest.easting

    @property
    def total_y(self) -> int:
        """The vertical distance from the city's south to north end in meters.

        The city borders refer to the Google Maps viewport.
        """
        return self.northeast.northing - self.southwest.northing

    @functools.cached_property
    def network(self) -> routing.Network:
        """The streets of the city to find paths with OSRM.

        Cached because loading the streets takes time and memory.
        """
        return routing.Network(self.name)

    @functools.cached_property  # pragma: no cover
    def map(self) -> folium.Map:
        """A `folium.Map` aligned with the city's viewport.

        The map is mutable and changed from various locations in the code base.
        Use `.clear_map()` to start over with an empty map.
        """
        folium_map = folium.Map(
            location=[self.center_latitude, self.center_longitude],
            zoom_start=self.initial_zoom,
        )

        # Make the boxes that open after a click smaller
        # and remove the frame that the browser draws around a clicked path
        style = folium.Element("""
            <style>
                .leaflet-container .leaflet-popup-content {
                    margin: 4px 22px 4px 8px;
                    font-size: 10px;
                }
                .leaflet-container path:focus { outline: none; }
            </style>
        """)
        figure = t.cast("folium.Figure", folium_map.get_root())
        figure.header.add_child(style)

        return folium_map

    # == Methods ==

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the `.map` such that the next access creates a new one.

        Returns:
            self: enabling method chaining
        """
        # `cached_property` keeps its value in the instance's `__dict__`
        # => Removing it resets the cache
        vars(self).pop("map", None)

        return self

    def draw_restaurants(  # pragma: no cover
        self,
        *,
        order_counts: bool = False,
    ) -> folium.Map:
        """Draw all restaurants on the `.map`.

        Args:
            order_counts: show the number of orders

        Returns:
            `.map` for convenience in interactive usage
        """
        # Obtain all primary `Address`es in the city that host `Restaurant`s
        addresses = db.session.scalars(
            sa.select(db.Address).where(
                db.Address.id.in_(
                    sa.select(db.Address.primary_id)
                    .join(db.Restaurant, db.Address.id == db.Restaurant.address_id)
                    .where(db.Address.city == self)
                    .distinct(),
                ),
            ),
        ).all()

        for address in addresses:
            # Show a single restaurant's name, but only the IDs of several
            restaurants = db.session.scalars(
                sa.select(db.Restaurant)
                .join(db.Address, db.Restaurant.address_id == db.Address.id)
                .where(db.Address.primary_id == address.id),
            ).all()
            if len(restaurants) == 1:
                tooltip = f"{restaurants[0].name} (#{restaurants[0].id})"
            else:
                tooltip = "Restaurants " + ", ".join(
                    f"#{restaurant.id}" for restaurant in restaurants
                )

            if order_counts:
                # Several restaurants may share an address
                # => Count the orders of all of them
                n_orders = db.session.execute(
                    sa.select(sa.func.count(db.Order.id))
                    .join(db.Address, db.Order.pickup_address_id == db.Address.id)
                    .where(db.Address.primary_id == address.id),
                ).scalar_one()
                radius = utils.scale_radius(n_orders, utils.RADII_FOR_MANY_ORDERS)

                tooltip += f" | n_orders={n_orders}"

                address.draw(
                    radius=radius,
                    color=pkg_config.RESTAURANT_COLOR,
                    fill_color=pkg_config.RESTAURANT_COLOR,
                    fill_opacity=0.3,
                    tooltip=tooltip,
                )

            else:
                address.draw(
                    radius=1,
                    color=pkg_config.RESTAURANT_COLOR,
                    tooltip=tooltip,
                )

        return self.map

    def draw_zip_codes(self) -> folium.Map:  # pragma: no cover
        """Draw all addresses on the `.map`, colorized by their `.zip_code`.

        This does not make a distinction between restaurant and customer addresses.
        Also, due to the high memory usage, the number of orders is not calculated.

        Returns:
            `.map` for convenience in interactive usage
        """
        # First, create a color map with distinct colors for each zip code
        all_zip_codes = sorted(
            db.session.scalars(
                sa.select(db.Address.zip_code)
                .where(db.Address.city == self)
                .distinct(),
            ),
        )
        cmap = utils.make_random_cmap(len(all_zip_codes), bright=False)
        colors = {
            code: utils.rgb_to_hex(*cmap(index))
            for index, code in enumerate(all_zip_codes)
        }

        # Second, draw every address on the `.map`
        for address in self.addresses:
            # Non-primary addresses are covered by primary ones anyway
            if not address.is_primary:
                continue

            marker = folium.Circle(
                (address.latitude, address.longitude),
                color=colors[address.zip_code],
                radius=1,
            )
            marker.add_to(self.map)

        return self.map
