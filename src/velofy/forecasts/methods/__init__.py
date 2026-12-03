"""Various forecasting methods implemented as functions."""

from velofy.forecasts.methods import arima
from velofy.forecasts.methods import decomposition
from velofy.forecasts.methods import ets
from velofy.forecasts.methods import extrapolate_season


__all__ = [
    "arima",
    "decomposition",
    "ets",
    "extrapolate_season",
]
