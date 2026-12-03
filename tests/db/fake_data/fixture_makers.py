"""Fixture factories for testing the ORM layer with fake data."""

import pytest

from tests.db.fake_data import factories


@pytest.fixture
def make_address(city):
    """Replaces `AddressFactory.build()`: Create an `Address` in the `city`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.AddressFactory.reset_sequence(1)

    def func(**kwargs):
        """Create an `Address` object in the `city`."""
        address = factories.AddressFactory.build(**kwargs)

        city.addresses.append(address)

        return address

    return func


@pytest.fixture
def make_courier():
    """Replaces `CourierFactory.build()`: Create a `Courier`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.CourierFactory.reset_sequence(1)

    def func(**kwargs):
        """Create a new `Courier` object."""
        return factories.CourierFactory.build(**kwargs)

    return func


@pytest.fixture
def make_customer():
    """Replaces `CustomerFactory.build()`: Create a `Customer`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.CustomerFactory.reset_sequence(1)

    def func(**kwargs):
        """Create a new `Customer` object."""
        return factories.CustomerFactory.build(**kwargs)

    return func


@pytest.fixture
def make_restaurant(make_address):
    """Replaces `RestaurantFactory.build()`: Create a `Restaurant`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.RestaurantFactory.reset_sequence(1)

    def func(address=None, **kwargs):
        """Create a new `Restaurant` object.

        If no `address` is provided, a new `Address` is created.
        """
        if address is None:
            address = make_address()

        restaurant = factories.RestaurantFactory.build(**kwargs)

        address.restaurants.append(restaurant)

        return restaurant

    return func


@pytest.fixture
def make_order(make_address, make_courier, make_customer, make_restaurant):
    """Replaces `OrderFactory.build()`: Create a `Order`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.AdHocOrderFactory.reset_sequence(1)

    def func(*, scheduled=False, restaurant=None, courier=None, **kwargs):
        """Create a new `Order` object.

        Each `Order` is made by a new `Customer` with a unique `Address` for delivery.

        Args:
            scheduled: if an `Order` is a pre-order
            restaurant: who receives the `Order`; defaults to a new `Restaurant`
            courier: who delivered the `Order`; defaults to a new `Courier`
            **kwargs: additional keyword arguments forwarded to the `OrderFactory`

        Returns:
            order
        """
        if scheduled:
            factory_cls = factories.ScheduledOrderFactory
        else:
            factory_cls = factories.AdHocOrderFactory

        if restaurant is None:
            restaurant = make_restaurant()
        if courier is None:
            courier = make_courier()

        order = factory_cls.build(
            customer=make_customer(),  # assume a unique `Customer` per order
            courier=courier,
            pickup_address=restaurant.address,  # no `Address` history
            delivery_address=make_address(),  # unique `Customer` => New `Address`
            **kwargs,
        )

        restaurant.orders.append(order)

        return order

    return func


@pytest.fixture
def make_replay_order(make_order, simulation):
    """Replaces `ReplayedOrderFactory.build()`: Create a `ReplayedOrder`."""
    # Identifiers start at 1 in every test, independent of the test order
    factories.ReplayedOrderFactory.reset_sequence(1)

    def func(*, scheduled=False, order=None, **kwargs):
        """Create a new `ReplayedOrder` object.

        Each `ReplayOrder` is made by a new `Customer` with a unique `Address`.

        Args:
            scheduled: if an `Order` is a pre-order
            order: the `Order` that is replayed
            **kwargs: keyword arguments forwarded to the `ReplayedOrderFactory`

        Returns:
            order

        Raises:
            RuntimeError: if `scheduled=True` is passed in
                together with an ad-hoc `order`
        """
        if scheduled:
            if order and order.ad_hoc is False:
                msg = "`order` must be scheduled"
                raise RuntimeError(msg)

            if order is None:
                order = make_order(scheduled=True)

        elif order is None:
            order = make_order()

        return factories.ReplayedOrderFactory.build(
            simulation=simulation,
            actual=order,
            courier=order.courier,
            **kwargs,
        )

    return func
