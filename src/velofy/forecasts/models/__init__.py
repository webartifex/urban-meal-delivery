"""Define the forecasting `*Model`s used in this project.

`*Model`s are different from plain forecasting `methods` in that they are tied
to a given kind of historic order time series, as provided by the `OrderHistory`
class in the `timify` module. For example, the ARIMA model applied to a vertical
time series becomes the `VerticalARIMAModel`.

An overview of the `*Model`s used for tactical forecasting can be found in section
"3.6 Forecasting Models" in the paper "Real-time demand forecasting for an urban
delivery platform" that is part of the `velofy` research project.

See:
    https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf
    https://www.sciencedirect.com/science/article/pii/S1366554520307936

The `base` module defines the abstract `ForecastingModelABC` class.
It unifies how the concrete `*Model`s work.
The abstract `.predict()` method returns a `pd.DataFrame`,
which is basically the result of one of the forecasting `methods`.
The concrete `.make_forecast()` method converts it into `Forecast`s, the ORM model.
It also caches them: `Forecast`s already in the database are loaded
instead of being calculated again, which may take long.

The `tactical` sub-package contains all the `*Model`s used to implement the
predictive routing strategy employed by the platform.

A future `planning` sub-package will contain the `*Model`s used to plan the
`Courier`s' shifts a week ahead.
"""

import datetime as dt
import types

from velofy import config as pkg_config
from velofy.forecasts import timify
from velofy.forecasts.models.base import ForecastingModelABC
from velofy.forecasts.models.tactical.horizontal import HorizontalETSModel
from velofy.forecasts.models.tactical.horizontal import HorizontalSMAModel
from velofy.forecasts.models.tactical.other import TrivialModel
from velofy.forecasts.models.tactical.realtime import RealtimeARIMAModel
from velofy.forecasts.models.tactical.vertical import VerticalARIMAModel


# All `*Model`s for tactical purposes by their `.name`
TACTICAL_MODELS = types.MappingProxyType(
    {
        model.name: model
        for model in (
            HorizontalETSModel,
            HorizontalSMAModel,
            RealtimeARIMAModel,
            TrivialModel,
            VerticalARIMAModel,
        )
    }
)


def choose_tactical_model(
    order_history: timify.OrderHistory,
    pixel_id: int,
    *,
    predict_day: dt.date,
    train_horizon: int,
) -> ForecastingModelABC:
    """Choose the most promising forecasting `*Model` for tactical purposes.

    The best model depends on the average daily demand (ADD)
    and the length of the training horizon.
    The rules are deduced from "Table 1: Top-3 models by ..." in the article
    "Real-time demand forecasting for an urban delivery platform".
    It is the first research paper published for this `velofy` project.

    See:
        https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf
        https://www.sciencedirect.com/science/article/pii/S1366554520307936

    Args:
        order_history: provides the ADD and the data for the chosen `*Model`
        pixel_id: pixel for which a forecasting `*Model` is chosen
        predict_day: day for which demand is to be predicted with the `*Model`
        train_horizon: weeks available for training the `*Model`

    Returns:
        most promising forecasting `*Model`

    Raises:
        RuntimeError: if no rule matches the ADD and the `train_horizon`
    """
    add = order_history.avg_daily_demand(
        pixel_id=pixel_id,
        predict_day=predict_day,
        train_horizon=train_horizon,
    )

    # The rules below hold for 7 and 8 weeks only
    if train_horizon in {7, 8}:
        if add >= 10:  # = "high" or "medium demand"
            return HorizontalETSModel(order_history=order_history)
        elif add >= pkg_config.NO_DEMAND_LIMIT:  # = "low demand"
            return HorizontalSMAModel(order_history=order_history)

        # = "no demand"
        return TrivialModel(order_history=order_history)

    msg = "no rule for the given average daily demand and training horizon"
    raise RuntimeError(msg)


__all__ = [
    "TACTICAL_MODELS",
    "ForecastingModelABC",
    "HorizontalETSModel",
    "HorizontalSMAModel",
    "RealtimeARIMAModel",
    "TrivialModel",
    "VerticalARIMAModel",
    "choose_tactical_model",
]
