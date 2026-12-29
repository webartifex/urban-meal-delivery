"""Factory to create `Order` and `ReplayedOrder` instances."""

import datetime as dt

import factory
from factory import alchemy

from tests.db.fake_data.factories import utils
from velofy import db


class ReplayedOrderFactory(alchemy.SQLAlchemyModelFactory):
    """Create instances of the `db.ReplayedOrder` model.

    The `.actual` order may be an ad-hoc or a scheduled `Order`.
    For the latter, the simulated timestamps are calculated backwards
    from `.scheduled_delivery_at` as in the `ScheduledOrderFactory`.
    """

    class Meta:
        model = db.ReplayedOrder

    # Generic columns
    # simulation -> set by the `make_replay_order` fixture for better control
    # actual (`Order`) -> set by the `make_replay_order` fixture for better control

    # `Order`-type related columns
    ad_hoc = factory.LazyAttribute(lambda obj: obj.actual.ad_hoc)
    placed_at = factory.LazyAttribute(lambda obj: obj.actual.placed_at)
    scheduled_delivery_at = factory.LazyAttribute(
        lambda obj: obj.actual.scheduled_delivery_at,
    )
    cancelled_at = None

    # The waiting times below resemble the ones of the real ad-hoc `Order`s
    # => Roughly from their 5% quantile to a bit above their median

    # Restaurant-related columns
    estimated_prep_duration = 1200
    restaurant_notified_at = factory.LazyAttribute(
        lambda obj: (
            obj.placed_at + utils.random_timespan(min_seconds=20, max_seconds=120)
            if obj.ad_hoc
            else obj.scheduled_delivery_at
            - utils.random_timespan(min_minutes=45, max_minutes=50)
        ),
    )
    restaurant_confirmed_at = factory.LazyAttribute(
        lambda obj: (
            obj.restaurant_notified_at
            + utils.random_timespan(min_seconds=10, max_seconds=60)
        ),
    )
    restaurant_ready_at = factory.LazyAttribute(
        lambda obj: (
            obj.restaurant_confirmed_at
            + dt.timedelta(seconds=obj.estimated_prep_duration)
            + utils.random_timespan(min_seconds=5, max_seconds=180)
        ),
    )

    # Dispatch-related columns
    dispatch_at = factory.LazyAttribute(
        lambda obj: (
            obj.placed_at + utils.random_timespan(min_seconds=15, max_seconds=120)
            if obj.ad_hoc
            else obj.scheduled_delivery_at
            - utils.random_timespan(min_minutes=40, max_minutes=45)
        ),
    )
    first_estimated_delivery_at = factory.LazyAttribute(
        lambda obj: (
            obj.restaurant_notified_at
            + dt.timedelta(seconds=obj.estimated_prep_duration)
            + dt.timedelta(minutes=10)
        ),
    )
    # courier -> set by the `make_replay_order` fixture for better control
    courier_notified_at = factory.LazyAttribute(
        lambda obj: (
            obj.dispatch_at + utils.random_timespan(min_seconds=5, max_seconds=90)
        ),
    )
    courier_accepted_at = factory.LazyAttribute(
        lambda obj: (
            obj.courier_notified_at
            + utils.random_timespan(min_seconds=5, max_seconds=45)
        ),
    )
    utilization = None

    # Pickup-related columns
    reached_pickup_at = factory.LazyAttribute(
        lambda obj: (
            obj.restaurant_ready_at
            + utils.random_timespan(min_seconds=5, max_seconds=60)
        ),
    )
    pickup_at = factory.LazyAttribute(
        lambda obj: (
            obj.reached_pickup_at
            + utils.random_timespan(min_seconds=5, max_seconds=300)
        ),
    )
    left_pickup_at = factory.LazyAttribute(
        lambda obj: (
            obj.pickup_at + utils.random_timespan(min_seconds=15, max_seconds=180)
        ),
    )

    # Delivery-related columns
    reached_delivery_at = factory.LazyAttribute(
        lambda obj: (
            obj.left_pickup_at + utils.random_timespan(min_minutes=1, max_minutes=8)
        ),
    )
    delivery_at = factory.LazyAttribute(
        lambda obj: (
            obj.reached_delivery_at
            + utils.random_timespan(min_seconds=35, max_seconds=270)
        ),
    )

    @factory.post_generation
    def post(obj, _create, _extracted, **_kwargs):  # noqa: B902,C901,N805
        """Discard timestamps that occur after cancellation."""
        if obj.cancelled_at:
            if obj.cancelled_at <= obj.restaurant_notified_at:
                obj.restaurant_notified_at = None
            if obj.cancelled_at <= obj.restaurant_confirmed_at:
                obj.restaurant_confirmed_at = None
            if obj.cancelled_at <= obj.restaurant_ready_at:
                obj.restaurant_ready_at = None
            if obj.cancelled_at <= obj.dispatch_at:
                obj.dispatch_at = None
            if obj.cancelled_at <= obj.courier_notified_at:
                obj.courier_notified_at = None
            if obj.cancelled_at <= obj.courier_accepted_at:
                obj.courier_accepted_at = None
            if obj.cancelled_at <= obj.reached_pickup_at:
                obj.reached_pickup_at = None
            if obj.cancelled_at <= obj.pickup_at:
                obj.pickup_at = None
            if obj.cancelled_at <= obj.left_pickup_at:
                obj.left_pickup_at = None
            if obj.cancelled_at <= obj.reached_delivery_at:
                obj.reached_delivery_at = None
            if obj.cancelled_at <= obj.delivery_at:
                obj.delivery_at = None
