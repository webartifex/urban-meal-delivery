"""Model for the many-to-many relationship between `Address`es and `Pixel`s."""

import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.ext import hybrid as sa_hybrid

from velofy import db
from velofy.db import meta


class AddressPixelAssociation(meta.Base):
    """Association pattern between `Address` and `Pixel`.

    A plain many-to-many relationship would only set `.address_id` and `.pixel_id`.
    This class also copies `.city_id` from the `Address` and `.grid_id` from
    the `Pixel`, which the composite foreign keys need for their checks.

    See:
        https://docs.sqlalchemy.org/en/stable/orm/basic_relationships.html#association-object
    """

    __tablename__ = "addresses_pixels"

    # == Columns ==

    address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # `sqlalchemy` copies it from the `.address`
    # => Read-only `.city_id` below
    _city_id: orm.Mapped[int] = orm.mapped_column(
        "city_id",
        sa.SmallInteger,
    )

    # `sqlalchemy` copies it from the `.pixel`
    # => Read-only `.grid_id` below
    _grid_id: orm.Mapped[int] = orm.mapped_column(
        "grid_id",
        sa.SmallInteger,
    )

    pixel_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "address_id",
            "pixel_id",
        ),
        # -- Unique constraints --
        # Each `Address` can only be on a `Grid` once
        sa.UniqueConstraint(
            "address_id",
            "grid_id",
        ),
        # -- Foreign keys --
        # All foreign keys `RESTRICT`
        # because data of finished stages must never change through cascades
        #
        # An `Address` can only be on a `Grid` ...
        sa.ForeignKeyConstraint(
            ["address_id", "city_id"],
            ["addresses.id", "addresses.city_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # ... if their `.city` attributes match
        sa.ForeignKeyConstraint(
            ["grid_id", "city_id"],
            ["grids.id", "grids.city_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # An association must reference an existing `Grid`-`Pixel` pair
        sa.ForeignKeyConstraint(
            ["pixel_id", "grid_id"],
            ["pixels.id", "pixels.grid_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
    )

    # == Relationships ==

    address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="address_pixel_associations",
    )
    pixel: orm.Mapped[db.Pixel] = orm.relationship(
        "Pixel",
        back_populates="address_pixel_associations",
    )

    # == Properties ==

    @sa_hybrid.hybrid_property
    def city_id(self) -> int:
        """The ID of the `.address`'s `City`."""
        return self._city_id

    @city_id.inplace.expression
    @classmethod
    def _city_id_expression(cls) -> orm.InstrumentedAttribute[int]:
        return cls._city_id

    @sa_hybrid.hybrid_property
    def grid_id(self) -> int:
        """The ID of the `.pixel`'s `Grid`."""
        return self._grid_id

    @grid_id.inplace.expression
    @classmethod
    def _grid_id_expression(cls) -> orm.InstrumentedAttribute[int]:
        return cls._grid_id
