"""Provide the ORM's `Pixel` model."""

import functools
import typing as t

import folium
import sqlalchemy as sa
import utm
from sqlalchemy import orm
from sqlalchemy.ext import associationproxy as sa_assoc

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta
from velofy.db import utils


class Pixel(meta.Base):
    """A pixel in a `Grid`.

    Square pixels aggregate `Address`es within a `City`.
    Every `Address` belongs to at most one `Pixel` in a `Grid`.

    Every `Pixel` has a unique `.n_x`-`.n_y` coordinate within the `Grid`.
    """

    __tablename__ = "pixels"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=True,  # because `velofy` creates the rows
    )

    grid_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    n_x: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    n_y: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # The foreign key in `AddressPixelAssociation` refers to this pair
        # => Its `.grid_id` always matches the `Pixel`'s `.grid`
        sa.UniqueConstraint(
            "id",
            "grid_id",
        ),
        # A `.grid` has at most one `Pixel` per `.n_x`-`.n_y` coordinate
        sa.UniqueConstraint(
            "grid_id",
            "n_x",
            "n_y",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["grid_id"],
            ["grids.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            "0 <= n_x",
            name="n_x_is_non_negative",
        ),
        sa.CheckConstraint(
            "0 <= n_y",
            name="n_y_is_non_negative",
        ),
        # -- Indexes --
        sa.Index(
            "ix_pixels_on_grid_id",
            "grid_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_pixels_on_n_x",
            "n_x",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_pixels_on_n_y",
            "n_y",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    grid: orm.Mapped[db.Grid] = orm.relationship(
        "Grid",
        back_populates="pixels",
    )

    address_pixel_associations: orm.Mapped[list[db.AddressPixelAssociation]] = (
        orm.relationship(
            "AddressPixelAssociation",
            back_populates="pixel",
        )
    )

    # Shortcut through the `.address_pixel_associations` to the `Address`es
    addresses: sa_assoc.AssociationProxy[list[db.Address]] = sa_assoc.association_proxy(
        "address_pixel_associations",
        "address",
        creator=lambda address: db.AddressPixelAssociation(address=address),
    )

    forecasts: orm.Mapped[list[db.Forecast]] = orm.relationship(
        "Forecast",
        back_populates="pixel",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: ({self.n_x}|{self.n_y})>"

    # == Properties ==

    @property
    def side_length(self) -> int:
        """Alias of `.grid.side_length`."""
        return self.grid.side_length

    @property
    def area(self) -> float:
        """Alias of `.grid.pixel_area`."""
        return self.grid.pixel_area

    @functools.cached_property
    def northeast(self) -> utils.Location:
        """The pixel's northeast corner, relative to `.grid.city.southwest`.

        Cached because the underlying columns never change.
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

        Cached because the underlying columns never change.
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
    def restaurants(self) -> list[db.Restaurant]:  # pragma: no cover
        """The `Restaurant`s in the pixel.

        Cached because the underlying rows never change.
        """
        return list(
            db.session.scalars(
                sa.select(db.Restaurant)
                .join(
                    db.AddressPixelAssociation,
                    db.Restaurant.address_id == db.AddressPixelAssociation.address_id,
                )
                .where(db.AddressPixelAssociation.pixel_id == self.id),
            ).all(),
        )

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `.grid.city.map`."""
        return self.grid.city.map

    # == Methods ==

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the map of the `.grid.city`.

        Delegates to `City.clear_map()`.

        Returns:
            self: enabling method chaining
        """
        self.grid.city.clear_map()
        return self

    def draw(  # pragma: no cover
        self,
        *,
        restaurants: bool = True,
        order_counts: bool = False,
    ) -> folium.Map:
        """Draw the pixel on the `.map`.

        Args:
            restaurants: whether to include the `Restaurant`s
            order_counts: whether to show the number of `Order`s per `Address`

        Returns:
            `.map` for convenience in interactive usage
        """
        bounds = (
            (self.southwest.latitude, self.southwest.longitude),
            (self.northeast.latitude, self.northeast.longitude),
        )
        info_text = f"Pixel({self.n_x}|{self.n_y})"

        # Make the `Pixel`s look like a checkerboard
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
            # All primary `Address`es in the pixel that host `Restaurant`s
            addresses = db.session.scalars(
                sa.select(db.Address).where(
                    db.Address.id.in_(
                        sa.select(db.Address.primary_id)
                        .join(
                            db.Restaurant,
                            db.Address.id == db.Restaurant.address_id,
                        )
                        .join(
                            db.AddressPixelAssociation,
                            db.Address.id == db.AddressPixelAssociation.address_id,
                        )
                        .where(db.AddressPixelAssociation.pixel_id == self.id)
                        .distinct(),
                    ),
                ),
            ).all()

            for address in addresses:
                # Show a single restaurant's name, but only the IDs of several
                restaurants_at_address = db.session.scalars(
                    sa.select(db.Restaurant)
                    .join(db.Address, db.Restaurant.address_id == db.Address.id)
                    .where(db.Address.primary_id == address.id),
                ).all()
                if len(restaurants_at_address) == 1:
                    restaurant = restaurants_at_address[0]
                    tooltip = f"{restaurant.name} (#{restaurant.id})"
                else:
                    ids = ", ".join(f"#{r.id}" for r in restaurants_at_address)
                    tooltip = f"Restaurants {ids}"

                if order_counts:
                    # Count the `Order`s of all `Restaurant`s at the `address` ...
                    n_orders = db.session.execute(
                        sa.select(sa.func.count(db.Order.id))
                        .join(db.Address, db.Order.pickup_address_id == db.Address.id)
                        .where(db.Address.primary_id == address.id),
                    ).scalar_one()
                    # ... and size the dot on the `.map` accordingly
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
