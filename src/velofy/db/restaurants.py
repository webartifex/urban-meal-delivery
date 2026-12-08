"""Provide the ORM's `Restaurant` model."""

import datetime as dt
import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta


class Restaurant(meta.Base):
    """A restaurant selling meals on the platform.

    In the historic dataset, a `Restaurant` may have changed its `Address`
    throughout its lifetime. The ORM model only stores the current one,
    which in most cases is also the only one.
    """

    __tablename__ = "restaurants"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        autoincrement=False,  # because the IDs come from the original data
    )

    created_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    name: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=45),
    )

    address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # The duration is measured in seconds
    estimated_prep_duration: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # The foreign key in `Order` refers to this pair
        # => An `Order` is picked up at its `.restaurant`'s `.address`
        sa.UniqueConstraint(
            "id",
            "address_id",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["address_id"],
            ["addresses.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            """
            0 <= estimated_prep_duration
            AND
            estimated_prep_duration <= 2400
            """,
            name="realistic_estimated_prep_duration",
        ),
        # -- Indexes --
        sa.Index(
            "ix_restaurants_on_address_id",
            "address_id",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="restaurants",
    )

    orders: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="restaurant",
        # Join on the `.id` only, like `Order.restaurant`
        # => The composite foreign key with the `Order.pickup_address` is a sanity check
        primaryjoin="Restaurant.id == Order.restaurant_id",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({self.name})>"

    # == Properties ==

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `.address.city.map`."""
        return self.address.city.map

    # == Methods ==

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the map of the `.address.city`.

        Delegates to `City.clear_map()`.

        Returns:
            self: enabling method chaining
        """
        self.address.city.clear_map()
        return self

    def draw(  # pragma: no cover
        self,
        *,
        customers: bool = True,
        order_counts: bool = False,
    ) -> folium.Map:
        """Draw the restaurant on the `.map`.

        By default, the restaurant's delivery locations are also shown.

        Args:
            customers: whether to show the restaurant's delivery locations
            order_counts: whether to show the number of orders
                at the delivery locations; only useful if `customers=True`

        Returns:
            `.map` for convenience in interactive usage
        """
        if customers:
            # Obtain all primary `Address`es in the city
            # that received at least one delivery from the restaurant
            delivery_addresses = db.session.scalars(
                sa.select(db.Address).where(
                    db.Address.id.in_(
                        sa.select(db.Address.primary_id)
                        .join(
                            db.Order,
                            db.Address.id == db.Order.delivery_address_id,
                        )
                        .where(db.Order.restaurant_id == self.id)
                        .distinct(),
                    ),
                ),
            ).all()

            for address in delivery_addresses:
                if order_counts:
                    n_orders = db.session.execute(
                        sa.select(sa.func.count())
                        .select_from(db.Order)
                        .join(
                            db.Address,
                            db.Order.delivery_address_id == db.Address.id,
                        )
                        .where(db.Order.restaurant_id == self.id)
                        .where(db.Address.primary_id == address.id),
                    ).scalar_one()
                    if n_orders >= 25:
                        radius = 20
                    elif n_orders >= 10:
                        radius = 15
                    elif n_orders >= 5:
                        radius = 10
                    elif n_orders > 1:
                        radius = 5
                    else:
                        radius = 1

                    address.draw(
                        radius=radius,
                        color=pkg_config.CUSTOMER_COLOR,
                        fill_color=pkg_config.CUSTOMER_COLOR,
                        fill_opacity=0.3,
                        tooltip=f"n_orders={n_orders}",
                    )

                else:
                    address.draw(
                        radius=1,
                        color=pkg_config.CUSTOMER_COLOR,
                    )

        self.address.draw(
            radius=20,
            color=pkg_config.RESTAURANT_COLOR,
            fill_color=pkg_config.RESTAURANT_COLOR,
            fill_opacity=0.3,
            tooltip=f"{self.name} (#{self.id}) | n_orders={len(self.orders)}",
        )

        return self.map
