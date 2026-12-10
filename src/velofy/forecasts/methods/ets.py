"""A wrapper around R's "ets" function."""

import typing as t

import pandas as pd

from velofy import init_r


def predict(
    training_ts: pd.Series,
    forecast_interval: pd.DatetimeIndex,
    *,
    frequency: int,
    seasonal_fit: bool = False,
) -> pd.DataFrame:
    """Predict with an automatically calibrated ETS model.

    Note: The function does not check if the `forecast_interval`
    extends the `training_ts`'s interval without a gap.

    Args:
        training_ts: past observations to be fitted
        forecast_interval: interval into which the `training_ts` is forecast;
            its length becomes the forecast horizon `h` in R
        frequency: frequency of the observations in the `training_ts`
        seasonal_fit: whether to fit a "ZZZ" (seasonal) ETS model
            instead of a "ZZN" (non-seasonal) one

    Returns:
        predictions: point forecasts (i.e., the "prediction" column) and
            confidence intervals (i.e., "low80", "high80", "low95", and "high95")

    Raises:
        ValueError: if `training_ts` contains `NaN` values
    """
    if training_ts.isna().any():
        msg = "`training_ts` must not contain `NaN` values"
        raise ValueError(msg)

    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects
    from rpy2.robjects import pandas2ri

    # Load the R packages on first use
    # => Code and tests not using them do not need them
    init_r.load_r_packages()

    # Re-seed R every time it is used to ensure reproducibility
    robjects.r("set.seed(42)")

    # Copy the data from Python to R
    robjects.globalenv["data"] = robjects.r["ts"](
        pandas2ri.py2rpy(training_ts),
        frequency=frequency,
    )

    model = "ZZZ" if seasonal_fit else "ZZN"
    n_steps_ahead = len(forecast_interval)

    # Make the predictions in R
    result = robjects.r(
        f"""
        as.data.frame(
            forecast(
                ets(data, model = {model!r}),
                h = {n_steps_ahead:d}
            )
        )
        """,
    )

    # Convert the results into a nice `pd.DataFrame` with the right `.index`
    forecasts = t.cast(pd.DataFrame, pandas2ri.rpy2py(result))
    forecasts.index = forecast_interval

    return forecasts.round(5).rename(
        columns={
            "Point Forecast": "prediction",
            "Lo 80": "low80",
            "Hi 80": "high80",
            "Lo 95": "low95",
            "Hi 95": "high95",
        },
    )
