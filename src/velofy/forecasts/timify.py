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
    in memory and the slicing the data into various kinds of time series.
    """

    def __init__(self, grid: db.Grid, time_step: int) -> None:
        """Initialize a new `OrderHistory` object.

        Args:
            grid: pixel grid used to aggregate orders spatially
            time_step: interval length (in minutes) into which orders are aggregated

        Raises:
            RuntimeError: the configuration has invalid `TIME_STEPS`
        """
        self._grid = grid
        self._time_step = time_step

        # Number of daily time steps must be a whole multiple of `time_step` length.
        n_daily_time_steps = (
            60 * (pkg_config.SERVICE_END - pkg_config.SERVICE_START) / time_step
        )
        if n_daily_time_steps != int(n_daily_time_steps):  # pragma: no cover
            msg = "Internal error: configuration has invalid TIME_STEPS"
            raise RuntimeError(msg)
        self._n_daily_time_steps = int(n_daily_time_steps)

        # The `_data` are populated by `.aggregate_orders()`.
        self._data: pd.DataFrame | None = None

    @property
    def time_step(self) -> int:
        """The length of one time step."""
        return self._time_step

    @property
    def totals(self) -> pd.DataFrame:
        """The order totals by `Pixel` and `.time_step`.

        The returned object should not be mutated!

        Returns:
            order_totals: a one-column `DataFrame` with a `MultiIndex` of the
                "pixel_id"s and "start_at"s (i.e., beginnings of the intervals);
                the column with data is "n_orders"
        """
        if self._data is None:
            self._data = self.aggregate_orders()

        return self._data

    def aggregate_orders(self) -> pd.DataFrame:  # pragma: no cover
        """Generate and load all order totals from the database."""
        # `data` is probably missing "pixel_id"-"start_at" pairs.
        # This happens when there is no demand in the `Pixel` in the given `time_step`.
        data = pd.read_sql_query(
            sa.text(
                f"""
                SELECT
                    pixel_id,
                    start_at,
                    COUNT(*) AS n_orders
                FROM (
                    SELECT
                        pixel_id,
                        placed_at_without_seconds - minutes_to_be_cut AS start_at
                    FROM (
                        SELECT
                            pixels.pixel_id,
                            DATE_TRUNC('MINUTE', orders.placed_at)
                                AS placed_at_without_seconds,
                            (
                                (
                                    (
                                        EXTRACT(MINUTES FROM orders.placed_at)::INTEGER
                                            % {self._time_step}
                                    )::TEXT
                                    ||
                                    ' MINUTES'
                                )::INTERVAL
                            ) AS minutes_to_be_cut
                        FROM (
                            SELECT
                                {pkg_config.CLEAN_SCHEMA}.orders.id,
                                {pkg_config.CLEAN_SCHEMA}.orders.placed_at,
                                {pkg_config.CLEAN_SCHEMA}.orders.pickup_address_id
                            FROM
                                {pkg_config.CLEAN_SCHEMA}.orders
                            INNER JOIN (
                                SELECT
                                    {pkg_config.CLEAN_SCHEMA}.addresses.id AS address_id
                                FROM
                                    {pkg_config.CLEAN_SCHEMA}.addresses
                                WHERE
                                    {pkg_config.CLEAN_SCHEMA}.addresses.city_id
                                        = {self._grid.city.id}
                            ) AS in_city
                                ON {pkg_config.CLEAN_SCHEMA}.orders.pickup_address_id
                                    = in_city.address_id
                            WHERE
                                {pkg_config.CLEAN_SCHEMA}.orders.ad_hoc IS TRUE
                        ) AS
                            orders
                        INNER JOIN (
                            SELECT
                                {pkg_config.CLEAN_SCHEMA}.addresses_pixels.address_id,
                                {pkg_config.CLEAN_SCHEMA}.addresses_pixels.pixel_id
                            FROM
                                {pkg_config.CLEAN_SCHEMA}.addresses_pixels
                            WHERE
                                {pkg_config.CLEAN_SCHEMA}.addresses_pixels.grid_id
                                    = {self._grid.id}
                                AND
                                {pkg_config.CLEAN_SCHEMA}.addresses_pixels.city_id
                                    = {self._grid.city.id} -- -> sanity check
                        ) AS pixels
                            ON orders.pickup_address_id = pixels.address_id
                    ) AS placed_at_aggregated_into_start_at
                ) AS pixel_start_at_combinations
                GROUP BY
                    pixel_id,
                    start_at
                ORDER BY
                    pixel_id,
                    start_at;
                """,  # noqa:S608
            ),
            con=db.session.connection(),
            index_col=["pixel_id", "start_at"],
        )

        if data.empty:
            return data

        # The `index` holds the "pixel_id" and "start_at" levels
        index = t.cast(pd.MultiIndex, data.index)

        # Calculate the first and last "start_at" value ...
        start_day = index.levels[1].min().date()
        start = dt.datetime(
            start_day.year,
            start_day.month,
            start_day.day,
            pkg_config.SERVICE_START,
        )
        end_day = index.levels[1].max().date()
        end = dt.datetime(
            end_day.year,
            end_day.month,
            end_day.day,
            pkg_config.SERVICE_END,
        )
        # ... and all possible `tuple`s of "pixel_id"-"start_at" combinations.
        # The "start_at" values must lie within the operating hours.
        gen = (
            (pixel_id, start_at)
            for pixel_id in sorted(index.levels[0])
            for start_at in pd.date_range(start, end, freq=f"{self._time_step}min")
            if pkg_config.SERVICE_START <= start_at.hour < pkg_config.SERVICE_END
        )

        # Re-index `data` filling in `0`s where there is no demand.
        index = pd.MultiIndex.from_tuples(gen)
        index.names = ["pixel_id", "start_at"]

        return data.reindex(index, fill_value=0)

    def first_order_at(self, pixel_id: int) -> dt.datetime:
        """Get the time step with the first order in a pixel.

        Args:
            pixel_id: pixel for which to get the first order

        Returns:
            minimum "start_at" from when orders take place

        Raises:
            LookupError: `pixel_id` not in `grid`
            RuntimeError: no orders in the pixel
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "The `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        first_order = intra_pixel[intra_pixel["n_orders"] > 0].index.min()

        # Sanity check: without an `Order`, the `Pixel` should not exist.
        if first_order is pd.NaT:  # pragma: no cover
            msg = "no orders in the pixel"
            raise RuntimeError(msg)

        # Return a proper `datetime.datetime` object.
        return dt.datetime(
            first_order.year,
            first_order.month,
            first_order.day,
            first_order.hour,
            first_order.minute,
        )

    def last_order_at(self, pixel_id: int) -> dt.datetime:
        """Get the time step with the last order in a pixel.

        Args:
            pixel_id: pixel for which to get the last order

        Returns:
            maximum "start_at" from when orders take place

        Raises:
            LookupError: `pixel_id` not in `grid`
            RuntimeError: no orders in the pixel
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "The `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        last_order = intra_pixel[intra_pixel["n_orders"] > 0].index.max()

        # Sanity check: without an `Order`, the `Pixel` should not exist.
        if last_order is pd.NaT:  # pragma: no cover
            msg = "no orders in the pixel"
            raise RuntimeError(msg)

        # Return a proper `datetime.datetime` object.
        return dt.datetime(
            last_order.year,
            last_order.month,
            last_order.day,
            last_order.hour,
            last_order.minute,
        )

    def make_horizontal_ts(
        self,
        pixel_id: int,
        predict_at: dt.datetime,
        train_horizon: int,
    ) -> tuple["pd.Series[int]", int, "pd.Series[int]"]:
        """Slice a horizontal time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand at `predict_at`.

        For explanation of the terms "horizontal", "vertical", and "real-time"
        in the context of time series, see section 3.2 in the following paper:
        https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_at: time step (i.e., "start_at") for which a prediction is made
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            training time series, frequency, actual order count at `predict_at`

        Raises:
            LookupError: `pixel_id` not in `grid` or `predict_at` not in `.totals`
            RuntimeError: desired time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "The `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_at >= pkg_config.CUTOFF_DAY:  # pragma: no cover
            msg = "Internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The first and last training day are just before the `predict_at` day
        # and span exactly `train_horizon` weeks covering only the times of the
        # day equal to the hour/minute of `predict_at`.
        first_train_day = predict_at.date() - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime(
            first_train_day.year,
            first_train_day.month,
            first_train_day.day,
            predict_at.hour,
            predict_at.minute,
        )
        last_train_day = predict_at.date() - dt.timedelta(days=1)
        last_start_at = dt.datetime(
            last_train_day.year,
            last_train_day.month,
            last_train_day.day,
            predict_at.hour,
            predict_at.minute,
        )

        # The frequency is the number of weekdays.
        frequency = 7

        # Take only the counts at the `predict_at` time.
        training_ts = intra_pixel.loc[
            first_start_at : last_start_at : self._n_daily_time_steps,
            "n_orders",
        ]
        if len(training_ts) != frequency * train_horizon:
            msg = "Not enough historic data for `predict_at`"
            raise RuntimeError(msg)

        actuals_ts = intra_pixel.loc[intra_pixel.index == predict_at, "n_orders"]
        if not len(actuals_ts):  # pragma: no cover
            msg = "`predict_at` is not in the order history"
            raise LookupError(msg)

        return training_ts, frequency, actuals_ts

    def make_vertical_ts(
        self,
        pixel_id: int,
        predict_day: dt.date,
        train_horizon: int,
    ) -> tuple["pd.Series[int]", int, "pd.Series[int]"]:
        """Slice a vertical time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand on the `predict_day`.

        For explanation of the terms "horizontal", "vertical", and "real-time"
        in the context of time series, see section 3.2 in the following paper:
        https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_day: day for which predictions are made
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            training time series, frequency, actual order counts on `predict_day`

        Raises:
            LookupError: `pixel_id` not in `grid` or `predict_day` not in `.totals`
            RuntimeError: desired time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "The `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_day >= pkg_config.CUTOFF_DAY.date():  # pragma: no cover
            msg = "Internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The first and last training day are just before the `predict_day`
        # and span exactly `train_horizon` weeks covering all times of the day.
        first_train_day = predict_day - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime(
            first_train_day.year,
            first_train_day.month,
            first_train_day.day,
            pkg_config.SERVICE_START,
            0,
        )
        last_train_day = predict_day - dt.timedelta(days=1)
        last_start_at = dt.datetime(
            last_train_day.year,
            last_train_day.month,
            last_train_day.day,
            pkg_config.SERVICE_END,  # subtract one `time_step` below
            0,
        ) - dt.timedelta(minutes=self._time_step)

        # The frequency is the number of weekdays times the number of daily time steps.
        frequency = 7 * self._n_daily_time_steps

        # Take all the counts between `first_train_day` and `last_train_day`.
        training_ts = intra_pixel.loc[
            first_start_at:last_start_at,
            "n_orders",
        ]
        if len(training_ts) != frequency * train_horizon:
            msg = "Not enough historic data for `predict_day`"
            raise RuntimeError(msg)

        first_prediction_at = dt.datetime(
            predict_day.year,
            predict_day.month,
            predict_day.day,
            pkg_config.SERVICE_START,
            0,
        )
        last_prediction_at = dt.datetime(
            predict_day.year,
            predict_day.month,
            predict_day.day,
            pkg_config.SERVICE_END,  # subtract one `time_step` below
            0,
        ) - dt.timedelta(minutes=self._time_step)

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
        pixel_id: int,
        predict_at: dt.datetime,
        train_horizon: int,
    ) -> tuple["pd.Series[int]", int, "pd.Series[int]"]:
        """Slice a vertical real-time time series out of the `.totals`.

        Create a time series covering `train_horizon` weeks that can be used
        for training a forecasting model to predict the demand at `predict_at`.

        For explanation of the terms "horizontal", "vertical", and "real-time"
        in the context of time series, see section 3.2 in the following paper:
        https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf

        Args:
            pixel_id: pixel in which the time series is aggregated
            predict_at: time step (i.e., "start_at") for which a prediction is made
            train_horizon: weeks of historic data used to predict `predict_at`

        Returns:
            training time series, frequency, actual order count at `predict_at`

        Raises:
            LookupError: `pixel_id` not in `grid` or `predict_at` not in `.totals`
            RuntimeError: desired time series slice is not entirely in `.totals`
        """
        try:
            intra_pixel = self.totals.loc[pixel_id]
        except KeyError:
            msg = "The `pixel_id` is not in the `grid`"
            raise LookupError(msg) from None

        if predict_at >= pkg_config.CUTOFF_DAY:  # pragma: no cover
            msg = "Internal error: cannot predict beyond the given data"
            raise RuntimeError(msg)

        # The first and last training day are just before the `predict_at` day
        # and span exactly `train_horizon` weeks covering all times of the day,
        # including times on the `predict_at` day that are earlier than `predict_at`.
        first_train_day = predict_at.date() - dt.timedelta(weeks=train_horizon)
        first_start_at = dt.datetime(
            first_train_day.year,
            first_train_day.month,
            first_train_day.day,
            pkg_config.SERVICE_START,
            0,
        )
        # Predicting the first time step on the `predict_at` day is a corner case.
        # Then, the previous day is indeed the `last_train_day`. Predicting any
        # other time step implies that the `predict_at` day is the `last_train_day`.
        # `last_train_time` is the last "start_at" before the one being predicted.
        if predict_at.hour == pkg_config.SERVICE_START:
            last_train_day = predict_at.date() - dt.timedelta(days=1)
            last_train_time = dt.time(pkg_config.SERVICE_END, 0)
        else:
            last_train_day = predict_at.date()
            last_train_time = predict_at.time()
        last_start_at = dt.datetime(
            last_train_day.year,
            last_train_day.month,
            last_train_day.day,
            last_train_time.hour,
            last_train_time.minute,
        ) - dt.timedelta(minutes=self._time_step)

        # The frequency is the number of weekdays times the number of daily time steps.
        frequency = 7 * self._n_daily_time_steps

        # Take all the counts between `first_train_day` and `last_train_day`,
        # including the ones on the `predict_at` day prior to `predict_at`.
        training_ts = intra_pixel.loc[
            first_start_at:last_start_at,
            "n_orders",
        ]
        n_time_steps_on_predict_day = (
            (
                predict_at
                - dt.datetime(
                    predict_at.year,
                    predict_at.month,
                    predict_at.day,
                    pkg_config.SERVICE_START,
                    0,
                )
            ).seconds
            // 60  # -> minutes
            // self._time_step
        )
        if len(training_ts) != frequency * train_horizon + n_time_steps_on_predict_day:
            msg = "Not enough historic data for `predict_day`"
            raise RuntimeError(msg)

        actuals_ts = intra_pixel.loc[intra_pixel.index == predict_at, "n_orders"]
        if not len(actuals_ts):  # pragma: no cover
            msg = "`predict_at` is not in the order history"
            raise LookupError(msg)

        return training_ts, frequency, actuals_ts

    def avg_daily_demand(
        self,
        pixel_id: int,
        predict_day: dt.date,
        train_horizon: int,
    ) -> float:
        """Calculate the average daily demand (ADD) for a `Pixel`.

        The ADD is defined as the average number of daily `Order`s in a
        `Pixel` within the training horizon preceding the `predict_day`.

        The ADD is primarily used for the rule-based heuristic to determine
        the best forecasting model for a `Pixel` on the `predict_day`.

        Implementation note: To calculate the ADD, the order counts are
        generated as a vertical time series. That must be so as we need to
        include all time steps of the days before the `predict_day` and
        no time step of the latter.

        Args:
            pixel_id: pixel for which the ADD is calculated
            predict_day: following the `train_horizon` on which the ADD is calculated
            train_horizon: time horizon over which the ADD is calculated

        Returns:
            average number of orders per day
        """
        training_ts, _, _ = self.make_vertical_ts(
            pixel_id=pixel_id,
            predict_day=predict_day,
            train_horizon=train_horizon,
        )

        first_day = training_ts.index.min().date()
        last_day = training_ts.index.max().date()
        # `+1` as both `first_day` and `last_day` are included.
        n_days: int = (last_day - first_day).days + 1

        return round(training_ts.sum() / n_days, 1)

    def choose_tactical_model(
        self,
        pixel_id: int,
        predict_day: dt.date,
        train_horizon: int,
    ) -> "models.ForecastingModelABC":
        """Choose the most promising forecasting `*Model` for tactical purposes.

        The rules are deduced from "Table 1: Top-3 models by ..." in the article
        "Real-time demand forecasting for an urban delivery platform", the first
        research paper published for this `velofy` project.

        According to the research findings in the article "Real-time demand
        forecasting for an urban delivery platform", the best model is a function
        of the average daily demand (ADD) and the length of the training horizon.

        For the paper check:
            https://code.webartifex.de/alexander/velofy-forecasting/src/branch/main/paper.pdf
            https://www.sciencedirect.com/science/article/pii/S1366554520307936

        Args:
            pixel_id: pixel for which a forecasting `*Model` is chosen
            predict_day: day for which demand is to be predicted with the `*Model`
            train_horizon: time horizon available for training the `*Model`

        Returns:
            most promising forecasting `*Model`

        Raises:
            RuntimeError: no rule for the average daily demand and training horizon
        """
        add = self.avg_daily_demand(
            pixel_id=pixel_id,
            predict_day=predict_day,
            train_horizon=train_horizon,
        )

        # For now, we only make forecasts with 7 and 8 weeks
        # as the training horizon (note:4f79e8fa).
        if train_horizon in {7, 8}:
            if add >= 10:  # = "high" or "medium demand"
                return models.HorizontalETSModel(order_history=self)
            elif add >= 2.5:  # = "low demand"
                return models.HorizontalSMAModel(order_history=self)

            # = "no demand"
            return models.TrivialModel(order_history=self)

        msg = "no rule for the given average daily demand and training horizon"
        raise RuntimeError(msg)
