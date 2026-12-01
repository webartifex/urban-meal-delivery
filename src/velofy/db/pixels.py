"""Provide the ORM's `Pixel` model."""

import functools
import typing as t

import folium
import sqlalchemy as sa
import utm
from sqlalchemy import orm

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta
from velofy.db import utils


class Pixel(meta.Base):
    """A pixel in a `Grid`.

    Square pixels aggregate `Address` objects within a `City`.
    Every `Address` belongs to exactly one `Pixel` in a `Grid`.

    Every `Pixel` has a unique `n_x`-`n_y` coordinate within the `Grid`.
    """

    __tablename__ = "pixels"

    # Columns
    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
        autoincrement=True,
    )
    grid_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
        index=True,
    )
    n_x: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
        index=True,
    )
    n_y: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
        index=True,
    )

    # Constraints
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["grid_id"],
            ["grids.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("0 <= n_x", name="n_x_is_positive"),
        sa.CheckConstraint("0 <= n_y", name="n_y_is_positive"),
        # Needed by a `ForeignKeyConstraint` in `AddressPixelAssociation`.
        sa.UniqueConstraint("id", "grid_id"),
        # Each coordinate within the same `grid` is used at most once.
        sa.UniqueConstraint("grid_id", "n_x", "n_y"),
    )

    # Relationships
    grid: orm.Mapped[db.Grid] = orm.relationship(
        "Grid",
        back_populates="pixels",
    )
    addresses: orm.Mapped[list[db.AddressPixelAssociation]] = orm.relationship(
        "AddressPixelAssociation",
        back_populates="pixel",
    )
    forecasts: orm.Mapped[list[db.Forecast]] = orm.relationship(
        "Forecast",
        back_populates="pixel",
    )

    def __repr__(self) -> str:
        """Non-literal text representation."""
        return f"<{self.__class__.__name__}: ({self.n_x}|{self.n_y})>"

    # Convenience properties

    @property
    def side_length(self) -> int:
        """The length of one side of a pixel in meters."""
        return self.grid.side_length

    @property
    def area(self) -> float:
        """The area of a pixel in square kilometers."""
        return self.grid.pixel_area

    @functools.cached_property
    def northeast(self) -> utils.Location:
        """The pixel's northeast corner, relative to `.grid.city.southwest`.

        Implementation detail: This property is cached as none of the
        underlying attributes to calculate the value are to be changed.
        """
        easting, northing = (
            self.grid.city.southwest.easting + ((self.n_x + 1) * self.side_length),
            self.grid.city.southwest.northing + ((self.n_y + 1) * self.side_length),
        )
        latitude, longitude = utm.to_latlon(
            easting,
            northing,
            *self.grid.city.southwest.zone_details,
        )

        location = utils.Location(latitude, longitude)
        location.relate_to(self.grid.city.southwest)

        return location

    @functools.cached_property
    def southwest(self) -> utils.Location:
        """The pixel's southwest corner, relative to `.grid.city.southwest`.

        Implementation detail: This property is cached as none of the
        underlying attributes to calculate the value are to be changed.
        """
        easting, northing = (
            self.grid.city.southwest.easting + (self.n_x * self.side_length),
            self.grid.city.southwest.northing + (self.n_y * self.side_length),
        )
        latitude, longitude = utm.to_latlon(
            easting,
            northing,
            *self.grid.city.southwest.zone_details,
        )

        location = utils.Location(latitude, longitude)
        location.relate_to(self.grid.city.southwest)

        return location

    @functools.cached_property
    def restaurants(self) -> list["db.Restaurant"]:  # pragma: no cover
        """Obtain all `Restaurant`s in `self`."""
        return (
            db.session.query(db.Restaurant)
            .join(
                db.AddressPixelAssociation,
                db.Restaurant.address_id == db.AddressPixelAssociation.address_id,
            )
            .filter(db.AddressPixelAssociation.pixel_id == self.id)
            .all()
        )

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Shortcut to the `.city.clear_map()` method.

        Returns:
            self: enabling method chaining
        """  # noqa:D402
        self.grid.city.clear_map()
        return self

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Shortcut to the `.city.map` object."""
        return self.grid.city.map

    def draw(
        self,
        *,
        restaurants: bool = True,
        order_counts: bool = False,  # pragma: no cover
    ) -> folium.Map:
        """Draw the pixel on the `.grid.city.map`.

        Args:
            restaurants: include the restaurants
            order_counts: show the number of orders at a restaurant

        Returns:
            `.grid.city.map` for convenience in interactive usage
        """
        bounds = (
            (self.southwest.latitude, self.southwest.longitude),
            (self.northeast.latitude, self.northeast.longitude),
        )
        info_text = f"Pixel({self.n_x}|{self.n_y})"

        # Make the `Pixel`s look like a checkerboard.
        color = "#808000" if (self.n_x + self.n_y) % 2 else "#ff8c00"

        marker = folium.Rectangle(
            bounds=bounds,
            color="gray",
            opacity=0.2,
            weight=5,
            fill_color=color,
            fill_opacity=0.2,
            popup=info_text,
            tooltip=info_text,
        )
        marker.add_to(self.grid.city.map)

        if restaurants:
            # Obtain all primary `Address`es in the city that host `Restaurant`s
            # and are in the `self` `Pixel`.
            addresses = (
                db.session.query(db.Address)
                .filter(
                    db.Address.id.in_(
                        (
                            db.session.query(db.Address.primary_id)
                            .join(
                                db.Restaurant,
                                db.Address.id == db.Restaurant.address_id,
                            )
                            .join(
                                db.AddressPixelAssociation,
                                db.Address.id == db.AddressPixelAssociation.address_id,
                            )
                            .filter(db.AddressPixelAssociation.pixel_id == self.id)
                        )
                        .distinct()
                        .all(),
                    ),
                )
                .all()
            )

            for address in addresses:
                # Show the restaurant's name if there is only one.
                # Otherwise, list all the restaurants' ID's.
                restaurants_at_address = (
                    db.session.query(db.Restaurant)
                    .join(db.Address, db.Restaurant.address_id == db.Address.id)
                    .filter(db.Address.primary_id == address.id)
                    .all()
                )
                if len(restaurants_at_address) == 1:
                    restaurant = restaurants_at_address[0]
                    tooltip = f"{restaurant.name} (#{restaurant.id})"
                else:
                    ids = ", ".join(f"#{r.id}" for r in restaurants_at_address)
                    tooltip = f"Restaurants {ids}"

                if order_counts:
                    # Calculate the number of orders for ALL restaurants ...
                    n_orders = (
                        db.session.query(db.Order.id)
                        .join(db.Address, db.Order.pickup_address_id == db.Address.id)
                        .filter(db.Address.primary_id == address.id)
                        .count()
                    )
                    # ... and adjust the size of the red dot on the `.map`.
                    if n_orders >= 1000:
                        radius = 20
                    elif n_orders >= 500:
                        radius = 15
                    elif n_orders >= 100:
                        radius = 10
                    elif n_orders >= 10:
                        radius = 5
                    else:
                        radius = 1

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
