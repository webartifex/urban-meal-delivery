"""Various forecasting methods implemented as functions.

Some methods wrap functions from R's `forecast` package with `rpy2` on purpose.
The academic papers behind `velofy` cite these R functions, and Python ports
(e.g., `statsforecast`) would produce slightly different results.
"""

from velofy.forecasts.methods import arima
from velofy.forecasts.methods import decomposition
from velofy.forecasts.methods import ets
from velofy.forecasts.methods import extrapolate_season
from velofy.forecasts.methods import stl_arima


__all__ = [
    "arima",
    "decomposition",
    "ets",
    "extrapolate_season",
    "stl_arima",
]
