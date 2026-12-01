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
    """A restaurant selling meals on the UDP.

    In the historic dataset, a `Restaurant` may have changed its `Address`
    throughout its life time. The ORM model only stores the current one,
    which in most cases is also the only one.
    """

    __tablename__ = "restaurants"

    # Columns
    id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        primary_key=True,
        autoincrement=False,
    )
    created_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
        nullable=False,
    )
    name: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=45),
        nullable=False,
    )
    address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        nullable=False,
        index=True,
    )
    estimated_prep_duration: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
    )

    # Constraints
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["address_id"],
            ["addresses.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "0 <= estimated_prep_duration AND estimated_prep_duration <= 2400",
            name="realistic_estimated_prep_duration",
        ),
        # Needed by a `ForeignKeyConstraint` in `Order`.
        sa.UniqueConstraint("id", "address_id"),
    )

    # Relationships
    address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="restaurants",
    )
    orders: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="restaurant",
        overlaps="orders_picked_up,pickup_address",
    )

    def __repr__(self) -> str:
        """Non-literal text representation."""
        return f"<{self.__class__.__name__}({self.name})>"

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Shortcut to the `.address.city.clear_map()` method.

        Returns:
            self: enabling method chaining
        """  # noqa:D402
        self.address.city.clear_map()
        return self

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Shortcut to the `.address.city.map` object."""
        return self.address.city.map

    def draw(
        self,
        *,
        customers: bool = True,
        order_counts: bool = False,  # pragma: no cover
    ) -> folium.Map:
        """Draw the restaurant on the `.address.city.map`.

        By default, the restaurant's delivery locations are also shown.

        Args:
            customers: show the restaurant's delivery locations
            order_counts: show the number of orders at the delivery locations;
                only useful if `customers=True`

        Returns:
            `.address.city.map` for convenience in interactive usage
        """
        if customers:
            # Obtain all primary `Address`es in the city that
            # received at least one delivery from `self`.
            delivery_addresses = (
                db.session.query(db.Address)
                .filter(
                    db.Address.id.in_(
                        row.primary_id
                        for row in (
                            db.session.query(db.Address.primary_id)
                            .join(
                                db.Order,
                                db.Address.id == db.Order.delivery_address_id,
                            )
                            .filter(db.Order.restaurant_id == self.id)
                            .distinct()
                            .all()
                        )
                    ),
                )
                .all()
            )

            for address in delivery_addresses:
                if order_counts:
                    n_orders = (
                        db.session.query(db.Order)
                        .join(db.Address, db.Order.delivery_address_id == db.Address.id)
                        .filter(db.Order.restaurant_id == self.id)
                        .filter(db.Address.primary_id == address.id)
                        .count()
                    )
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
