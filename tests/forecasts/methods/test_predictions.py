"""Test all the `*.predict()` functions in the `methods` sub-package."""

import datetime as dt

import pandas as pd
import pytest

from tests import config as test_config
from velofy import config as pkg_config
from velofy.forecasts.methods import arima
from velofy.forecasts.methods import ets
from velofy.forecasts.methods import extrapolate_season


@pytest.fixture
def forecast_interval():
    """A `pd.Index` with `DateTime` values ...

    ... that takes place one day after the `START`-`END` horizon and
    resembles an entire day (`12` "start_at" values as we use `LONG_TIME_STEP`).
    """
    future_day = test_config.END.date() + dt.timedelta(days=1)
    first_start_at = dt.datetime(
        future_day.year,
        future_day.month,
        future_day.day,
        pkg_config.SERVICE_START,
        0,
    )
    end_of_day = dt.datetime(
        future_day.year,
        future_day.month,
        future_day.day,
        pkg_config.SERVICE_END,
        0,
    )

    start_ats = pd.date_range(
        first_start_at,
        end_of_day,
        freq=f"{test_config.LONG_TIME_STEP}min",
    )
    gen = (
        start_at
        for start_at in start_ats
        if pkg_config.SERVICE_START <= start_at.hour < pkg_config.SERVICE_END
    )

    index = pd.Index(gen)
    index.name = "start_at"

    return index


@pytest.fixture
def forecast_time_step():
    """A `pd.Index` with one `DateTime` value, resembling `NOON`."""
    future_day = test_config.END.date() + dt.timedelta(days=1)

    start_at = dt.datetime(
        future_day.year,
        future_day.month,
        future_day.day,
        test_config.NOON,
        0,
    )

    index = pd.Index([start_at])
    index.name = "start_at"

    return index


@pytest.mark.parametrize(
    "func",
    [arima.predict, ets.predict, extrapolate_season.predict],
)
class TestInvalidArguments:
    """Validate the arguments before any R package is loaded."""

    def test_training_data_contains_nan_values(
        self,
        func,
        vertical_no_demand,
        forecast_interval,
    ):
        """`training_ts` must not contain `NaN` values."""
        vertical_no_demand.iloc[0] = pd.NA

        with pytest.raises(ValueError, match="must not contain `NaN`"):
            func(
                training_ts=vertical_no_demand,
                forecast_interval=forecast_interval,
                frequency=test_config.VERTICAL_FREQUENCY_LONG,
            )


@pytest.mark.parametrize(
    "func",
    [
        pytest.param(arima.predict, marks=pytest.mark.r),
        pytest.param(ets.predict, marks=pytest.mark.r),
        extrapolate_season.predict,
    ],
)
class TestMakePredictions:
    """Make predictions with all three `predict()` functions."""

    def test_structure_of_returned_dataframe(
        self,
        func,
        vertical_no_demand,
        forecast_interval,
    ):
        """All `predict()` functions return a `pd.DataFrame` with five columns."""
        result = func(
            training_ts=vertical_no_demand,
            forecast_interval=forecast_interval,
            frequency=test_config.VERTICAL_FREQUENCY_LONG,
        )

        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == [
            "prediction",
            "low80",
            "high80",
            "low95",
            "high95",
        ]

    def test_predict_vertical_time_series_with_demand(
        self,
        func,
        vertical_demand,
        forecast_interval,
    ):
        """Predict a vertical time series with demand.

        No prediction is missing.
        """
        predictions = func(
            training_ts=vertical_demand,
            forecast_interval=forecast_interval,
            frequency=test_config.VERTICAL_FREQUENCY_LONG,
        )

        assert predictions["prediction"].notna().all()

    def test_predict_horizontal_time_series_with_no_demand(
        self,
        func,
        horizontal_no_demand,
        forecast_time_step,
    ):
        """Predicting a horizontal time series with no demand ...

        ... returns `0.0` predictions and `0.0` or `NaN` confidence intervals.
        """
        predictions = func(
            training_ts=horizontal_no_demand,
            forecast_interval=forecast_time_step,
            frequency=7,
        )

        intervals = predictions[["low80", "high80", "low95", "high95"]]

        assert (predictions["prediction"] == 0).all()
        assert (intervals.isna() | (intervals == 0)).all().all()

    def test_predict_vertical_time_series_with_no_demand(
        self,
        func,
        vertical_no_demand,
        forecast_interval,
    ):
        """Predicting a vertical time series with no demand ...

        ... returns `0.0` predictions and `0.0` or `NaN` confidence intervals.
        """
        predictions = func(
            training_ts=vertical_no_demand,
            forecast_interval=forecast_interval,
            frequency=test_config.VERTICAL_FREQUENCY_LONG,
        )

        intervals = predictions[["low80", "high80", "low95", "high95"]]

        assert (predictions["prediction"] == 0).all()
        assert (intervals.isna() | (intervals == 0)).all().all()


@pytest.mark.r
@pytest.mark.parametrize("func", [arima.predict, ets.predict])
class TestConfidenceIntervals:
    """Test the confidence intervals of the `predict()` functions making them."""

    def test_intervals_are_complete_and_ordered(
        self,
        func,
        vertical_demand,
        forecast_interval,
    ):
        """Predict a vertical time series with demand.

        The intervals contain no `NaN`s and nest around the "prediction".
        """
        predictions = func(
            training_ts=vertical_demand,
            forecast_interval=forecast_interval,
            frequency=test_config.VERTICAL_FREQUENCY_LONG,
        )

        assert predictions.notna().all().all()
        assert (predictions["low95"] <= predictions["low80"]).all()
        assert (predictions["low80"] <= predictions["prediction"]).all()
        assert (predictions["prediction"] <= predictions["high80"]).all()
        assert (predictions["high80"] <= predictions["high95"]).all()


class TestExtrapolateSeason:
    """Test the computation in `extrapolate_season.predict()`."""

    def test_linear_trend_per_seasonal_lag(self):
        """Extrapolate each seasonal lag along its own straight line.

        Lag `lag` has the value `(lag + 1) * season` in each `season`
        => The forecast for the next season is exactly `(lag + 1) * n_seasons`.
        """
        frequency, n_seasons = 3, 4

        index = pd.date_range(
            "2026-01-05 12:00",
            periods=frequency * n_seasons,
            freq="h",
        )

        values = [
            (lag + 1) * season
            for season in range(n_seasons)
            for lag in range(frequency)
        ]

        training_ts = pd.Series(values, index=index, dtype=float)

        forecast_interval = pd.date_range(
            index[-1] + pd.Timedelta(hours=1),
            periods=frequency,
            freq="h",
        )

        result = extrapolate_season.predict(
            training_ts=training_ts,
            forecast_interval=forecast_interval,
            frequency=frequency,
        )

        expected = [(lag + 1) * n_seasons for lag in range(frequency)]

        assert list(result["prediction"]) == pytest.approx(expected)

    @pytest.mark.parametrize("n_weeks_ahead", [1, 2])
    def test_linear_trend_with_closed_hours(
        self,
        vertical_datetime_index,
        forecast_interval,
        n_weeks_ahead,
    ):
        """Extrapolate over the hours in which the platform is closed.

        All observations in week `n` have the value `n`
        => The forecast for the week after weeks `0` to `7` is exactly `8`,
           and the one for the week after that is exactly `9`.
        """
        frequency = test_config.VERTICAL_FREQUENCY_LONG

        training_ts = pd.Series(
            [step // frequency for step in range(len(vertical_datetime_index))],
            index=vertical_datetime_index,
            dtype=float,
        )

        result = extrapolate_season.predict(
            training_ts=training_ts,
            forecast_interval=forecast_interval + dt.timedelta(weeks=n_weeks_ahead - 1),
            frequency=frequency,
        )

        assert list(result["prediction"]) == pytest.approx([7 + n_weeks_ahead] * 12)
