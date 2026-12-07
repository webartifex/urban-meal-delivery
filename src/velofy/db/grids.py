"""Provide the ORM's `Grid` model."""

import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm

from velofy import db
from velofy.db import meta


class Grid(meta.Base):
    """A grid of `Pixel`s to partition a `City`.

    A grid is characterized by the uniform size of the `Pixel`s it contains.
    That size is configured via `.side_length`.
    """

    __tablename__ = "grids"

    # Columns
    id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        primary_key=True,
        autoincrement=True,  # because `velofy` creates the rows
    )
    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )
    side_length: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # Constraints
    __table_args__ = (
        # The foreign key in `AddressPixelAssociation` refers to this pair
        # => A `Grid` only holds `Address`es of its own `.city`
        sa.UniqueConstraint(
            "id",
            "city_id",
        ),
        # A `.city` has at most one `Grid` per `.side_length`
        sa.UniqueConstraint(
            "city_id",
            "side_length",
        ),
        # All foreign keys `RESTRICT`
        # because data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["city_id"],
            ["cities.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
    )

    # Relationships
    city: orm.Mapped[db.City] = orm.relationship(
        "City",
        back_populates="grids",
    )
    pixels: orm.Mapped[list[db.Pixel]] = orm.relationship(
        "Pixel",
        back_populates="grid",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.pixel_area} sqr. km>"

    @property
    def pixel_area(self) -> float:
        """The area of a `Pixel` on the grid in square kilometers."""
        return round((self.side_length**2) / 1_000_000, 1)

    @classmethod
    def gridify(cls, city: db.City, side_length: int) -> t.Self:
        """Create a fully populated `Grid` for a `city`.

        The `Grid` contains only `Pixel`s that have at least one
        `Order.pickup_address`. `Address`es outside the `city`'s
        viewport are discarded.

        Args:
            city: to create the grid for
            side_length: of a square `Pixel` in meters

        Returns:
            grid: including `grid.pixels` with the associated `city.addresses`
        """
        grid = cls(side_length=side_length)

        city.grids.append(grid)

        # `Pixel`s grouped by `.n_x`-`.n_y` coordinates
        pixels = {}

        # `.unique()` because the `JOIN` yields an `Address` once per `Order`
        pickup_addresses = (
            db.session.scalars(
                sa.select(db.Address)
                .join(db.Order, db.Address.id == db.Order.pickup_address_id)
                .where(db.Address.city == city),
            )
            .unique()
            .all()
        )

        for address in pickup_addresses:
            # Check if an `address` is not within the `city`'s viewport, ...
            not_within_city_viewport = (
                address.x < 0
                or address.x > city.total_x
                or address.y < 0
                or address.y > city.total_y
            )
            # ... and, if so, the `address` does not belong to any `Pixel`
            if not_within_city_viewport:
                continue

            # Determine which `pixel` the `address` belongs to ...
            n_x, n_y = address.x // side_length, address.y // side_length
            # ... and create a new `Pixel` if necessary
            if (n_x, n_y) not in pixels:
                pixels[(n_x, n_y)] = db.Pixel(n_x=n_x, n_y=n_y)
                grid.pixels.append(pixels[(n_x, n_y)])

            pixel = pixels[(n_x, n_y)]

            # Only appending to `.addresses`
            # cascades the `assoc`iation into the `session`
            # => Passing `pixel=pixel` as well would add it to `.addresses` twice
            assoc = db.AddressPixelAssociation(address=address)
            pixel.addresses.append(assoc)

        return grid

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the map of the `.city`.

        Delegates to `City.clear_map()`.

        Returns:
            self: enabling method chaining
        """
        self.city.clear_map()
        return self

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `.city.map`."""
        return self.city.map

    def draw(self, **kwargs: t.Any) -> folium.Map:  # pragma: no cover
        """Draw all `Pixel`s in the grid.

        Args:
            **kwargs: passed on to `Pixel.draw()`

        Returns:
            `.map` for convenience in interactive usage
        """
        for pixel in self.pixels:
            pixel.draw(**kwargs)

        return self.map
