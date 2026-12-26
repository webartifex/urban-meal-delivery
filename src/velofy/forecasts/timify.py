"""Obtain and work with time series data."""

import datetime as dt
import typing as t

import pandas as pd
import sqlalchemy as sa

from velofy import config as pkg_config
from velofy import db
from velofy.forecasts import models


class OrderHistory:
    """Generate time series from the `Order` model in the database.

    The purpose of this class is to abstract away the managing of the order data
    in memory and the slicing of the data into various kinds of time series.
    """

    def __init__(self, grid: db.Grid, time_step: int, offset: int = 0) -> None:
        """Initialize a new `OrderHistory`.

        Args:
            grid: pixel grid used to aggregate orders spatially
            time_step: length of one time step in minutes
            offset: minutes by which the first time step of a day starts
                after `SERVICE_START`; all other time steps shift accordingly

        Raises:
            ValueError: if the `time_step` or the `offset` is invalid
        """
        if time_step not in pkg_config.TIME_STEPS:
            msg = f"`time_step` must be one of {pkg_config.TIME_STEPS}"
            raise ValueError(msg)
        if offset not in pkg_config.OFFSETS or offset >= time_step:
            msg = (
                f"`offset` must be one of {pkg_config.OFFSETS} "
                "and shorter than `time_step`"
            )
            raise ValueError(msg)

        self._grid = grid
        self._time_step = time_step

        service_minutes = 60 * (pkg_config.SERVICE_END - pkg_config.SERVICE_START)
        self._n_daily_time_steps = service_minutes // time_step

        # The first and last "start_at" times of a day
        # => With an `offset`, the last time step ends after `SERVICE_END`
        #    and only counts the orders until then as there are none later
        self._first_time = dt.time(pkg_config.SERVICE_START, offset)
        last_minute = 60 * pkg_config.SERVICE_END - time_step + offset
        self._last_time = dt.time(*divmod(last_minute, 60))

        # `.aggregate_orders()` needs the `offset` to floor the times
        self._offset = offset

        # `.totals` loads the `_data` on first use
        self._data: pd.DataFrame | None = None

    @property
    def time_step(self) -> int:
        """The length of one time step in minutes."""
        return self._time_step

    @property
    def totals(self) -> pd.DataFrame:
        """The order totals by `Pixel` and `.time_step`.

        The returned `pd.DataFrame` is the cached data itself.
        So, it must not be mutated.

        Returns:
            order_totals: a one-column `pd.DataFrame` with a `MultiIndex` of the
                "pixel_id"s and "start_at"s (i.e., beginnings of the intervals);
                the column with data is "n_orders"
        """
        if self._data is None:
            self._data = self.aggregate_orders()

        return self._data

    def aggregate_orders(self) -> pd.DataFrame:  # pragma: no cover
        """Generate and load all order totals from the database."""
        placed_at = db.Order.placed_at

        # Floor `placed_at` to the start of its `time_step`
        _a_minute = sa.literal(dt.timedelta(minutes=1))
        _minute_part = sa.cast(sa.extract("minute", placed_at), sa.Integer)
        # Adding the `_time_step` keeps the dividend from becoming negative
        _shifted_minute = _minute_part + self._time_step - self._offset
        _minutes_into_step = (_shifted_minute % self._time_step) * _a_minute
        _placed_at_without_seconds = sa.func.date_trunc("minute", placed_at)
        start_at = _placed_at_without_seconds - _minutes_into_step

        orders = (
            sa.select(
                db.AddressPixelAssociation.pixel_id,
                start_at.label("start_at"),
            )
            .select_from(db.Order)
            .join(
                db.AddressPixelAssociation,
                db.AddressPixelAssociation.address_id == db.Order.pickup_address_id,
            )
            # The composite foreign keys of the `AddressPixelAssociation`
            # => Its `.grid_id` implies the `.city_id`
            .where(
                db.Order.ad_hoc.is_(True),
                db.AddressPixelAssociation.grid_id == self._grid.id,
            )
            # Grouping in this query would repeat the `start_at` formula
            # => PostgreSQL cannot tell the two copies are equal
            .subquery()
        )

        # Without any demand in a `time_step`,
        # the `data` lack the corresponding "pixel_id"-"start_at" pair
        data = pd.read_sql_query(
            sa.select(
                orders.c.pixel_id,
                orders.c.start_at,
                sa.func.count().label("n_orders"),
            )
            .group_by(orders.c.pixel_id, orders.c.start_at)
            .order_by(orders.c.pixel_id, orders.c.start_at),
            con=db.session.connection(),
            index_col=["pixel_id", "start_at"],
        )

        if data.empty:
            return data

        # Tell the type checker
        # that the `index` holds the "pixel_id" and "start_at" levels
        index = t.cast(pd.MultiIndex, data.index)

        # Calculate the first and last "start_at" value ...
        start_day = index.levels[1].min().date()
        start = dt.datetime.combine(start_day, self._first_time)
        end_day = index.levels[1].max().date()
        end = dt.datetime.combine(end_day, self._last_time)

        # ... and all "pixel_id"-"start_at" pairs within the operating hours
        gen = (
            (pixel_id, start_at)
            for pixel_id in sorted(index.levels[0])
            for start_at in pd.date_range(start, end, freq=f"{self._time_step}min")
            if self._first_time <= start_at.time() <= self._last_time
        )

        # Re-index the `data` filling in `0`s where there is no demand
        index = pd.MultiIndex.from_tuples(gen)
        index.names = ["pixel_id", "start_at"]

        return data.reindex(index, fill_value=0)

    def _start_ats_with_orders(self, pixel_id: int) -> pd.DatetimeIndex:
        """Get the time steps with orders in a pixel.

        The public methods using it document its exceptions
        => They need a "noqa: DOC502" as `pydoclint` does not follow calls.

        Args:
            pixel_id: pixel for which to get the time steps

        Returns:
            "start_at"s with at least one order

        Raises:
            LookupError: if `pixel_id` is not in the grid
            RuntimeError: if the pixel has no orders
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "the `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        start_ats = pd.DatetimeIndex(intra_pixel[intra_pixel["n_orders"] > 0].index)

        # Sanity check: Without an `Order`, the `Pixel` should not exist
        if start_ats.empty:  # pragma: no cover
            msg = "no orders in the pixel"
            raise RuntimeError(msg)

        return start_ats

    def first_order_at(self, pixel_id: int) -> dt.datetime:  # noqa: DOC502
        """Get the time step with the first order in a pixel.

        Args:
            pixel_id: pixel for which to get the first order

        Returns:
            minimum "start_at" from when orders take place

        Raises:
            LookupError: if `pixel_id` is not in the grid
            RuntimeError: if the pixel has no orders
        """
        return self._start_ats_with_orders(pixel_id).min().to_pydatetime()

    def last_order_at(self, pixel_id: int) -> dt.datetime:  # noqa: DOC502
        """Get the time step with the last order in a pixel.

        Args:
            pixel_id: pixel for which to get the last order

        Returns:
            maximum "start_at" from when orders take place

        Raises:
            LookupError: if `pixel_id` is not in the grid
            RuntimeError: if the pixel has no orders
        """
        return self._start_ats_with_orders(pixel_id).max().to_pydatetime()

    def make_horizontal_ts(
        self,
        *,
        pixel_id: int,
        predict_at: dt.datetime,
        train_horizon: int,
    ) -> tuple[pd.Series, int, pd.Series]:
        """Slice a horizontal time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand at `predict_at`.

        Section 3.2 of the paper explains the terms "horizontal", "vertical",
        and "real-time" in the context of time series.

        See:
            https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_at: time step (i.e., "start_at") for which a prediction is made
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            training time series, frequency, actual order count at `predict_at`
                (the latter as a one-element `pd.Series`)

        Raises:
            LookupError: if `pixel_id` is not in the grid,
                or `predict_at` is not in `.totals`
            RuntimeError: if the time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "the `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_at >= pkg_config.CUTOFF_DAY:  # pragma: no cover
            msg = "internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The training days end just before the `predict_at` day and span
        # `train_horizon` weeks, but only at the time of day of `predict_at`
        first_train_day = predict_at.date() - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime.combine(first_train_day, predict_at.time())
        last_train_day = predict_at.date() - dt.timedelta(days=1)
        last_start_at = dt.datetime.combine(last_train_day, predict_at.time())

        # The frequency is the number of days in a week
        frequency = 7

        # Take only the counts at the `predict_at` time
        training_ts = intra_pixel.loc[
            first_start_at : last_start_at : self._n_daily_time_steps,
            "n_orders",
        ]
        if len(training_ts) != frequency * train_horizon:
            msg = "not enough historic data for `predict_at`"
            raise RuntimeError(msg)

        actuals_ts = intra_pixel.loc[intra_pixel.index == predict_at, "n_orders"]
        if not len(actuals_ts):  # pragma: no cover
            msg = "`predict_at` is not in the order history"
            raise LookupError(msg)

        return training_ts, frequency, actuals_ts

    def make_vertical_ts(
        self,
        *,
        pixel_id: int,
        predict_day: dt.date,
        train_horizon: int,
    ) -> tuple[pd.Series, int, pd.Series]:
        """Slice a vertical time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand on the `predict_day`.

        Section 3.2 of the paper explains the terms "horizontal", "vertical",
        and "real-time" in the context of time series.

        See:
            https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_day: day for which predictions are made
            train_horizon: weeks of historic data used to predict `predict_day`

        Returns:
            training time series, frequency, actual order counts on `predict_day`

        Raises:
            LookupError: if `pixel_id` is not in the grid,
                or `predict_day` is not in `.totals`
            RuntimeError: if the time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "the `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_day >= pkg_config.CUTOFF_DAY.date():  # pragma: no cover
            msg = "internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The first and last training day are just before the `predict_day`
        # and span exactly `train_horizon` weeks covering all times of the day
        first_train_day = predict_day - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime.combine(first_train_day, self._first_time)
        last_train_day = predict_day - dt.timedelta(days=1)
        last_start_at = dt.datetime.combine(last_train_day, self._last_time)

        # The frequency is 7 days times the number of daily time steps
        frequency = 7 * self._n_daily_time_steps

        # Take all the counts between `first_train_day` and `last_train_day`
        training_ts = intra_pixel.loc[
            first_start_at:last_start_at,
            "n_orders",
        ]
        if len(training_ts) != frequency * train_horizon:
            msg = "not enough historic data for `predict_day`"
            raise RuntimeError(msg)

        first_prediction_at = dt.datetime.combine(predict_day, self._first_time)
        last_prediction_at = dt.datetime.combine(predict_day, self._last_time)

        actuals_ts = intra_pixel.loc[
            first_prediction_at:last_prediction_at,
            "n_orders",
        ]
        if not len(actuals_ts):  # pragma: no cover
            msg = "`predict_day` is not in the order history"
            raise LookupError(msg)

        return training_ts, frequency, actuals_ts

    def make_realtime_ts(
        self,
        *,
        pixel_id: int,
        predict_at: dt.datetime,
        train_horizon: int,
    ) -> tuple[pd.Series, int, pd.Series]:
        """Slice a vertical real-time time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand at `predict_at`.

        Section 3.2 of the paper explains the terms "horizontal", "vertical",
        and "real-time" in the context of time series.

        See:
            https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_at: time step (i.e., "start_at") for which a prediction is made
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            training time series, frequency, actual order count at `predict_at`
                (the latter as a one-element `pd.Series`)

        Raises:
            LookupError: if `pixel_id` is not in the grid,
                or `predict_at` is not in `.totals`
            RuntimeError: if the time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "the `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_at >= pkg_config.CUTOFF_DAY:  # pragma: no cover
            msg = "internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The training days span `train_horizon` weeks before the `predict_at` day
        # plus the times on the `predict_at` day before `predict_at`
        first_train_day = predict_at.date() - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime.combine(first_train_day, self._first_time)
        time_step = dt.timedelta(minutes=self._time_step)
        # Predicting the day's first time step is a corner case
        # => Only then is the previous day the `last_train_day`
        if predict_at.time() == self._first_time:
            last_train_day = predict_at.date() - dt.timedelta(days=1)
            last_start_at = dt.datetime.combine(last_train_day, self._last_time)
        else:
            last_start_at = predict_at - time_step

        # The frequency is 7 days times the number of daily time steps
        frequency = 7 * self._n_daily_time_steps

        # Take all the counts between `first_train_day` and `last_train_day`,
        # including the ones on the `predict_at` day prior to `predict_at`
        training_ts = intra_pixel.loc[
            first_start_at:last_start_at,
            "n_orders",
        ]
        start_of_predict_day = dt.datetime.combine(
            predict_at.date(),
            self._first_time,
        )
        n_time_steps_on_predict_day = (predict_at - start_of_predict_day) // time_step

        if len(training_ts) != frequency * train_horizon + n_time_steps_on_predict_day:
            msg = "not enough historic data for `predict_at`"
            raise RuntimeError(msg)

        actuals_ts = intra_pixel.loc[intra_pixel.index == predict_at, "n_orders"]
        if not len(actuals_ts):  # pragma: no cover
            msg = "`predict_at` is not in the order history"
            raise LookupError(msg)

        return training_ts, frequency, actuals_ts

    def avg_daily_demand(
        self,
        pixel_id: int,
        *,
        predict_day: dt.date,
        train_horizon: int,
    ) -> float:
        """Calculate the average daily demand (ADD) for a `Pixel`.

        The ADD is defined as the average number of daily `Order`s in a
        `Pixel` within the training horizon preceding the `predict_day`.

        The ADD is primarily used for the rule-based heuristic to determine
        the best forecasting model for a `Pixel` on the `predict_day`.

        Implementation note: The ADD needs all time steps of the days
        before the `predict_day` and none of the `predict_day` itself.
        => The order counts are generated as a vertical time series.

        Args:
            pixel_id: pixel for which the ADD is calculated
            predict_day: day right after the `train_horizon`
            train_horizon: weeks over which the ADD is calculated

        Returns:
            average number of orders per day
        """
        training_ts, _, _ = self.make_vertical_ts(
            pixel_id=pixel_id,
            predict_day=predict_day,
            train_horizon=train_horizon,
        )

        # `.make_vertical_ts()` guarantees exactly `train_horizon` weeks of data
        n_days = 7 * train_horizon

        return round(float(training_ts.sum()) / n_days, 1)

    def choose_tactical_model(
        self,
        pixel_id: int,
        *,
        predict_day: dt.date,
        train_horizon: int,
    ) -> models.ForecastingModelABC:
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
            pixel_id: pixel for which a forecasting `*Model` is chosen
            predict_day: day for which demand is to be predicted with the `*Model`
            train_horizon: weeks available for training the `*Model`

        Returns:
            most promising forecasting `*Model`

        Raises:
            RuntimeError: if no rule matches the ADD and the `train_horizon`
        """
        add = self.avg_daily_demand(
            pixel_id=pixel_id,
            predict_day=predict_day,
            train_horizon=train_horizon,
        )

        # The rules below hold for 7 and 8 weeks only
        if train_horizon in {7, 8}:
            if add >= 10:  # = "high" or "medium demand"
                return models.HorizontalETSModel(order_history=self)
            elif add >= pkg_config.NO_DEMAND_LIMIT:  # = "low demand"
                return models.HorizontalSMAModel(order_history=self)

            # = "no demand"
            return models.TrivialModel(order_history=self)

        msg = "no rule for the given average daily demand and training horizon"
        raise RuntimeError(msg)
