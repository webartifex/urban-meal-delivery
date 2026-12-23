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

import types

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


__all__ = [
    "TACTICAL_MODELS",
    "ForecastingModelABC",
    "HorizontalETSModel",
    "HorizontalSMAModel",
    "RealtimeARIMAModel",
    "TrivialModel",
    "VerticalARIMAModel",
]
