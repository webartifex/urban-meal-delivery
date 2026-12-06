"""Provide the ORM's `ReplayedOrder` model."""

import datetime as dt

import sqlalchemy as sa
from sqlalchemy import orm

from velofy import db
from velofy.db import meta


class ReplayedOrder(meta.Base):
    """A simulated order by a `Customer` of the platform."""

    __tablename__ = "replayed_orders"

    # Generic columns
    simulation_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
    )
    actual_order_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
    )

    # `Order`-type related columns
    # `.ad_hoc` is part of a `ForeignKeyConstraint`
    # => The type (i.e., ad-hoc or scheduled) matches the `.actual` order's
    ad_hoc: orm.Mapped[bool] = orm.mapped_column(
        sa.Boolean,
        nullable=False,
    )
    placed_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
        nullable=False,
    )
    # Depending on `.ad_hoc`, `.scheduled_delivery_at` is either filled in or not
    scheduled_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    # If an order is cancelled in a simulation,
    # some of the columns below do not apply anymore
    cancelled_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )

    # Restaurant-related columns
    # Durations are measured in seconds
    estimated_prep_duration: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
        nullable=True,
    )
    restaurant_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    restaurant_confirmed_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    restaurant_ready_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )

    # Dispatch-related columns
    dispatch_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    first_estimated_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    courier_id: orm.Mapped[int | None] = orm.mapped_column(
        sa.Integer,
        nullable=True,
        index=True,
    )
    courier_notified_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    courier_accepted_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    # The utilization is measured in percent
    utilization: orm.Mapped[int | None] = orm.mapped_column(
        sa.SmallInteger,
        nullable=True,
    )

    # Pickup-related columns
    reached_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    left_pickup_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )

    # Delivery-related columns
    reached_delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )
    delivery_at: orm.Mapped[dt.datetime | None] = orm.mapped_column(
        sa.DateTime,
        nullable=True,
    )

    # Constraints
    __table_args__ = (
        # All foreign keys `RESTRICT`
        # because data of finished stages must never change through cascades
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
        # The check constraints model some of the assumptions made in the simulations
        sa.CheckConstraint(
            # `.scheduled_delivery_at` is set exactly for scheduled orders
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
            """
                NOT (
                    ad_hoc IS TRUE
                    AND (
                        EXTRACT(HOUR FROM placed_at) < 11
                        OR
                        EXTRACT(HOUR FROM placed_at) > 22
                    )
                )
            """,
            name="ad_hoc_orders_within_business_hours",
        ),
        sa.CheckConstraint(
            """
                NOT (
                    ad_hoc IS FALSE
                    AND (
                        (
                            EXTRACT(HOUR FROM scheduled_delivery_at) <= 11
                            AND
                            NOT (
                                EXTRACT(HOUR FROM scheduled_delivery_at) = 11
                                AND
                                EXTRACT(MINUTE FROM scheduled_delivery_at) = 45
                            )
                        )
                        OR
                        EXTRACT(HOUR FROM scheduled_delivery_at) > 22
                    )
                )
            """,
            name="scheduled_orders_within_business_hours",
        ),
        sa.CheckConstraint(
            """
                (
                    EXTRACT(MINUTES FROM scheduled_delivery_at)::INTEGER
                    % 15 = 0
                )
                AND
                (
                    EXTRACT(SECONDS FROM scheduled_delivery_at)::INTEGER
                    = 0
                )
            """,
            name="scheduled_orders_must_be_at_quarters_of_an_hour",
        ),
        sa.CheckConstraint(
            """
                NOT (
                    EXTRACT(EPOCH FROM scheduled_delivery_at - placed_at) < 1800
                )
            """,
            name="scheduled_orders_not_within_30_minutes",
        ),
        sa.CheckConstraint(
            # Simulated orders must fill in all timing and dispatch columns
            # => Cancelled orders are exempt as the optimized KPIs exclude them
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
            name="orders_must_be_either_cancelled_or_fully_simulated",
        ),
        sa.CheckConstraint(
            # Simulations only allow cancellations before the pickup (simplification)
            # => 685 of 23,487 actual cancellations after pickup count as delivered
            """
                NOT (  -- Only occurred in 528 of 660,608 orders in the actual data.
                    cancelled_at IS NOT NULL
                    AND
                    pickup_at IS NOT NULL
                )
                AND
                NOT (  -- Only occurred in 176 of 660,608 orders in the actual data.
                    cancelled_at IS NOT NULL
                    AND
                    left_pickup_at IS NOT NULL
                )
                AND
                NOT (  -- Never occurred in the actual data.
                    cancelled_at IS NOT NULL
                    AND
                    reached_delivery_at IS NOT NULL
                )
                AND
                NOT (  -- Never occurred in the actual data.
                    cancelled_at IS NOT NULL
                    AND
                    delivery_at IS NOT NULL
                )
            """,
            name="cancellations_may_only_occur_before_pickup",
        ),
        sa.CheckConstraint(
            # One value models the actual prep duration and buffer together
            # => Their upper limits of 2700 and 900 add up to 3600
            "0 <= estimated_prep_duration AND estimated_prep_duration <= 3600",
            name="estimated_prep_duration_between_0_and_3600",
        ),
        sa.CheckConstraint(
            # Prep time estimates are still rounded to whole minutes
            # => Other estimates are unlikely to change the simulation results
            "estimated_prep_duration % 60 = 0",
            name="estimated_prep_duration_must_be_whole_minutes",
        ),
        sa.CheckConstraint(
            # A modeled `.utilization` must be realistic
            # => It follows from the actual `.capacity` and `.utilization`
            "0 <= utilization AND utilization <= 100",
            name="utilization_between_0_and_100",
        ),
        sa.CheckConstraint(
            # The platform operates from 11 am to 11 pm
            # => All orders are dispatched between 11 am and midnight
            """
                NOT (
                    EXTRACT(HOUR FROM restaurant_notified_at) < 11
                    OR
                    EXTRACT(HOUR FROM dispatch_at) < 11
                )
            """,
            name="orders_dispatched_in_business_hours",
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
                    "cancelled_at > restaurant_notified_at",
                    "cancelled_at > restaurant_confirmed_at",
                    "cancelled_at > restaurant_ready_at",
                    "cancelled_at > dispatch_at",
                    "cancelled_at > courier_notified_at",
                    "cancelled_at > courier_accepted_at",
                    "cancelled_at > reached_pickup_at",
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
    )

    # Relationships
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

    # Convenience properties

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
