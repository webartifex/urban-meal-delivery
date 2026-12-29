"""Provide the ORM's `ReplayedOrder` model."""

import datetime as dt

import sqlalchemy as sa
from sqlalchemy import orm

from velofy import config as pkg_config
from velofy import db
from velofy.db import meta


class ReplayedOrder(meta.Base):
    """A simulated order by a `Customer` of the platform."""

    __tablename__ = "replayed_orders"

    # == Columns ==

    simulation_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    actual_order_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    # `.ad_hoc` is part of a `ForeignKeyConstraint`
    # => The type (i.e., ad-hoc or scheduled) matches the `.actual` order's
    ad_hoc: orm.Mapped[bool] = orm.mapped_column(
        sa.Boolean,
    )

    placed_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    # Depending on `.ad_hoc`, `.scheduled_delivery_at` is either filled in or not
    scheduled_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # If an order is cancelled in a simulation,
    # some of the columns below do not apply anymore
    cancelled_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # -- Restaurant --

    # The duration is measured in seconds
    estimated_prep_duration: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
    )

    restaurant_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    restaurant_confirmed_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    restaurant_ready_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # -- Dispatch --

    dispatch_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    first_estimated_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    courier_id: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
    )

    courier_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    courier_accepted_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # The original data do not document the meaning of the `utilization`
    # => A per-order percentage from 1 to 100, independent of the courier's bag
    utilization: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
    )

    # -- Pickup --

    reached_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    left_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # -- Delivery --

    reached_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "simulation_id",
            "actual_order_id",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["simulation_id"],
            ["replay_simulations.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actual_order_id", "ad_hoc"],
            ["orders.id", "orders.ad_hoc"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        # They model some of the assumptions made in the simulations
        #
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
        # Simulated orders must fill in all timing and dispatch columns
        # => Cancelled orders are exempt as the optimized KPIs exclude them
        sa.CheckConstraint(
            """
            cancelled_at IS NOT NULL
            OR
            (
                restaurant_notified_at IS NOT NULL
                AND
                restaurant_confirmed_at IS NOT NULL
                AND
                restaurant_ready_at IS NOT NULL
                AND
                dispatch_at IS NOT NULL
                AND
                courier_id IS NOT NULL
                AND
                courier_notified_at IS NOT NULL
                AND
                courier_accepted_at IS NOT NULL
                AND
                reached_pickup_at IS NOT NULL
                AND
                pickup_at IS NOT NULL
                AND
                left_pickup_at IS NOT NULL
                AND
                reached_delivery_at IS NOT NULL
                AND
                delivery_at IS NOT NULL
            )
            """,
            name="cancelled_or_fully_simulated",
        ),
        # Simulations only allow cancellations before the pickup (simplification)
        # => 685 of 23,487 actual cancellations after pickup count as delivered
        sa.CheckConstraint(
            """
            NOT (  -- Only occurred in 528 of 660,608 orders in the actual data
                cancelled_at IS NOT NULL
                AND
                pickup_at IS NOT NULL
            )
            AND
            NOT (  -- Only occurred in 176 of 660,608 orders in the actual data
                cancelled_at IS NOT NULL
                AND
                left_pickup_at IS NOT NULL
            )
            AND
            NOT (  -- Never occurred in the actual data
                cancelled_at IS NOT NULL
                AND
                reached_delivery_at IS NOT NULL
            )
            AND
            NOT (  -- Never occurred in the actual data
                cancelled_at IS NOT NULL
                AND
                delivery_at IS NOT NULL
            )
            """,
            name="cancellations_only_before_pickup",
        ),
        # One value models the actual prep duration and buffer together
        # => Their upper limits of 2700 and 900 add up to 3600
        sa.CheckConstraint(
            """
            0 <= estimated_prep_duration
            AND
            estimated_prep_duration <= 3600
            """,
            name="estimated_prep_duration_from_0_to_3600",
        ),
        # Prep time estimates are still rounded to whole minutes
        # => Other estimates are unlikely to change the simulation results
        sa.CheckConstraint(
            "estimated_prep_duration % 60 = 0",
            name="estimated_prep_duration_in_whole_minutes",
        ),
        # Same range as the `Order.utilization`
        sa.CheckConstraint(
            """
            0 <= utilization
            AND
            utilization <= 100
            """,
            name="utilization_from_0_to_100",
        ),
        # The platform operates from 11 am to 11 pm
        # => All orders are dispatched between 11 am and midnight
        sa.CheckConstraint(
            f"""
            NOT (
                EXTRACT(HOUR FROM restaurant_notified_at) < {meta.FIRST_HOUR}
                OR
                EXTRACT(HOUR FROM dispatch_at) < {meta.FIRST_HOUR}
            )
            """,
            name="orders_dispatched_in_operating_hours",
        ),
        *(
            # The timestamps must be in the same order as in `Order`, extended by
            # `.restaurant_ready_at` and without the non-simulated columns
            sa.CheckConstraint(
                constraint,
                name=f"ordered_timestamps_{index}",
            )
            for index, constraint in enumerate(
                (
                    "placed_at < scheduled_delivery_at",
                    "placed_at < cancelled_at",
                    "placed_at < restaurant_notified_at",
                    "placed_at < restaurant_confirmed_at",
                    "placed_at < restaurant_ready_at",
                    "placed_at < dispatch_at",
                    "placed_at < first_estimated_delivery_at",
                    "placed_at < courier_notified_at",
                    "placed_at < courier_accepted_at",
                    "placed_at < reached_pickup_at",
                    "placed_at < pickup_at",
                    "placed_at < left_pickup_at",
                    "placed_at < reached_delivery_at",
                    "placed_at < delivery_at",
                    "restaurant_notified_at < cancelled_at",
                    "restaurant_confirmed_at < cancelled_at",
                    "restaurant_ready_at < cancelled_at",
                    "dispatch_at < cancelled_at",
                    "courier_notified_at < cancelled_at",
                    "courier_accepted_at < cancelled_at",
                    "reached_pickup_at < cancelled_at",
                    "restaurant_notified_at < restaurant_confirmed_at",
                    "restaurant_notified_at < restaurant_ready_at",
                    "restaurant_notified_at < pickup_at",
                    "restaurant_confirmed_at < restaurant_ready_at",
                    "restaurant_confirmed_at < pickup_at",
                    "restaurant_ready_at < pickup_at",
                    "dispatch_at < first_estimated_delivery_at",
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
            "ix_replayed_orders_on_courier_id",
            "courier_id",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    simulation: orm.Mapped[db.ReplaySimulation] = orm.relationship(
        "ReplaySimulation",
        back_populates="orders",
    )

    actual: orm.Mapped[db.Order] = orm.relationship(
        "Order",
        back_populates="replays",
    )

    # No `back_populates` => `Courier.orders` holds only actual `Order`s
    courier: orm.Mapped[db.Courier | None] = orm.relationship(
        "Courier",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(#{self.actual_order_id})>"

    # == Properties ==

    @property
    def customer(self) -> db.Customer:
        """Alias of `.actual.customer`."""
        return self.actual.customer

    @property
    def restaurant(self) -> db.Restaurant:
        """Alias of `.actual.restaurant`."""
        return self.actual.restaurant

    @property
    def pickup_address(self) -> db.Address:
        """Alias of `.actual.pickup_address`."""
        return self.actual.pickup_address

    @property
    def delivery_address(self) -> db.Address:
        """Alias of `.actual.delivery_address`."""
        return self.actual.delivery_address
