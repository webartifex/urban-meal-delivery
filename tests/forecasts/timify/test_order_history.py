"""Test the basic functionalities in the `OrderHistory` class."""

import datetime as dt

import pandas as pd
import pytest

from tests import config as test_config
from velofy.forecasts import timify


class TestSpecialMethods:
    """Test the special methods in `OrderHistory`."""

    def test_instantiate(self, order_history):
        """Test `OrderHistory.__init__()`."""
        assert order_history is not None

    @pytest.mark.parametrize("time_step", [0, 45, 90])
    def test_invalid_time_step(self, grid, time_step):
        """The `time_step` must be one of the `TIME_STEPS`."""
        with pytest.raises(ValueError, match="`time_step` must be"):
            timify.OrderHistory(grid=grid, time_step=time_step)

    @pytest.mark.parametrize(
        ["time_step", "offset"],
        [(60, -15), (60, 10), (60, 60), (30, 30), (30, 45), (15, 15)],
    )
    def test_invalid_offset(self, grid, time_step, offset):
        """The `offset` must be divisible by 15 and shorter than a time step."""
        with pytest.raises(ValueError, match="`offset` must be"):
            timify.OrderHistory(grid=grid, time_step=time_step, offset=offset)


class TestProperties:
    """Test the properties in `OrderHistory`."""

    @pytest.mark.parametrize("time_step", test_config.TIME_STEPS)
    def test_time_step(self, grid, time_step):
        """Test `OrderHistory.time_step` property."""
        order_history = timify.OrderHistory(grid=grid, time_step=time_step)

        result = order_history.time_step

        assert result == time_step

    def test_totals(self, order_history, order_totals):
        """Test `OrderHistory.totals` property.

        The result of the `OrderHistory.aggregate_orders()` method call
        is cached in the `OrderHistory.totals` property.

        Note: `OrderHistory.aggregate_orders()` is not called as
        `OrderHistory._data` is already set in the `order_history` fixture.
        """
        result = order_history.totals

        assert result is order_totals

    def test_totals_is_cached(self, order_history, monkeypatch):
        """Test `OrderHistory.totals` property.

        The result of the `OrderHistory.aggregate_orders()` method call
        is cached in the `OrderHistory.totals` property.

        Note: We make `OrderHistory.aggregate_orders()` return a `sentinel`
        that is cached into `OrderHistory._data`, which must be unset first.
        """
        monkeypatch.setattr(order_history, "_data", None)
        sentinel = pd.DataFrame()
        monkeypatch.setattr(order_history, "aggregate_orders", lambda: sentinel)

        result1 = order_history.totals
        result2 = order_history.totals

        assert result1 is result2
        assert result1 is sentinel


class TestMethods:
    """Test various methods in `OrderHistory`."""

    def test_first_order_at_existing_pixel(self, order_history, good_pixel_id):
        """Test `OrderHistory.first_order_at()` with good input."""
        result = order_history.first_order_at(good_pixel_id)

        assert result == test_config.START

    def test_first_order_at_non_existing_pixel(self, order_history):
        """Test `OrderHistory.first_order_at()` with bad input."""
        with pytest.raises(
            LookupError,
            match="`pixel_id` has no ad-hoc orders in the `grid`",
        ):
            order_history.first_order_at(-1)

    def test_last_order_at_existing_pixel(self, order_history, good_pixel_id):
        """Test `OrderHistory.last_order_at()` with good input."""
        result = order_history.last_order_at(good_pixel_id)

        one_time_step = dt.timedelta(minutes=test_config.LONG_TIME_STEP)
        assert result == test_config.END - one_time_step

    def test_last_order_at_non_existing_pixel(self, order_history):
        """Test `OrderHistory.last_order_at()` with bad input."""
        with pytest.raises(
            LookupError,
            match="`pixel_id` has no ad-hoc orders in the `grid`",
        ):
            order_history.last_order_at(-1)
