"""Vertical forecasting `*Model`s to predict demand for tactical purposes.

Vertical `*Model`s take order counts of all time steps in the training data
and make a prediction for all time steps on the day to be predicted at once.
Thus, the training time series have a `frequency` of the number of days in a week,
`7`, times the number of time steps on a day. For example, with 60-minute time
steps, the `frequency` becomes `7 * 12` (= operating hours from 11 am to 11 pm),
which is `84`. Vertical `*Model`s train the forecasting `methods` on a seasonally
decomposed time series internally.
"""

import datetime as dt

import pandas as pd

from velofy import db
from velofy.forecasts import methods
from velofy.forecasts.models import base


class VerticalARIMAModel(base.ForecastingModelABC):
    """The ARIMA model applied on a vertical time series."""

    name = "varima"

    def predict(
        self,
        pixel: db.Pixel,
        *,
        predict_at: dt.datetime,
        train_horizon: int,
    ) -> pd.DataFrame:
        """Predict demand for a time step.

        Args:
            pixel: pixel in which the prediction is made
            predict_at: time step (i.e., "start_at") to make the prediction for
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            actual order counts (i.e., the "actual" column),
                point forecasts (i.e., the "prediction" column), and
                confidence intervals (i.e., "low80", "high80", "low95", and "high95");
                contains several rows, including one for the `predict_at` time step

        Raises:
            RuntimeError: if an internal consistency check fails
        """
        # Generate the historic (and vertical) order time series
        training_ts, frequency, actuals_ts = self._order_history.make_vertical_ts(
            pixel_id=pixel.id,
            predict_day=predict_at.date(),
            train_horizon=train_horizon,
        )

        # Make predictions with ARIMA on the seasonally decomposed `training_ts`
        predictions = methods.stl_arima.predict(
            training_ts=training_ts,
            forecast_interval=pd.DatetimeIndex(actuals_ts.index),
            frequency=frequency,
        )

        predictions.insert(loc=0, column="actual", value=actuals_ts)

        # Sanity checks
        if len(predictions) <= 1:  # pragma: no cover
            msg = "vertical models should predict several time steps"
            raise RuntimeError(msg)
        if predictions.isna().any().any():  # pragma: no cover
            msg = 'missing predictions in "varima" model'
            raise RuntimeError(msg)
        if predict_at not in predictions.index:  # pragma: no cover
            msg = "missing prediction for `predict_at`"
            raise RuntimeError(msg)

        return predictions
