"""Globals used when testing."""

import datetime as dt

from velofy import config as pkg_config


# The day on which most test cases take place
YEAR, MONTH, DAY = 2016, 7, 1
# Same day as a `tuple`
DATE = (YEAR, MONTH, DAY)

# The hour when most test cases take place
NOON = 12

# `START` and `END` span 57 days, i.e., 8 full weeks plus 1 day
# => The maximum `train_horizon` is `8` as it needs full 7-day weeks
START = dt.datetime(YEAR, MONTH, DAY, pkg_config.SERVICE_START, 0)
_end = START + dt.timedelta(days=56)  # `56` as `START` is not included
END = dt.datetime(_end.year, _end.month, _end.day, pkg_config.SERVICE_END, 0)

# Default time steps (in minutes), for example, for `OrderHistory` objects
LONG_TIME_STEP = 60
SHORT_TIME_STEP = 30
TIME_STEPS = (SHORT_TIME_STEP, LONG_TIME_STEP)
# Vertical `frequency`s are 7 days times the time steps per day (12 operating hours)
# => 84 and 168 for the `LONG_TIME_STEP` and `SHORT_TIME_STEP`
VERTICAL_FREQUENCY_LONG = 7 * 12
VERTICAL_FREQUENCY_SHORT = 7 * 24

# Default training horizons, for example, for
# `OrderHistory.make_horizontal_time_series()`
LONG_TRAIN_HORIZON = 8
SHORT_TRAIN_HORIZON = 2
TRAIN_HORIZONS = (SHORT_TRAIN_HORIZON, LONG_TRAIN_HORIZON)
