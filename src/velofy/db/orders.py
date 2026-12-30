"""Provide the ORM's `Order` model."""

import datetime as dt
import functools

import folium
import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config
from velofy import db
from velofy import routing
from velofy.db import meta


class Order(meta.Base):
    """An order by a `Customer` of the platform."""

    __tablename__ = "orders"

    # == Columns ==

    # Every `*_corrected` column tells whether the data cleaning
    # changed or removed the value in the column before it

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=False,  # because the IDs come from the original data
    )

    # Private because no code uses it
    _delivery_id: orm.Mapped[int | None] = orm.mapped_column(
        "delivery_id",
        sa.Integer,
    )

    customer_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    placed_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    ad_hoc: orm.Mapped[bool] = orm.mapped_column(
        sa.Boolean,
    )

    scheduled_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    scheduled_delivery_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    first_estimated_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    cancelled: orm.Mapped[bool] = orm.mapped_column(
        sa.Boolean,
    )

    cancelled_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    cancelled_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # -- Prices --

    # Prices are measured in cents

    sub_total: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    delivery_fee: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    total: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # -- Restaurant --

    restaurant_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    restaurant_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    restaurant_notified_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    restaurant_confirmed_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    restaurant_confirmed_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # The duration is measured in seconds
    estimated_prep_duration: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
    )

    estimated_prep_duration_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # The buffer is measured in seconds
    estimated_prep_buffer: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # -- Dispatch --

    courier_id: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
    )

    dispatch_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    dispatch_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    courier_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    courier_notified_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    courier_accepted_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    courier_accepted_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # The original data do not document the meaning of the `utilization`
    # => A per-order percentage from 1 to 100, independent of the courier's bag
    utilization: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # -- Pickup --

    pickup_address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    reached_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    pickup_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # The original data logged an issue with the courier's confirmation
    # => `.pickup_at` tends to be late, unless `.pickup_at_corrected`
    # => Fits for the simulations must exclude it, unless corrected
    pickup_not_confirmed: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    left_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    left_pickup_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # -- Delivery --

    delivery_address_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    reached_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    delivery_at_corrected: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    # The original data logged an issue with the courier's confirmation
    # => `.delivery_at` tends to be late, unless `.delivery_at_corrected`
    # => Fits for the simulations must exclude it, unless corrected
    delivery_not_confirmed: orm.Mapped[bool | None] = orm.mapped_column(
        sa.Boolean,
    )

    _courier_waited_at_delivery: orm.Mapped[bool | None] = orm.mapped_column(
        "courier_waited_at_delivery",
        sa.Boolean,
    )

    # -- Statistics --

    # Distances are measured in meters and speeds in km/h

    logged_delivery_distance: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
    )

    logged_avg_speed: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    logged_avg_speed_distance: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # The foreign key in `ReplayedOrder` refers to this pair
        # => A `ReplayedOrder` is as `.ad_hoc` as its `.actual` order
        sa.UniqueConstraint(
            "id",
            "ad_hoc",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # This foreign key ensures that there is only
        # one `.pickup_address` per `.restaurant`
        sa.ForeignKeyConstraint(
            ["restaurant_id", "pickup_address_id"],
            ["restaurants.id", "restaurants.address_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["pickup_address_id"],
            ["addresses.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_address_id"],
            ["addresses.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        # `.scheduled_delivery_at` is set exactly for scheduled orders
        sa.CheckConstraint(
            """
            (
                ad_hoc IS TRUE
                AND
                scheduled_delivery_at IS NULL
            )
            OR
            (
                ad_hoc IS FALSE
                AND
                scheduled_delivery_at IS NOT NULL
            )
            """,
            name="either_ad_hoc_or_scheduled_order",
        ),
        sa.CheckConstraint(
            f"""
            NOT (
                ad_hoc IS TRUE
                AND
                (
                    EXTRACT(HOUR FROM placed_at) < {meta.FIRST_HOUR}
                    OR
                    {meta.LAST_HOUR} < EXTRACT(HOUR FROM placed_at)
                )
            )
            """,
            name="ad_hoc_orders_within_operating_hours",
        ),
        # The first scheduled delivery is at 11:45 and the last one before 23:00
        sa.CheckConstraint(
            f"""
            NOT (
                ad_hoc IS FALSE
                AND
                (
                    (
                        EXTRACT(HOUR FROM scheduled_delivery_at) <= {meta.FIRST_HOUR}
                        AND
                        NOT (
                            EXTRACT(HOUR FROM scheduled_delivery_at) = {meta.FIRST_HOUR}
                            AND
                            EXTRACT(MINUTE FROM scheduled_delivery_at) = 45
                        )
                    )
                    OR
                    {meta.LAST_HOUR} < EXTRACT(HOUR FROM scheduled_delivery_at)
                )
            )
            """,
            name="scheduled_orders_within_operating_hours",
        ),
        sa.CheckConstraint(
            """
            (
                EXTRACT(MINUTE FROM scheduled_delivery_at)::INTEGER % 15 = 0
            )
            AND
            (
                EXTRACT(SECOND FROM scheduled_delivery_at)::INTEGER = 0
            )
            """,
            name="scheduled_orders_at_quarters_of_an_hour",
        ),
        sa.CheckConstraint(
            f"""
            NOT (
                EXTRACT(EPOCH FROM scheduled_delivery_at - placed_at)
                < {pkg_config.QUASI_AD_HOC_LIMIT.total_seconds():.0f}
            )
            """,
            name="scheduled_orders_not_within_30_minutes",
        ),
        sa.CheckConstraint(
            """
            NOT (
                cancelled IS FALSE
                AND
                cancelled_at IS NOT NULL
            )
            """,
            name="only_cancelled_orders_may_have_cancelled_at",
        ),
        sa.CheckConstraint(
            """
            NOT (
                cancelled IS TRUE
                AND
                delivery_at IS NOT NULL
            )
            """,
            name="cancelled_orders_must_not_be_delivered",
        ),
        sa.CheckConstraint(
            """
            0 <= estimated_prep_duration
            AND
            estimated_prep_duration <= 2700
            """,
            name="estimated_prep_duration_from_0_to_2700",
        ),
        sa.CheckConstraint(
            "estimated_prep_duration % 60 = 0",
            name="estimated_prep_duration_in_whole_minutes",
        ),
        sa.CheckConstraint(
            """
            0 <= estimated_prep_buffer
            AND
            estimated_prep_buffer <= 900
            """,
            name="estimated_prep_buffer_from_0_to_900",
        ),
        sa.CheckConstraint(
            "estimated_prep_buffer % 60 = 0",
            name="estimated_prep_buffer_in_whole_minutes",
        ),
        sa.CheckConstraint(
            """
            1 <= utilization
            AND
            utilization <= 100
            """,
            name="utilization_from_1_to_100",
        ),
        # A set value always has its `*_corrected` flag
        # => A missing value may only be flagged as corrected
        *(
            sa.CheckConstraint(
                f"""
                (
                    {column} IS NULL
                    AND
                    {column}_corrected IS NULL
                )
                OR
                (
                    {column} IS NULL
                    AND
                    {column}_corrected IS TRUE
                )
                OR
                (
                    {column} IS NOT NULL
                    AND
                    {column}_corrected IS NOT NULL
                )
                """,
                name=f"corrections_only_for_set_value_{index}",
            )
            for index, column in enumerate(
                (
                    "scheduled_delivery_at",
                    "cancelled_at",
                    "restaurant_notified_at",
                    "restaurant_confirmed_at",
                    "estimated_prep_duration",
                    "dispatch_at",
                    "courier_notified_at",
                    "courier_accepted_at",
                    "pickup_at",
                    "left_pickup_at",
                    "delivery_at",
                ),
            )
        ),
        *(
            sa.CheckConstraint(
                f"""
                (
                    {event}_at IS NULL
                    AND
                    {event}_not_confirmed IS NULL
                )
                OR
                (
                    {event}_at IS NOT NULL
                    AND
                    {event}_not_confirmed IS NOT NULL
                )
                """,
                name=f"{event}_not_confirmed_only_if_{event}",
            )
            for event in ("pickup", "delivery")
        ),
        sa.CheckConstraint(
            """
            (
                delivery_at IS NULL
                AND
                courier_waited_at_delivery IS NULL
            )
            OR
            (
                delivery_at IS NOT NULL
                AND
                courier_waited_at_delivery IS NOT NULL
            )
            """,
            name="courier_waited_at_delivery_only_if_delivery",
        ),
        *(
            sa.CheckConstraint(
                constraint,
                name=f"ordered_timestamps_{index}",
            )
            for index, constraint in enumerate(
                (
                    "placed_at < scheduled_delivery_at",
                    "placed_at < first_estimated_delivery_at",
                    "placed_at < cancelled_at",
                    "placed_at < restaurant_notified_at",
                    "placed_at < restaurant_confirmed_at",
                    "placed_at < dispatch_at",
                    "placed_at < courier_notified_at",
                    "placed_at < courier_accepted_at",
                    "placed_at < reached_pickup_at",
                    "placed_at < pickup_at",
                    "placed_at < left_pickup_at",
                    "placed_at < reached_delivery_at",
                    "placed_at < delivery_at",
                    "restaurant_notified_at < cancelled_at",
                    "restaurant_confirmed_at < cancelled_at",
                    "dispatch_at < cancelled_at",
                    "courier_notified_at < cancelled_at",
                    "courier_accepted_at < cancelled_at",
                    "reached_pickup_at < cancelled_at",
                    "pickup_at < cancelled_at",
                    "left_pickup_at < cancelled_at",
                    "reached_delivery_at < cancelled_at",
                    "restaurant_notified_at < restaurant_confirmed_at",
                    "restaurant_notified_at < pickup_at",
                    "restaurant_confirmed_at < pickup_at",
                    "dispatch_at < courier_notified_at",
                    "dispatch_at < courier_accepted_at",
                    "dispatch_at < reached_pickup_at",
                    "dispatch_at < pickup_at",
                    "dispatch_at < left_pickup_at",
                    "dispatch_at < reached_delivery_at",
                    "dispatch_at < delivery_at",
                    "courier_notified_at < courier_accepted_at",
                    "courier_notified_at < reached_pickup_at",
                    "courier_notified_at < pickup_at",
                    "courier_notified_at < left_pickup_at",
                    "courier_notified_at < reached_delivery_at",
                    "courier_notified_at < delivery_at",
                    "courier_accepted_at < reached_pickup_at",
                    "courier_accepted_at < pickup_at",
                    "courier_accepted_at < left_pickup_at",
                    "courier_accepted_at < reached_delivery_at",
                    "courier_accepted_at < delivery_at",
                    "reached_pickup_at < pickup_at",
                    "reached_pickup_at < left_pickup_at",
                    "reached_pickup_at < reached_delivery_at",
                    "reached_pickup_at < delivery_at",
                    "pickup_at < left_pickup_at",
                    "pickup_at < reached_delivery_at",
                    "pickup_at < delivery_at",
                    "left_pickup_at < reached_delivery_at",
                    "left_pickup_at < delivery_at",
                    "reached_delivery_at < delivery_at",
                ),
            )
        ),
        # -- Indexes --
        sa.Index(
            "ix_orders_on_delivery_id",
            "delivery_id",
            unique=True,
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_customer_id",
            "customer_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_placed_at",
            "placed_at",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_scheduled_delivery_at",
            "scheduled_delivery_at",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_scheduled_delivery_at_corrected",
            "scheduled_delivery_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_cancelled",
            "cancelled",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_cancelled_at_corrected",
            "cancelled_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_restaurant_id",
            "restaurant_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_restaurant_notified_at_corrected",
            "restaurant_notified_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_restaurant_confirmed_at_corrected",
            "restaurant_confirmed_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_estimated_prep_duration",
            "estimated_prep_duration",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_estimated_prep_duration_corrected",
            "estimated_prep_duration_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_estimated_prep_buffer",
            "estimated_prep_buffer",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_courier_id",
            "courier_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_dispatch_at_corrected",
            "dispatch_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_courier_notified_at_corrected",
            "courier_notified_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_courier_accepted_at_corrected",
            "courier_accepted_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_pickup_address_id",
            "pickup_address_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_pickup_at_corrected",
            "pickup_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_left_pickup_at_corrected",
            "left_pickup_at_corrected",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_delivery_address_id",
            "delivery_address_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_orders_on_delivery_at_corrected",
            "delivery_at_corrected",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    customer: orm.Mapped[db.Customer] = orm.relationship(
        "Customer",
        back_populates="orders",
    )

    restaurant: orm.Mapped[db.Restaurant] = orm.relationship(
        "Restaurant",
        back_populates="orders",
        # Join on the `.id` only, like `Restaurant.orders`
        # => The composite foreign key with the `.pickup_address` is a sanity check
        primaryjoin="Restaurant.id == Order.restaurant_id",
    )

    courier: orm.Mapped[db.Courier | None] = orm.relationship(
        "Courier",
        back_populates="orders",
    )

    pickup_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="orders_picked_up",
        foreign_keys="[Order.pickup_address_id]",
    )

    delivery_address: orm.Mapped[db.Address] = orm.relationship(
        "Address",
        back_populates="orders_delivered",
        foreign_keys="[Order.delivery_address_id]",
    )

    replays: orm.Mapped[list[db.ReplayedOrder]] = orm.relationship(
        "ReplayedOrder",
        back_populates="actual",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(#{self.id})>"

    # == Properties ==

    # -- Convenience --

    @property
    def scheduled(self) -> bool:
        """Inverse of `.ad_hoc`."""
        return not self.ad_hoc

    @property
    def completed(self) -> bool:
        """Inverse of `.cancelled`."""
        return not self.cancelled

    @property
    def corrected(self) -> bool:
        """Whether any timestamp was corrected compared to the original data."""
        return bool(
            self.scheduled_delivery_at_corrected
            or self.cancelled_at_corrected
            or self.restaurant_notified_at_corrected
            or self.restaurant_confirmed_at_corrected
            or self.dispatch_at_corrected
            or self.courier_notified_at_corrected
            or self.courier_accepted_at_corrected
            or self.pickup_at_corrected
            or self.left_pickup_at_corrected
            or self.delivery_at_corrected,
        )

    # -- Timing --

    @property
    def time_to_accept(self) -> dt.timedelta:
        """Time from dispatch until the `.courier` accepted the order.

        This includes the time the platform took
        to notify the `.courier` and `.time_to_react`.
        """
        if not self.dispatch_at:
            msg = "`.dispatch_at` is not set"
            raise RuntimeError(msg)
        if not self.courier_accepted_at:
            msg = "`.courier_accepted_at` is not set"
            raise RuntimeError(msg)
        return self.courier_accepted_at - self.dispatch_at

    @property
    def time_to_react(self) -> dt.timedelta:
        """Time the `.courier` took to accept an order.

        Part of `.time_to_accept`.
        """
        if not self.courier_notified_at:
            msg = "`.courier_notified_at` is not set"
            raise RuntimeError(msg)
        if not self.courier_accepted_at:
            msg = "`.courier_accepted_at` is not set"
            raise RuntimeError(msg)
        return self.courier_accepted_at - self.courier_notified_at

    @property
    def time_to_pickup(self) -> dt.timedelta:
        """Time from the `.courier`'s acceptance to arrival at `.pickup_address`."""
        if not self.courier_accepted_at:
            msg = "`.courier_accepted_at` is not set"
            raise RuntimeError(msg)
        if not self.reached_pickup_at:
            msg = "`.reached_pickup_at` is not set"
            raise RuntimeError(msg)
        return self.reached_pickup_at - self.courier_accepted_at

    @property
    def time_at_pickup(self) -> dt.timedelta:
        """Time the `.courier` stayed at the `.pickup_address`."""
        if not self.reached_pickup_at:
            msg = "`.reached_pickup_at` is not set"
            raise RuntimeError(msg)
        if not self.pickup_at:
            msg = "`.pickup_at` is not set"
            raise RuntimeError(msg)
        return self.pickup_at - self.reached_pickup_at

    @property
    def scheduled_pickup_at(self) -> dt.datetime:
        """Point in time at which the pickup was scheduled."""
        if not self.restaurant_notified_at:
            msg = "`.restaurant_notified_at` is not set"
            raise RuntimeError(msg)
        if self.estimated_prep_duration is None:  # `0` is valid
            msg = "`.estimated_prep_duration` is not set"
            raise RuntimeError(msg)
        delta = dt.timedelta(seconds=self.estimated_prep_duration)
        return self.restaurant_notified_at + delta

    @property
    def courier_early(self) -> dt.timedelta:
        """Time by which the `.courier` is early for pickup.

        Measured relative to `.scheduled_pickup_at`.

        `dt.timedelta(seconds=0)` if the `.courier` is on time or late.

        Goes together with `.courier_late`.
        """
        if not self.reached_pickup_at:
            msg = "`.reached_pickup_at` is not set"
            raise RuntimeError(msg)

        return max(
            dt.timedelta(),
            self.scheduled_pickup_at - self.reached_pickup_at,
        )

    @property
    def courier_late(self) -> dt.timedelta:
        """Time by which the `.courier` is late for pickup.

        Measured relative to `.scheduled_pickup_at`.

        `dt.timedelta(seconds=0)` if the `.courier` is on time or early.

        Goes together with `.courier_early`.
        """
        if not self.reached_pickup_at:
            msg = "`.reached_pickup_at` is not set"
            raise RuntimeError(msg)

        return max(
            dt.timedelta(),
            self.reached_pickup_at - self.scheduled_pickup_at,
        )

    @property
    def restaurant_early(self) -> dt.timedelta:
        """Time by which the `.restaurant` is early for pickup.

        Measured relative to `.scheduled_pickup_at`.

        `dt.timedelta(seconds=0)` if the `.restaurant` is on time or late.

        Goes together with `.restaurant_late`.
        """
        if not self.pickup_at:
            msg = "`.pickup_at` is not set"
            raise RuntimeError(msg)

        return max(dt.timedelta(), self.scheduled_pickup_at - self.pickup_at)

    @property
    def restaurant_late(self) -> dt.timedelta:
        """Time by which the `.restaurant` is late for pickup.

        Measured relative to `.scheduled_pickup_at`.

        `dt.timedelta(seconds=0)` if the `.restaurant` is on time or early.

        Goes together with `.restaurant_early`.
        """
        if not self.pickup_at:
            msg = "`.pickup_at` is not set"
            raise RuntimeError(msg)

        return max(dt.timedelta(), self.pickup_at - self.scheduled_pickup_at)

    @property
    def time_to_delivery(self) -> dt.timedelta:
        """Time the `.courier` took from `.pickup_address` to `.delivery_address`."""
        if not self.pickup_at:
            msg = "`.pickup_at` is not set"
            raise RuntimeError(msg)
        if not self.reached_delivery_at:
            msg = "`.reached_delivery_at` is not set"
            raise RuntimeError(msg)
        return self.reached_delivery_at - self.pickup_at

    @property
    def time_at_delivery(self) -> dt.timedelta:
        """Time the `.courier` stayed at the `.delivery_address`."""
        if not self.reached_delivery_at:
            msg = "`.reached_delivery_at` is not set"
            raise RuntimeError(msg)
        if not self.delivery_at:
            msg = "`.delivery_at` is not set"
            raise RuntimeError(msg)
        return self.delivery_at - self.reached_delivery_at

    @property
    def courier_waited_at_delivery(self) -> dt.timedelta:
        """Time the `.courier` waited at the `.delivery_address`."""
        if self._courier_waited_at_delivery:
            return self.time_at_delivery
        return dt.timedelta()

    @property
    def delivery_early(self) -> dt.timedelta:
        """Time by which a `.scheduled` order was early.

        Measured relative to `.scheduled_delivery_at`.

        `dt.timedelta(seconds=0)` if the delivery is on time or late.

        Goes together with `.delivery_late`.
        """
        if not self.scheduled:
            msg = "makes sense only for scheduled orders"
            raise AttributeError(msg)
        if not self.scheduled_delivery_at:
            msg = "`.scheduled_delivery_at` is not set"
            raise RuntimeError(msg)
        if not self.delivery_at:
            msg = "`.delivery_at` is not set"
            raise RuntimeError(msg)
        return max(dt.timedelta(), self.scheduled_delivery_at - self.delivery_at)

    @property
    def delivery_late(self) -> dt.timedelta:
        """Time by which a `.scheduled` order was late.

        Measured relative to `.scheduled_delivery_at`.

        `dt.timedelta(seconds=0)` if the delivery is on time or early.

        Goes together with `.delivery_early`.
        """
        if not self.scheduled:
            msg = "makes sense only for scheduled orders"
            raise AttributeError(msg)
        if not self.scheduled_delivery_at:
            msg = "`.scheduled_delivery_at` is not set"
            raise RuntimeError(msg)
        if not self.delivery_at:
            msg = "`.delivery_at` is not set"
            raise RuntimeError(msg)
        return max(dt.timedelta(), self.delivery_at - self.scheduled_delivery_at)

    @property
    def total_time(self) -> dt.timedelta:
        """Time from order placement to delivery for an `.ad_hoc` order."""
        if self.scheduled:
            msg = "scheduled orders have no `.total_time`"
            raise AttributeError(msg)
        if self.cancelled:
            msg = "cancelled orders have no `.total_time`"
            raise RuntimeError(msg)
        if not self.delivery_at:
            msg = "`.delivery_at` is not set"
            raise RuntimeError(msg)
        return self.delivery_at - self.placed_at

    @functools.cached_property
    def path(self) -> routing.Path:
        """The path by OSRM from `.pickup_address` to `.delivery_address`.

        Like the ones of a `GooglePath`, its `.waypoints`
        relate to `.pickup_address.city.southwest`.

        Cached because the underlying addresses never change.
        """
        city = self.pickup_address.city
        path = city.network.path(self.pickup_address, self.delivery_address)

        # OSRM knows nothing about the `city` => Set the origin here
        for waypoint in path.waypoints:
            waypoint.relate_to(city.southwest)

        return path

    # == Methods ==

    def draw(  # pragma: no cover
        self,
        *,
        google_maps: bool = False,
        show_overlaps: bool = False,
        dotted: bool = False,
    ) -> folium.Map:
        """Draw the path from `.pickup_address` to `.delivery_address`.

        Args:
            google_maps: whether to draw the path by Google Maps and not by OSRM;
                do not use this in an automated script because a path that is not
                in the database already triggers an API call and results in costs
            show_overlaps: whether to draw a transparent line;
                the more paths use the same street, the darker it gets
            dotted: whether to draw a dotted line (e.g., to compare two paths)

        Returns:
            `.pickup_address.map` for convenience in interactive usage
        """
        if google_maps:
            google_path = db.GooglePath.from_order(self, google_maps=True)
            waypoints = google_path.waypoints

            # A `GooglePath` is the same in both directions
            # => It may start at the `.delivery_address`
            if google_path.first_address is not self.pickup_address:
                waypoints = waypoints[::-1]

        else:
            waypoints = self.path.waypoints

        # First, plot the `.path` so that it is below the `folium.Circle`s

        locations = (
            self.pickup_address.location,
            *waypoints,
            self.delivery_address.location,
        )

        style = {
            "color": pkg_config.NEUTRAL_COLOR,
            "opacity": 0.5 if show_overlaps else 1,
            "weight": 4 if dotted else 2,
            # Alternating lengths of lines and gaps in pixels
            "dashArray": "1 8" if dotted else None,
        }

        label = f"#{self.id} by {'Google Maps' if google_maps else 'OSRM'}"

        # In contrast to a `folium.PolyLine`, the entire path lights up
        # when hovering over any part of it, and stays like that after a click
        line = folium.GeoJson(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        (location.longitude, location.latitude)
                        for location in locations
                    ],
                },
                "properties": {"Order": label},
            },
            style_function=lambda _: style,
            highlight_function=lambda _: {
                "color": pkg_config.HIGHLIGHT_COLOR,
                "opacity": 1,
                "weight": 5 if dotted else 3,
            },
            tooltip=f"Order {label}",
            popup=folium.GeoJsonPopup(fields=["Order"]),
            popup_keep_highlighted=True,
        )
        line.add_to(self.pickup_address.map)

        self.pickup_address.draw(
            radius=5,
            color=pkg_config.RESTAURANT_COLOR,
            fill_color=pkg_config.RESTAURANT_COLOR,
            fill_opacity=1,
            tooltip=f"{self.restaurant.name} (#{self.restaurant.id})",
        )

        self.delivery_address.draw(
            radius=5,
            color=pkg_config.CUSTOMER_COLOR,
            fill_color=pkg_config.CUSTOMER_COLOR,
            fill_opacity=1,
            tooltip=f"Customer #{self.customer.id}",
        )

        return self.pickup_address.map
