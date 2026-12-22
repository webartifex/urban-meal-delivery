"""Test the code generating time series with the order totals.

Unless otherwise noted, each `time_step` is 60 minutes long implying
12 time steps per day (i.e., we use `LONG_TIME_STEP` by default).
"""

import datetime as dt

import pandas as pd
import pytest

from tests import config as test_config
from velofy import config as pkg_config
from velofy.forecasts import timify


@pytest.fixture
def good_predict_at():
    """A `predict_at` within `START`-`END` and ...

    ... a long enough history so that either `SHORT_TRAIN_HORIZON`
    or `LONG_TRAIN_HORIZON` works.
    """
    return dt.datetime(
        test_config.END.year,
        test_config.END.month,
        test_config.END.day,
        test_config.NOON,
        0,
    )


@pytest.fixture
def bad_predict_at():
    """A `predict_at` within `START`-`END` but ...

    ... not a long enough history so that both `SHORT_TRAIN_HORIZON`
    and `LONG_TRAIN_HORIZON` do not work.
    """
    predict_day = test_config.END - dt.timedelta(weeks=6, days=1)
    return dt.datetime(
        predict_day.year,
        predict_day.month,
        predict_day.day,
        test_config.NOON,
        0,
    )


class TestMakeHorizontalTimeSeries:
    """Test the `OrderHistory.make_horizontal_ts()` method."""

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_wrong_pixel(self, order_history, good_predict_at, train_horizon):
        """A `pixel_id` that is not in the `grid`."""
        with pytest.raises(LookupError):
            order_history.make_horizontal_ts(
                pixel_id=999_999,
                predict_at=good_predict_at,
                train_horizon=train_horizon,
            )

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_are_series(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The time series come as a `pd.Series`."""
        result = order_history.make_horizontal_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        assert isinstance(training_ts, pd.Series)
        assert training_ts.name == "n_orders"
        assert isinstance(actuals_ts, pd.Series)
        assert actuals_ts.name == "n_orders"

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_have_correct_length(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The length of a training time series must be a multiple of `7` ...

        ... whereas the time series with the actual order counts has only `1` value.
        """
        result = order_history.make_horizontal_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        assert len(training_ts) == 7 * train_horizon
        assert len(actuals_ts) == 1

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_frequency_is_number_of_weekdays(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The `frequency` must be `7`."""
        result = order_history.make_horizontal_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        _, frequency, _ = result

        assert frequency == 7

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_no_long_enough_history1(
        self,
        order_history,
        good_pixel_id,
        bad_predict_at,
        train_horizon,
    ):
        """If the `predict_at` day is too early in the `START`-`END` horizon ...

        ... the history of order totals is not long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_horizontal_ts(
                pixel_id=good_pixel_id,
                predict_at=bad_predict_at,
                train_horizon=train_horizon,
            )

    def test_no_long_enough_history2(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
    ):
        """If the `train_horizon` is longer than the `START`-`END` horizon ...

        ... the history of order totals can never be long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_horizontal_ts(
                pixel_id=good_pixel_id,
                predict_at=good_predict_at,
                train_horizon=999,
            )


class TestMakeVerticalTimeSeries:
    """Test the `OrderHistory.make_vertical_ts()` method."""

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_wrong_pixel(self, order_history, good_predict_at, train_horizon):
        """A `pixel_id` that is not in the `grid`."""
        with pytest.raises(LookupError):
            order_history.make_vertical_ts(
                pixel_id=999_999,
                predict_day=good_predict_at.date(),
                train_horizon=train_horizon,
            )

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_are_series(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The time series come as `pd.Series`."""
        result = order_history.make_vertical_ts(
            pixel_id=good_pixel_id,
            predict_day=good_predict_at.date(),
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        assert isinstance(training_ts, pd.Series)
        assert training_ts.name == "n_orders"
        assert isinstance(actuals_ts, pd.Series)
        assert actuals_ts.name == "n_orders"

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_have_correct_length(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The length of a training time series is the product of the ...

        ... weekly time steps (i.e., product of `7` and the number of daily time steps)
        and the `train_horizon` in weeks.

        The time series with the actual order counts always holds one observation
        per time step of a day.
        """
        result = order_history.make_vertical_ts(
            pixel_id=good_pixel_id,
            predict_day=good_predict_at.date(),
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        n_daily_time_steps = (
            60
            * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )

        assert len(training_ts) == 7 * n_daily_time_steps * train_horizon
        assert len(actuals_ts) == n_daily_time_steps

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_frequency_is_number_number_of_weekly_time_steps(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The `frequency` is the number of weekly time steps."""
        result = order_history.make_vertical_ts(
            pixel_id=good_pixel_id,
            predict_day=good_predict_at.date(),
            train_horizon=train_horizon,
        )

        _, frequency, _ = result

        n_daily_time_steps = (
            60
            * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )

        assert frequency == 7 * n_daily_time_steps

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_no_long_enough_history1(
        self,
        order_history,
        good_pixel_id,
        bad_predict_at,
        train_horizon,
    ):
        """If the `predict_at` day is too early in the `START`-`END` horizon ...

        ... the history of order totals is not long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_vertical_ts(
                pixel_id=good_pixel_id,
                predict_day=bad_predict_at.date(),
                train_horizon=train_horizon,
            )

    def test_no_long_enough_history2(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
    ):
        """If the `train_horizon` is longer than the `START`-`END` horizon ...

        ... the history of order totals can never be long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_vertical_ts(
                pixel_id=good_pixel_id,
                predict_day=good_predict_at.date(),
                train_horizon=999,
            )


class TestMakeRealTimeTimeSeries:
    """Test the `OrderHistory.make_realtime_ts()` method."""

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_wrong_pixel(self, order_history, good_predict_at, train_horizon):
        """A `pixel_id` that is not in the `grid`."""
        with pytest.raises(LookupError):
            order_history.make_realtime_ts(
                pixel_id=999_999,
                predict_at=good_predict_at,
                train_horizon=train_horizon,
            )

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_are_series(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The time series come as `pd.Series`."""
        result = order_history.make_realtime_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        assert isinstance(training_ts, pd.Series)
        assert training_ts.name == "n_orders"
        assert isinstance(actuals_ts, pd.Series)
        assert actuals_ts.name == "n_orders"

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_have_correct_length1(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The length of a training time series is the product of the ...

        ... weekly time steps (i.e., product of `7` and the number of daily time steps)
        and the `train_horizon` in weeks; however, this assertion only holds if
        we predict the first `time_step` of the day.

        The time series with the actual order counts always holds `1` value.
        """
        predict_at = dt.datetime(
            good_predict_at.year,
            good_predict_at.month,
            good_predict_at.day,
            pkg_config.SERVICE_START,
            0,
        )
        result = order_history.make_realtime_ts(
            pixel_id=good_pixel_id,
            predict_at=predict_at,
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        n_daily_time_steps = (
            60
            * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )

        assert len(training_ts) == 7 * n_daily_time_steps * train_horizon
        assert len(actuals_ts) == 1

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_time_series_have_correct_length2(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The length of a training time series is the product of the ...

        ... weekly time steps (i.e., product of `7` and the number of daily time steps)
        and the `train_horizon` in weeks; however, this assertion only holds if
        we predict the first `time_step` of the day. Predicting any other `time_step`
        means that the training time series becomes longer by the number of time steps
        before the one being predicted.

        The time series with the actual order counts always holds `1` value.
        """
        assert good_predict_at.hour == test_config.NOON

        result = order_history.make_realtime_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        training_ts, _, actuals_ts = result

        n_daily_time_steps = (
            60
            * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )
        n_time_steps_before = (
            60
            * (test_config.NOON - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )

        assert (
            len(training_ts)
            == 7 * n_daily_time_steps * train_horizon + n_time_steps_before
        )
        assert len(actuals_ts) == 1

    @pytest.mark.parametrize("n_time_steps_before", [0, 1, 2])
    def test_time_series_with_half_hour_time_steps(
        self,
        grid,
        good_pixel_id,
        good_predict_at,
        n_time_steps_before,
    ):
        """Only the time step starting at 11:00 is the first one of the day.

        The one starting at 11:30 is the second one.
        """
        start_ats = pd.date_range(
            test_config.START,
            test_config.END,
            freq=f"{test_config.SHORT_TIME_STEP}min",
        )
        start_ats = start_ats[
            (start_ats.hour >= pkg_config.SERVICE_START)
            & (start_ats.hour < pkg_config.SERVICE_END)
        ]
        index = pd.MultiIndex.from_product(
            [[good_pixel_id], start_ats],
            names=["pixel_id", "start_at"],
        )
        order_history = timify.OrderHistory(
            grid=grid,
            time_step=test_config.SHORT_TIME_STEP,
        )
        order_history._data = pd.DataFrame({"n_orders": 1}, index=index)

        time_step = dt.timedelta(minutes=test_config.SHORT_TIME_STEP)
        predict_at = (
            good_predict_at.replace(hour=pkg_config.SERVICE_START)
            + n_time_steps_before * time_step
        )

        training_ts, frequency, _ = order_history.make_realtime_ts(
            pixel_id=good_pixel_id,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        n_full_weeks = frequency * test_config.LONG_TRAIN_HORIZON
        assert len(training_ts) == n_full_weeks + n_time_steps_before

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_frequency_is_number_number_of_weekly_time_steps(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
        train_horizon,
    ):
        """The `frequency` is the number of weekly time steps."""
        result = order_history.make_realtime_ts(
            pixel_id=good_pixel_id,
            predict_at=good_predict_at,
            train_horizon=train_horizon,
        )

        _, frequency, _ = result

        n_daily_time_steps = (
            60
            * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
            // test_config.LONG_TIME_STEP
        )

        assert frequency == 7 * n_daily_time_steps

    @pytest.mark.parametrize("train_horizon", test_config.TRAIN_HORIZONS)
    def test_no_long_enough_history1(
        self,
        order_history,
        good_pixel_id,
        bad_predict_at,
        train_horizon,
    ):
        """If the `predict_at` day is too early in the `START`-`END` horizon ...

        ... the history of order totals is not long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_realtime_ts(
                pixel_id=good_pixel_id,
                predict_at=bad_predict_at,
                train_horizon=train_horizon,
            )

    def test_no_long_enough_history2(
        self,
        order_history,
        good_pixel_id,
        good_predict_at,
    ):
        """If the `train_horizon` is longer than the `START`-`END` horizon ...

        ... the history of order totals can never be long enough.
        """
        with pytest.raises(RuntimeError):
            order_history.make_realtime_ts(
                pixel_id=good_pixel_id,
                predict_at=good_predict_at,
                train_horizon=999,
            )


@pytest.mark.parametrize(["time_step", "offset"], [(60, 15), (60, 45), (30, 15)])
class TestMakeTimeSeriesWithAnOffset:
    """Test the `OrderHistory.make_*_ts()` methods with an `offset`."""

    @pytest.fixture
    def shifted_order_history(self, grid, good_pixel_id, time_step, offset):
        """An `OrderHistory` whose first time step of a day is at 11:`offset`."""
        start_ats = pd.date_range(
            test_config.START + dt.timedelta(minutes=offset),
            test_config.END,
            freq=f"{time_step}min",
        )
        start_ats = start_ats[
            (start_ats.hour >= pkg_config.SERVICE_START)
            & (start_ats.hour < pkg_config.SERVICE_END)
        ]
        index = pd.MultiIndex.from_product(
            [[good_pixel_id], start_ats],
            names=["pixel_id", "start_at"],
        )
        oh = timify.OrderHistory(grid=grid, time_step=time_step, offset=offset)
        oh._data = pd.DataFrame({"n_orders": range(len(index))}, index=index)

        return oh

    @pytest.fixture
    def intra_pixel(self, shifted_order_history, good_pixel_id):
        """All order counts in the pixel; the last day is the one to predict."""
        return shifted_order_history.totals.loc[good_pixel_id]["n_orders"]

    def test_horizontal(
        self,
        shifted_order_history,
        intra_pixel,
        good_pixel_id,
        time_step,
    ):
        """All observations are at the time of day of `predict_at`."""
        n_daily_time_steps = 60 * 12 // time_step

        for predict_at in intra_pixel.index[-n_daily_time_steps:]:
            training_ts, _, actuals_ts = shifted_order_history.make_horizontal_ts(
                pixel_id=good_pixel_id,
                predict_at=predict_at.to_pydatetime(),
                train_horizon=test_config.LONG_TRAIN_HORIZON,
            )

            assert len(training_ts) == 7 * test_config.LONG_TRAIN_HORIZON
            assert set(training_ts.index.time) == {predict_at.time()}
            assert list(actuals_ts.index) == [predict_at]

    def test_vertical(
        self,
        shifted_order_history,
        intra_pixel,
        good_pixel_id,
        time_step,
    ):
        """All time steps before and on the `predict_day` are included."""
        n_daily_time_steps = 60 * 12 // time_step

        training_ts, _, actuals_ts = shifted_order_history.make_vertical_ts(
            pixel_id=good_pixel_id,
            predict_day=test_config.END.date(),
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        pd.testing.assert_series_equal(training_ts, intra_pixel[:-n_daily_time_steps])
        pd.testing.assert_series_equal(actuals_ts, intra_pixel[-n_daily_time_steps:])

    def test_realtime(
        self,
        shifted_order_history,
        intra_pixel,
        good_pixel_id,
        time_step,
    ):
        """All time steps before `predict_at` are included."""
        n_daily_time_steps = 60 * 12 // time_step

        for predict_at in intra_pixel.index[-n_daily_time_steps:]:
            training_ts, _, actuals_ts = shifted_order_history.make_realtime_ts(
                pixel_id=good_pixel_id,
                predict_at=predict_at.to_pydatetime(),
                train_horizon=test_config.LONG_TRAIN_HORIZON,
            )

            pd.testing.assert_series_equal(
                training_ts,
                intra_pixel[intra_pixel.index < predict_at],
            )
            assert list(actuals_ts.index) == [predict_at]
