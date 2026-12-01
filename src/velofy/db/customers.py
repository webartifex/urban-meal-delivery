"""Provide the ORM's `Customer` model."""

import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta


class Customer(meta.Base):
    """A customer of the UDP."""

    __tablename__ = "customers"

    # Columns
    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
        autoincrement=False,
    )

    def __repr__(self) -> str:
        """Non-literal text representation."""
        return f"<{self.__class__.__name__}(#{self.id})>"

    # Relationships
    orders: orm.Mapped[list["db.Order"]] = orm.relationship(
        "Order",
        back_populates="customer",
    )

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Shortcut to the `...city.clear_map()` method.

        Returns:
            self: enabling method chaining
        """  # noqa:D402
        self.orders[0].pickup_address.city.clear_map()
        return self

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Shortcut to the `...city.map` object."""
        return self.orders[0].pickup_address.city.map

    def draw(  # noqa:C901,PLR0912
        self,
        *,
        restaurants: bool = True,
        order_counts: bool = False,  # pragma: no cover
    ) -> folium.Map:
        """Draw all the customer's delivery addresses on the `...city.map`.

        By default, the pickup locations (= restaurants) are also shown.

        Args:
            restaurants: show the pickup locations
            order_counts: show both the number of pickups at the restaurants
                and the number of deliveries at the customer's delivery addresses;
                the former is only shown if `restaurants=True`

        Returns:
            `...city.map` for convenience in interactive usage
        """
        # Note: a `Customer` may have more than one delivery `Address`es.
        # That is not true for `Restaurant`s after the data cleaning.

        # Obtain all primary `Address`es where
        # at least one delivery was made to `self`.
        delivery_addresses = (
            db.session.query(db.Address)
            .filter(
                db.Address.id.in_(
                    row.primary_id
                    for row in (
                        db.session.query(db.Address.primary_id)
                        .join(db.Order, db.Address.id == db.Order.delivery_address_id)
                        .filter(db.Order.customer_id == self.id)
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
                    .filter(db.Order.customer_id == self.id)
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

        if restaurants:
            pickup_addresses = (
                db.session.query(db.Address)
                .filter(
                    db.Address.id.in_(
                        db.session.query(db.Address.primary_id)
                        .join(db.Order, db.Address.id == db.Order.pickup_address_id)
                        .filter(db.Order.customer_id == self.id)
                        .distinct()
                        .all(),
                    ),
                )
                .all()
            )

            for address in pickup_addresses:
                # Show the restaurant's name if there is only one.
                # Otherwise, list all the restaurants' ID's.
                # We cannot show the `Order.restaurant.name` due to the aggregation.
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
                    n_orders = (
                        db.session.query(db.Order)
                        .join(db.Address, db.Order.pickup_address_id == db.Address.id)
                        .filter(db.Order.customer_id == self.id)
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
