"""Test the `OrderHistory.aggregate_orders()` method."""

import datetime as dt
import random

import pytest

from tests import config as test_config
from tests.db.fake_data import factories
from velofy import config as pkg_config
from velofy import db
from velofy.forecasts import timify


@pytest.mark.db
class TestAggregateOrders:
    """Test the `OrderHistory.aggregate_orders()` method.

    The test cases are integration tests that model realistic scenarios.
    """

    @pytest.fixture
    def addresses_mock(self, db_session, mocker, monkeypatch):
        """A `Mock` whose `.return_value` are to be set ...

        ... to the `Address`es that are gridified. The `Address`es are
        all considered `Order.pickup_address`es for some `Order`s.

        This fixture also exists in `tests.db.test_grids`.
        """
        mock = mocker.Mock()
        query = mock.scalars.return_value.unique.return_value.all
        monkeypatch.setattr(db_session, "scalars", mock.scalars)

        return query

    @pytest.fixture
    def one_pixel_grid(self, db_session, city, restaurant, addresses_mock):
        """A persisted `Grid` with one `Pixel`.

        `restaurant` must be a dependency as otherwise the `restaurant.address`
        is not put into the database as an `Order.pickup_address`.
        """
        addresses_mock.return_value = [restaurant.address]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1
        grid = db.Grid.gridify(city=city, side_length=side_length)

        db_session.add(grid)

        assert len(grid.pixels) == 1  # sanity check

        return grid

    def test_no_orders(self, db_session, one_pixel_grid, restaurant):
        """Edge case that does not occur for real-life data."""
        db_session.commit()

        assert len(restaurant.orders) == 0  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        assert len(result) == 0

    def test_evenly_distributed_ad_hoc_orders(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """12 ad-hoc orders, one per operating hour."""
        # Create one order per hour and 12 orders in total
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        assert len(restaurant.orders) == 12  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # The resulting `pd.DataFrame` has 12 rows holding `1`s
        assert len(result) == 12
        assert result["n_orders"].min() == 1
        assert result["n_orders"].max() == 1
        assert result["n_orders"].sum() == 12

    def test_evenly_distributed_ad_hoc_orders_with_no_demand_late(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """10 ad-hoc orders, one per hour, no orders after 21."""
        # Create one order per hour and 10 orders in total
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END - 2,  # = 9 pm
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        assert len(restaurant.orders) == 10  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # `0`s fill the hours without demand at the end => 12 rows from 10 orders
        assert len(result) == 12
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 1
        assert result.iloc[:10]["n_orders"].sum() == 10
        assert result.iloc[10:]["n_orders"].sum() == 0

    def test_one_ad_hoc_order_every_other_hour(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """6 ad-hoc orders, one every other hour."""
        # Create one order every other hour
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
            2,
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        assert len(restaurant.orders) == 6  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # The resulting `pd.DataFrame` has 12 rows, 6 holding `0`s, and 6 holding `1`s
        assert len(result) == 12
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 1
        assert result["n_orders"].sum() == 6

    def test_one_ad_hoc_and_one_pre_order(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """1 ad-hoc and 1 scheduled order.

        The scheduled order is discarded.
        """
        ad_hoc_order = make_order(
            scheduled=False,
            restaurant=restaurant,
            placed_at=dt.datetime(
                *test_config.DATE,
                random.randint(  # hour
                    pkg_config.SERVICE_START,
                    pkg_config.SERVICE_END - 1,
                ),
                random.randint(0, 59),  # minute
            ),
        )
        db_session.add(ad_hoc_order)

        # The first scheduled delivery is at 11:45
        # => From noon on, all quarters of an hour are valid
        scheduled_hour = random.randint(
            pkg_config.SERVICE_START + 1,
            pkg_config.SERVICE_END - 1,
        )

        pre_order = make_order(
            scheduled=True,
            restaurant=restaurant,
            placed_at=dt.datetime(
                *test_config.DATE,
                scheduled_hour - 2,
                random.randint(0, 59),  # minute
            ),
            scheduled_delivery_at=dt.datetime(
                *test_config.DATE,
                scheduled_hour,
                15 * random.randint(0, 3),  # quarter of the hour
            ),
        )
        db_session.add(pre_order)

        db_session.commit()

        assert len(restaurant.orders) == 2  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # The resulting `pd.DataFrame` has 12 rows, 11 holding `0`s, one holding a `1`
        assert len(result) == 12
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 1
        assert result["n_orders"].sum() == 1

    def test_evenly_distributed_ad_hoc_orders_with_half_hour_time_steps(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """12 ad-hoc orders, one per hour, with 30 minute time windows.

        In half the time steps, there is no demand.
        """
        # Create one order in the first half of every hour and 12 orders in total
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, test_config.SHORT_TIME_STEP - 1),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        assert len(restaurant.orders) == 12  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.SHORT_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # 24 rows for the 24 30-minute time steps, alternating between `0` and `1`
        assert len(result) == 24
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 1
        assert result.iloc[::2]["n_orders"].sum() == 12
        assert result.iloc[1::2]["n_orders"].sum() == 0

    def test_ad_hoc_orders_over_two_days(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """First day 12 ad-hoc orders, one per operating hour ...

        ... and 6 orders, one every other hour on the second day.
        In total, there are 18 orders.
        """
        # Create one order per hour and 12 orders in total
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        # Create one order every other hour and 6 orders in total
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
            2,
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(
                    test_config.YEAR,
                    test_config.MONTH,
                    test_config.DAY + 1,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        assert len(restaurant.orders) == 18  # sanity check

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # The resulting `pd.DataFrame` has 24 rows, 12 for each day
        assert len(result) == 24
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 1
        assert result["n_orders"].sum() == 18

    @pytest.fixture
    def two_pixel_grid(
        self,
        db_session,
        city,
        make_address,
        make_restaurant,
        addresses_mock,
    ):
        """A persisted `Grid` with two `Pixel`s."""
        # One `Address` in the lower-left `Pixel`, ...
        address1 = make_address(latitude=48.8357377, longitude=2.2517412)
        # ... and another one in the upper-right one
        address2 = make_address(latitude=48.8898312, longitude=2.4357622)

        addresses_mock.return_value = [address1, address2]

        # Create `Restaurant`s at the two addresses
        make_restaurant(address=address1)
        make_restaurant(address=address2)

        # This creates four `Pixel`s, two of which have no `pickup_address`
        side_length = max(city.total_x // 2, city.total_y // 2) + 1

        grid = db.Grid.gridify(city=city, side_length=side_length)

        db_session.add(grid)

        assert len(grid.pixels) == 2  # sanity check

        return grid

    def test_two_pixels_with_shifted_orders(
        self,
        db_session,
        two_pixel_grid,
        make_order,
    ):
        """One restaurant with one order every other hour ...

        ... and another restaurant with two orders per hour.
        In total, there are 30 orders.
        """
        address1, address2 = two_pixel_grid.city.addresses
        # Rarely, an `Address` may have several `Restaurant`s in the real dataset
        restaurant1, restaurant2 = address1.restaurants[0], address2.restaurants[0]

        # Create one order every other hour for `restaurant1`
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
            2,
        ):
            order = make_order(
                scheduled=False,
                restaurant=restaurant1,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    hour,
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        # Create two orders per hour for `restaurant2`
        for hour in range(
            pkg_config.SERVICE_START,  # = 11 am
            pkg_config.SERVICE_END,  # = 11 pm
        ):
            for _ in range(2):
                order = make_order(
                    scheduled=False,
                    restaurant=restaurant2,
                    placed_at=dt.datetime(
                        *test_config.DATE,
                        hour,
                        random.randint(0, 59),  # minute
                    ),
                )
                db_session.add(order)

        db_session.commit()

        # sanity checks
        assert len(restaurant1.orders) == 6
        assert len(restaurant2.orders) == 24

        oh = timify.OrderHistory(
            grid=two_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # The resulting `pd.DataFrame` has 24 rows, 12 for each pixel
        assert len(result) == 24
        assert result["n_orders"].min() == 0
        assert result["n_orders"].max() == 2
        assert result["n_orders"].sum() == 30

    def test_orders_at_the_edges_of_half_hour_time_steps(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """4 ad-hoc orders, at the first and last second of 2 time steps."""
        hour = random.randint(
            pkg_config.SERVICE_START,
            pkg_config.SERVICE_END - 1,
        )

        for minute, second in ((0, 0), (29, 59), (30, 0), (59, 59)):
            order = make_order(
                scheduled=False,
                restaurant=restaurant,
                placed_at=dt.datetime(*test_config.DATE, hour, minute, second),
            )
            db_session.add(order)

        db_session.commit()

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.SHORT_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # Each order lands in the time step it was placed in
        pixel_id = one_pixel_grid.pixels[0].id
        first_step = dt.datetime(*test_config.DATE, hour, 0)
        second_step = dt.datetime(*test_config.DATE, hour, 30)
        assert result.loc[(pixel_id, first_step), "n_orders"] == 2
        assert result.loc[(pixel_id, second_step), "n_orders"] == 2
        assert result["n_orders"].sum() == 4

    def test_another_grid_in_the_same_city(
        self,
        db_session,
        city,
        one_pixel_grid,
        restaurant,
        make_order,
    ):
        """1 ad-hoc order whose address is also in another grid."""
        # Another `side_length` => Another grid with the same address
        other_grid = db.Grid.gridify(
            city=city,
            side_length=one_pixel_grid.side_length + 1,
        )
        db_session.add(other_grid)

        order = make_order(
            scheduled=False,
            restaurant=restaurant,
            placed_at=dt.datetime(
                *test_config.DATE,
                random.randint(  # hour
                    pkg_config.SERVICE_START,
                    pkg_config.SERVICE_END - 1,
                ),
                random.randint(0, 59),  # minute
            ),
        )
        db_session.add(order)

        db_session.commit()

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # Only the pixel of the `one_pixel_grid` shows up
        pixel_ids = result.index.get_level_values("pixel_id").unique()
        assert pixel_ids.tolist() == [one_pixel_grid.pixels[0].id]
        assert result["n_orders"].sum() == 1

    def test_another_city(
        self,
        db_session,
        city_data,
        one_pixel_grid,
        restaurant,
        make_restaurant,
        make_order,
        addresses_mock,
    ):
        """2 ad-hoc orders, one in the `city` and one in another city."""
        # Same bounds as the `city` => Same coordinates in `Grid.gridify()`
        other_city = db.City(**{**city_data, "id": 2, "name": "Lyon"})
        other_address = factories.AddressFactory.build()
        other_city.addresses.append(other_address)
        other_restaurant = make_restaurant(address=other_address)

        addresses_mock.return_value = [other_address]
        other_grid = db.Grid.gridify(
            city=other_city,
            side_length=one_pixel_grid.side_length,
        )
        db_session.add(other_grid)

        for restaurant_ in (restaurant, other_restaurant):
            order = make_order(
                scheduled=False,
                restaurant=restaurant_,
                placed_at=dt.datetime(
                    *test_config.DATE,
                    random.randint(  # hour
                        pkg_config.SERVICE_START,
                        pkg_config.SERVICE_END - 1,
                    ),
                    random.randint(0, 59),  # minute
                ),
            )
            db_session.add(order)

        db_session.commit()

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=test_config.LONG_TIME_STEP,
        )

        result = oh.aggregate_orders()

        # Only the order in the `city` shows up
        pixel_ids = result.index.get_level_values("pixel_id").unique()
        assert pixel_ids.tolist() == [one_pixel_grid.pixels[0].id]
        assert result["n_orders"].sum() == 1

    @pytest.mark.parametrize(
        ["time_step", "offset", "last_time"],
        [
            (60, 0, dt.time(22, 0)),
            (60, 15, dt.time(22, 15)),
            (60, 30, dt.time(22, 30)),
            (60, 45, dt.time(22, 45)),
            (30, 0, dt.time(22, 30)),
            (30, 15, dt.time(22, 45)),
            (15, 0, dt.time(22, 45)),
        ],
    )
    def test_time_steps_with_an_offset(
        self,
        db_session,
        one_pixel_grid,
        restaurant,
        make_order,
        time_step,
        offset,
        last_time,
    ):
        """2 ad-hoc orders per quarter of an hour on two days.

        They are placed in the first and the last minute of a quarter.
        """
        opening = dt.datetime(*test_config.DATE, pkg_config.SERVICE_START)
        n_quarters = 4 * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)

        for day in range(2):
            for quarter in range(n_quarters):
                for minute in (0, 14):
                    order = make_order(
                        scheduled=False,
                        restaurant=restaurant,
                        placed_at=opening
                        + dt.timedelta(days=day, minutes=15 * quarter + minute),
                    )
                    db_session.add(order)

        db_session.commit()

        oh = timify.OrderHistory(
            grid=one_pixel_grid,
            time_step=time_step,
            offset=offset,
        )

        result = oh.aggregate_orders()

        n_time_steps = 60 * 12 // time_step
        assert len(result) == 2 * n_time_steps

        for day in range(2):
            daily = result.iloc[day * n_time_steps : (day + 1) * n_time_steps]
            start_ats = daily.index.get_level_values("start_at")
            date = opening.date() + dt.timedelta(days=day)
            assert start_ats[0] == dt.datetime.combine(date, dt.time(11, offset))
            assert start_ats[-1] == dt.datetime.combine(date, last_time)

            # With an offset, the last time step is cut off when the platform closes
            n_orders = 2 * time_step // 15
            n_orders_at_end = 2 * (time_step - offset) // 15
            assert daily["n_orders"].tolist() == (
                [n_orders] * (n_time_steps - 1) + [n_orders_at_end]
            )
