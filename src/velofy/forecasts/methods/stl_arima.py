"""ARIMA applied on a seasonally decomposed time series."""

import pandas as pd

from velofy.forecasts.methods import arima
from velofy.forecasts.methods import decomposition
from velofy.forecasts.methods import extrapolate_season


def predict(
    training_ts: pd.Series,
    forecast_interval: pd.DatetimeIndex,
    *,
    frequency: int,
) -> pd.DataFrame:
    """Predict with ARIMA on the seasonally adjusted `training_ts`.

    The `training_ts` is decomposed with STL first.
    The seasonal component is extrapolated linearly,
    and an ARIMA model predicts the seasonally adjusted observations.
    The predictions are the sum of both.

    Args:
        training_ts: past observations to be fitted
        forecast_interval: interval into which the `training_ts` is forecast
        frequency: frequency of the observations in the `training_ts`

    Returns:
        predictions: point forecasts (i.e., the "prediction" column) and
            confidence intervals (i.e., "low80", "high80", "low95", and "high95")
    """
    # Decompose the `training_ts` to make predictions for the seasonal
    # component and the seasonally adjusted observations separately
    decomposed_training_ts = decomposition.stl(
        time_series=training_ts,
        frequency=frequency,
        # "Periodic" `ns` parameter => Same seasonal component value
        # for observations of the same lag
        ns=999,
    )

    # Make predictions for the seasonal component by linear extrapolation
    seasonal_predictions = extrapolate_season.predict(
        training_ts=decomposed_training_ts["seasonal"],
        forecast_interval=forecast_interval,
        frequency=frequency,
    )

    # Make predictions with the ARIMA model on the seasonally adjusted time series
    seasonally_adjusted_predictions = arima.predict(
        training_ts=(
            decomposed_training_ts["trend"] + decomposed_training_ts["residual"]
        ),
        forecast_interval=forecast_interval,
        # Because the seasonality was taken out before,
        # the `training_ts` has, by definition, a `frequency` of `1`
        frequency=1,
        seasonal_fit=False,
    )

    # The seasonal extrapolation has no confidence interval
    # => The ARIMA model's interval is shifted by the seasonal predictions
    seasonal = seasonal_predictions["prediction"]
    return pd.DataFrame(
        data={
            column: seasonal + seasonally_adjusted_predictions[column]
            for column in ("prediction", "low80", "high80", "low95", "high95")
        },
        index=forecast_interval,
    )
