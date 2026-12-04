"""Model for the many-to-many relationship between `Address`es and `Pixel`s."""

import sqlalchemy as sa
from sqlalchemy import orm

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

    # Columns
    address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
    )
    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
    )
    grid_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
    )
    pixel_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
    )

    # Constraints
    __table_args__ = (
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
        # Each `Address` can only be on a `Grid` once
        sa.UniqueConstraint("address_id", "grid_id"),
        # An association must reference an existing `Grid`-`Pixel` pair
        sa.ForeignKeyConstraint(
            ["pixel_id", "grid_id"],
            ["pixels.id", "pixels.grid_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
    )

    # Relationships
    address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="pixels",
    )
    pixel: orm.Mapped[db.Pixel] = orm.relationship(
        "Pixel",
        back_populates="addresses",
    )
