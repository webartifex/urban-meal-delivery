"""Provide the ORM's `Customer` model."""

import typing as t

import folium
import sqlalchemy as sa
from sqlalchemy import orm

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta


class Customer(meta.Base):
    """A customer of the platform."""

    __tablename__ = "customers"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=False,  # because the IDs come from the original data
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
    )

    # == Relationships ==

    orders: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="customer",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(#{self.id})>"

    # == Properties ==

    @property  # pragma: no cover
    def map(self) -> folium.Map:
        """Alias of `City.map` for the city where the customer is."""
        return self.orders[0].pickup_address.city.map

    # == Methods ==

    def clear_map(self) -> t.Self:  # pragma: no cover
        """Discard the map of the city where the customer is.

        Delegates to `City.clear_map()`.

        Returns:
            self: enabling method chaining
        """
        self.orders[0].pickup_address.city.clear_map()
        return self

    def draw(  # noqa: C901,PLR0912  # pragma: no cover
        self,
        *,
        restaurants: bool = True,
        order_counts: bool = False,
    ) -> folium.Map:
        """Draw all the customer's delivery addresses on the `.map`.

        By default, the pickup locations (= restaurants) are also shown.

        Args:
            restaurants: whether to show the pickup locations
            order_counts: whether to show both the number of pickups
                at the restaurants and the number of deliveries
                at the customer's delivery addresses;
                the former is only shown if `restaurants=True`

        Returns:
            `.map` for convenience in interactive usage
        """
        # Unlike a `Restaurant` after the data cleaning,
        # a `Customer` may have several delivery `Address`es

        # Obtain all primary `Address`es
        # where at least one delivery was made to the customer
        delivery_addresses = db.session.scalars(
            sa.select(db.Address).where(
                db.Address.id.in_(
                    sa.select(db.Address.primary_id)
                    .join(db.Order, db.Address.id == db.Order.delivery_address_id)
                    .where(db.Order.customer_id == self.id)
                    .distinct(),
                ),
            ),
        ).all()

        for address in delivery_addresses:
            if order_counts:
                n_orders = db.session.execute(
                    sa.select(sa.func.count())
                    .select_from(db.Order)
                    .join(db.Address, db.Order.delivery_address_id == db.Address.id)
                    .where(db.Order.customer_id == self.id)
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

        if restaurants:
            pickup_addresses = db.session.scalars(
                sa.select(db.Address).where(
                    db.Address.id.in_(
                        sa.select(db.Address.primary_id)
                        .join(db.Order, db.Address.id == db.Order.pickup_address_id)
                        .where(db.Order.customer_id == self.id)
                        .distinct(),
                    ),
                ),
            ).all()

            for address in pickup_addresses:
                # Show a single restaurant's name, but only the IDs of several
                # => `Order.restaurant.name` is not available after the aggregation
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
                    n_orders = db.session.execute(
                        sa.select(sa.func.count())
                        .select_from(db.Order)
                        .join(db.Address, db.Order.pickup_address_id == db.Address.id)
                        .where(db.Order.customer_id == self.id)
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
