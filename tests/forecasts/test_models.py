"""Tests for the `velofy.forecasts.models` sub-package."""

import typing as t

import pandas as pd
import pytest
import sqlalchemy as sa

from tests import config as test_config
from velofy import db
from velofy.forecasts import models


MODELS = (
    models.HorizontalETSModel,
    models.HorizontalSMAModel,
    models.RealtimeARIMAModel,
    models.VerticalARIMAModel,
    models.TrivialModel,
)


@pytest.mark.parametrize("model_cls", MODELS)
class TestGenericForecastingModelProperties:
    """Test everything all concrete `*Model`s have in common.

    The test cases here replace testing the `ForecastingModelABC` class on its own.

    As uncertainty is in the nature of forecasting, we do not test the individual
    point forecasts or confidence intervals themselves. Instead, we confirm
    that all the `*Model`s adhere to the `ForecastingModelABC` generically.
    So, these test cases are more like integration tests conceptually.

    Also, note that some `methods.*.predict()` functions use R behind the scenes.
    """

    def test_create_model(self, model_cls, order_history):
        """Test instantiation of a new and concrete `*Model`."""
        model = model_cls(order_history=order_history)

        assert model is not None

    def test_model_has_a_name(self, model_cls, order_history):
        """Access the `*Model.name` class variable."""
        model = model_cls(order_history=order_history)

        result = model.name

        assert isinstance(result, str)

    unique_model_names: t.ClassVar[set[str]] = set()

    def test_each_model_has_a_unique_name(self, model_cls, order_history):
        """The `*Model.name` values must be unique across all `*Model`s.

        Important: this test case has a side effect that is visible
        across the different parametrized versions of this case.
        """
        model = model_cls(order_history=order_history)

        assert model.name not in self.unique_model_names

        self.unique_model_names.add(model.name)

    @pytest.mark.r
    def test_make_prediction_structure(
        self,
        model_cls,
        order_history,
        pixel,
        predict_at,
    ):
        """`*Model.predict()` returns a `pd.DataFrame` ...

        ... with known columns.
        """
        model = model_cls(order_history=order_history)

        result = model.predict(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == [
            "actual",
            "prediction",
            "low80",
            "high80",
            "low95",
            "high95",
        ]

    @pytest.mark.r
    def test_make_prediction_for_given_time_step(
        self,
        model_cls,
        order_history,
        pixel,
        predict_at,
    ):
        """`*Model.predict()` returns a row for ...

        ... the time step starting at `predict_at`.
        """
        model = model_cls(order_history=order_history)

        result = model.predict(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert predict_at in result.index

    @pytest.mark.r
    def test_make_prediction_contains_actual_values(
        self,
        model_cls,
        order_history,
        pixel,
        predict_at,
    ):
        """`*Model.predict()` returns a `pd.DataFrame` ...

        ... where the "actual" and "prediction" columns must not be empty.
        """
        model = model_cls(order_history=order_history)

        result = model.predict(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert not result["actual"].isna().any()
        assert not result["prediction"].isna().any()

    @pytest.mark.db
    @pytest.mark.r
    @pytest.mark.usefixtures("db_session")
    def test_make_forecast(
        self,
        model_cls,
        order_history,
        pixel,
        predict_at,
    ):
        """`*Model.make_forecast()` returns a `Forecast`."""
        model = model_cls(order_history=order_history)

        result = model.make_forecast(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, db.Forecast)
        assert result.pixel == pixel
        assert result.start_at == predict_at
        assert result.train_horizon == test_config.LONG_TRAIN_HORIZON

    @pytest.mark.db
    @pytest.mark.r
    def test_make_forecast_is_cached(
        self,
        db_session,
        model_cls,
        order_history,
        pixel,
        predict_at,
    ):
        """`*Model.make_forecast()` caches the `Forecast`."""
        model = model_cls(order_history=order_history)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.Forecast)) == 0
        )

        result1 = model.make_forecast(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        n_cached_forecasts = db_session.scalar(
            sa.select(sa.func.count()).select_from(db.Forecast),
        )
        assert n_cached_forecasts >= 1

        result2 = model.make_forecast(
            pixel=pixel,
            predict_at=predict_at,
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert n_cached_forecasts == db_session.scalar(
            sa.select(sa.func.count()).select_from(db.Forecast),
        )

        assert result1 == result2


class TestChooseTacticalModel:
    """Tests for the `models.choose_tactical_model()` function."""

    def test_best_model_with_high_demand(
        self,
        order_history,
        good_pixel_id,
        predict_at,
    ):
        """With high demand, the average daily demand is `.>= 25.0`."""
        # With 12 time steps per day, the ADD becomes `36.0`
        order_history._data.loc[:, "n_orders"] = 3

        result = models.choose_tactical_model(
            order_history,
            pixel_id=good_pixel_id,
            predict_day=predict_at.date(),
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, models.HorizontalETSModel)

    def test_best_model_with_medium_demand(
        self,
        order_history,
        good_pixel_id,
        predict_at,
    ):
        """With medium demand, the average daily demand is `>= 10.0` and `< 25.0`."""
        # With 12 time steps per day, the ADD becomes `24.0`
        order_history._data.loc[:, "n_orders"] = 2

        result = models.choose_tactical_model(
            order_history,
            pixel_id=good_pixel_id,
            predict_day=predict_at.date(),
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, models.HorizontalETSModel)

    def test_best_model_with_low_demand(
        self,
        order_history,
        good_pixel_id,
        predict_at,
    ):
        """With low demand, the average daily demand is `>= 2.5` and `< 10.0`."""
        # With 12 time steps per day, the ADD becomes `12.0` ...
        data = order_history._data
        data.loc[:, "n_orders"] = 1

        # ... and set three additional time steps per day to `0`
        data.loc[
            # all `Pixel`s, all `Order`s in time steps starting at 11 am
            (slice(None), slice(data.index.levels[1][0], None, 12)),
            "n_orders",
        ] = 0
        data.loc[
            # all `Pixel`s, all `Order`s in time steps starting at 12 am
            (slice(None), slice(data.index.levels[1][1], None, 12)),
            "n_orders",
        ] = 0
        data.loc[
            # all `Pixel`s, all `Order`s in time steps starting at 1 pm
            (slice(None), slice(data.index.levels[1][2], None, 12)),
            "n_orders",
        ] = 0

        result = models.choose_tactical_model(
            order_history,
            pixel_id=good_pixel_id,
            predict_day=predict_at.date(),
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, models.HorizontalSMAModel)

    def test_best_model_with_no_demand(
        self,
        order_history,
        good_pixel_id,
        predict_at,
    ):
        """Without demand, the average daily demand is `< 2.5`."""
        order_history._data.loc[:, "n_orders"] = 0

        result = models.choose_tactical_model(
            order_history,
            pixel_id=good_pixel_id,
            predict_day=predict_at.date(),
            train_horizon=test_config.LONG_TRAIN_HORIZON,
        )

        assert isinstance(result, models.TrivialModel)

    def test_best_model_for_unknown_train_horizon(
        self,
        order_history,
        good_pixel_id,
        predict_at,
    ):
        """For `train_horizon` values not included in the rule-based system ...

        ... the function raises a `RuntimeError`.
        """
        with pytest.raises(RuntimeError, match="no rule"):
            models.choose_tactical_model(
                order_history,
                pixel_id=good_pixel_id,
                predict_day=predict_at.date(),
                train_horizon=test_config.SHORT_TRAIN_HORIZON,
            )
