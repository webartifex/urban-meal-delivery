"""Provide the ORM's `Forecast` model."""

import datetime as dt
import math
import typing as t

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import db
from velofy.db import meta


class Forecast(meta.Base):
    """A demand forecast for a `.pixel` at a `.start_at`.

    The `.time_step`, `.train_horizon`, and `.model`
    complete the forecasting setting.

    This table is denormalized on purpose to keep things simple. In particular,
    the `.model` and `.actual` hold redundant values.
    """

    __tablename__ = "forecasts"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=True,  # because `velofy` creates the rows
    )

    pixel_id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
    )

    start_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    # The length of a time step is measured in minutes
    time_step: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # The length of the training horizon is measured in weeks
    train_horizon: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    model: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=20),
    )

    # The actual order counts are stored redundantly for convenient retrieval
    # => An exclusion constraint keeps them consistent across the models
    actual: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # `.prediction`s are stored as `float`s with 5 decimals, possibly negative
    # => They are rounded to whole orders on the fly if required
    prediction: orm.Mapped[float] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    # -- Confidence intervals --

    # They are treated like the `.prediction`s
    # but are `NULL` if a method does not calculate them

    low80: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    high80: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    low95: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    high95: orm.Mapped[float | None] = orm.mapped_column(
        psql.DOUBLE_PRECISION,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # There can be only one prediction per forecasting setting
        sa.UniqueConstraint(
            "pixel_id",
            "start_at",
            "time_step",
            "train_horizon",
            "model",
        ),
        # -- Exclusion constraints --
        # A model is a `.model` with its `.train_horizon`
        # => The `.actual` order count must not depend on it
        psql.ExcludeConstraint(
            ("pixel_id", "="),
            ("start_at", "="),
            ("time_step", "="),
            ("actual", "<>"),
            using="gist",
            name="actuals_agree_across_models",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["pixel_id"],
            ["pixels.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            f"""
            NOT (
                EXTRACT(HOUR FROM start_at) < {meta.FIRST_HOUR}
                OR
                {meta.LAST_HOUR} < EXTRACT(HOUR FROM start_at)
            )
            """,
            name="start_at_must_be_within_operating_hours",
        ),
        sa.CheckConstraint(
            "EXTRACT(MINUTE FROM start_at)::INTEGER % 15 = 0",
            name="start_at_minutes_must_be_quarters_of_the_hour",
        ),
        sa.CheckConstraint(
            "EXTRACT(SECOND FROM start_at) = 0",
            name="start_at_allows_no_seconds",
        ),
        sa.CheckConstraint(
            "EXTRACT(MICROSECONDS FROM start_at)::INTEGER % 1000000 = 0",
            name="start_at_allows_no_microseconds",
        ),
        sa.CheckConstraint(
            "0 < time_step",
            name="time_step_must_be_positive",
        ),
        sa.CheckConstraint(
            "0 < train_horizon",
            name="training_horizon_must_be_positive",
        ),
        sa.CheckConstraint(
            "0 <= actual",
            name="actuals_must_be_non_negative",
        ),
        sa.CheckConstraint(
            """
            NOT (
                (
                    low80 IS NULL
                    AND
                    high80 IS NOT NULL
                )
                OR
                (
                    low80 IS NOT NULL
                    AND
                    high80 IS NULL
                )
                OR
                (
                    low95 IS NULL
                    AND
                    high95 IS NOT NULL
                )
                OR
                (
                    low95 IS NOT NULL
                    AND
                    high95 IS NULL
                )
            )
            """,
            name="ci_upper_and_lower_bounds",
        ),
        sa.CheckConstraint(
            """
            NOT (
                prediction < low80
                OR
                prediction < low95
                OR
                high80 < prediction
                OR
                high95 < prediction
            )
            """,
            name="prediction_must_be_within_ci",
        ),
        sa.CheckConstraint(
            """
            NOT (
                high80 < low80
                OR
                high95 < low95
            )
            """,
            name="ci_lower_bound_not_above_upper_bound",
        ),
        sa.CheckConstraint(
            """
            NOT (
                low80 < low95
                OR
                high95 < high80
            )
            """,
            name="ci95_not_narrower_than_ci80",
        ),
        # -- Indexes --
        sa.Index(
            "ix_forecasts_on_pixel_id",
            "pixel_id",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

    pixel: orm.Mapped[db.Pixel] = orm.relationship(
        "Pixel",
        back_populates="forecasts",
    )

    def __repr__(self) -> str:
        cls = self.__class__.__name__
        return (
            f"<{cls}: {self.prediction} for pixel #{self.pixel_id} at {self.start_at}>"
        )

    # == Methods ==

    @classmethod
    def from_dataframe(
        cls,
        pixel: db.Pixel,
        time_step: int,
        train_horizon: int,
        model: str,
        data: pd.DataFrame,
    ) -> list[t.Self]:
        """Convert results from the forecasting `*Model`s into `Forecast`s.

        This is an alternative constructor method.

        Background: The functions in `velofy.forecasts.methods`
        return `pd.DataFrame`s with "start_at" (i.e., `pd.Timestamp`s)
        values in the index and five columns "prediction", "low80", "high80",
        "low95", and "high95" with `np.float64` values. The `*Model.predict()`
        methods in `velofy.forecasts.models` then add an "actual"
        column. This constructor converts these results into `Forecast`s.
        Also, the `np.float64` values are cast as plain `float` ones as
        otherwise `sqlalchemy` and the database would complain.

        Args:
            pixel: in which the forecast is made
            time_step: length of one time step in minutes
            train_horizon: length of the training horizon in weeks
            model: name of the forecasting model
            data: a `pd.DataFrame` as described above (i.e.,
                with the six columns holding `float`s)

        Returns:
            forecasts: the `data` as `Forecast`s
        """
        forecasts = []

        rows = data[["actual", "prediction", "low80", "high80", "low95", "high95"]]

        for (
            timestamp_idx,
            actual,
            prediction,
            low80,
            high80,
            low95,
            high95,
        ) in rows.itertuples(name=None):
            forecasts.append(
                cls(
                    pixel=pixel,
                    start_at=timestamp_idx.to_pydatetime(),
                    time_step=time_step,
                    train_horizon=train_horizon,
                    model=model,
                    actual=int(actual),
                    prediction=float(round(prediction, 5)),
                    # `sqlalchemy` does not convert `float('NaN')`s into `None`s
                    # => Cast the values explicitly
                    low80=None if math.isnan(low80) else float(round(low80, 5)),
                    high80=None if math.isnan(high80) else float(round(high80, 5)),
                    low95=None if math.isnan(low95) else float(round(low95, 5)),
                    high95=None if math.isnan(high95) else float(round(high95, 5)),
                ),
            )

        return forecasts
