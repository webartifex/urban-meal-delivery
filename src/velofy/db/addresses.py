"""Provide the ORM's `Address` model."""

import datetime as dt
import functools
import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql
from sqlalchemy.ext import associationproxy as sa_assoc
from sqlalchemy.ext import hybrid as sa_hybrid

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta
from velofy.db import utils


class Address(meta.Base):
    """An address of a `Customer` or a `Restaurant` on the platform."""

    __tablename__ = "addresses"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=False,  # because the IDs come from the original data
    )

    # Duplicate entries of a place point to the earliest one (see `.is_primary`)
    primary_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    created_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    place_id: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=120),
    )

    latitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    longitude: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    city_name: orm.Mapped[str] = orm.mapped_column(
        "city",  # because `.city` is the relationship to `City`
        sa.Unicode(length=25),
    )

    zip_code: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    street: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=80),
    )

    floor: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
    )

    # -- House --

    # The house in the "Base Adresse Nationale" (= official register of addresses)
    # => Empty if the register does not have the address

    house_id: orm.Mapped[str | None] = orm.mapped_column(
        sa.Unicode(length=50),
    )

    house_latitude: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    house_longitude: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # The foreign key in `AddressPixelAssociation` refers to this pair
        # => An `Address` can only be in `Pixel`s of its own `.city`
        sa.UniqueConstraint(
            "id",
            "city_id",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["primary_id"],
            ["addresses.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["city_id"],
            ["cities.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            """
            -90 <= latitude
            AND
            latitude <= 90
            """,
            name="latitude_between_90_degrees",
        ),
        sa.CheckConstraint(
            """
            -180 <= longitude
            AND
            longitude <= 180
            """,
            name="longitude_between_180_degrees",
        ),
        # Covers the zip codes of the target cities Bordeaux, Lyon, and Paris
        sa.CheckConstraint(
            """
            30000 <= zip_code
            AND
            zip_code <= 99999
            """,
            name="valid_zip_code",
        ),
        sa.CheckConstraint(
            """
            0 <= floor
            AND
            floor <= 40
            """,
            name="realistic_floor",
        ),
        # The data from the register are either all there or all missing
        sa.CheckConstraint(
            """
            num_nulls(house_id, house_latitude, house_longitude)
            IN (0, 3)
            """,
            name="house_data_are_complete",
        ),
        sa.CheckConstraint(
            """
            -90 <= house_latitude
            AND
            house_latitude <= 90
            """,
            name="house_latitude_between_90_degrees",
        ),
        sa.CheckConstraint(
            """
            -180 <= house_longitude
            AND
            house_longitude <= 180
            """,
            name="house_longitude_between_180_degrees",
        ),
        # -- Indexes --
        sa.Index(
            "ix_addresses_on_primary_id",
            "primary_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_addresses_on_place_id",
            "place_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_addresses_on_city_id",
            "city_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_addresses_on_zip_code",
            "zip_code",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    city: orm.Mapped[db.City] = orm.relationship(
        "City",
        back_populates="addresses",
    )

    restaurants: orm.Mapped[list[db.Restaurant]] = orm.relationship(
        "Restaurant",
        back_populates="address",
    )

    orders_picked_up: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="pickup_address",
        foreign_keys="[Order.pickup_address_id]",
    )

    orders_delivered: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="delivery_address",
        foreign_keys="[Order.delivery_address_id]",
    )

    address_pixel_associations: orm.Mapped[list[db.AddressPixelAssociation]] = (
        orm.relationship(
            "AddressPixelAssociation",
            back_populates="address",
        )
    )

    # Shortcut through the `.address_pixel_associations` to the `Pixel`s
    pixels: sa_assoc.AssociationProxy[list[db.Pixel]] = sa_assoc.association_proxy(
        "address_pixel_associations",
        "pixel",
        creator=lambda pixel: db.AddressPixelAssociation(pixel=pixel),
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({self.street} in {self.city_name})>"

    # == Properties ==

    @sa_hybrid.hybrid_property
    def is_primary(self) -> bool:
        """Whether the `Address` is the earliest one entered at its place.

        Street `Address`es may have been entered several times with different
        versions or spellings of the street name or different floors.

        `.is_primary` indicates the first in a group of `Address`es.
        """
        return self.id == self.primary_id

    @functools.cached_property
    def location(self) -> utils.Location:
        """The location of the address.

        The returned `Location` relates to `.city.southwest`.

        `.x` and `.y` are aliases of `.location.x` and `.location.y`.

        Cached because the underlying columns never change.
        """
        location = utils.Location(self.latitude, self.longitude)
        location.relate_to(self.city.southwest)
        return location

    @property
    def x(self) -> int:
        """The relative x-coordinate within the `.city` in meters.

        On the implied x-y plane, the `.city`'s southwest corner is the origin.

        Alias of `.location.x`.
        """
        return self.location.x

    @property
    def y(self) -> int:
        """The relative y-coordinate within the `.city` in meters.

        On the implied x-y plane, the `.city`'s southwest corner is the origin.

        Alias of `.location.y`.
        """
        return self.location.y

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `.city.map`."""
        return self.city.map

    # == Methods ==

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the map of the `.city`.

        Delegates to `City.clear_map()`.

        Returns:
            self: enabling method chaining
        """
        self.city.clear_map()
        return self

    def draw(self, **kwargs: t.Any) -> folium.Map:  # pragma: no cover
        """Draw the address on the `.city.map`.

        By default, addresses are shown as black dots.
        Use `**kwargs` to overwrite that.

        Args:
            **kwargs: passed on to `folium.Circle()`; overwrite default settings

        Returns:
            `.city.map` for convenience in interactive usage
        """
        defaults: dict[str, t.Any] = {
            "color": pkg_config.NEUTRAL_COLOR,
            "popup": f"{self.street}, {self.zip_code} {self.city_name}",
        }
        defaults.update(kwargs)

        marker = folium.Circle((self.latitude, self.longitude), **defaults)
        marker.add_to(self.city.map)

        return self.map
