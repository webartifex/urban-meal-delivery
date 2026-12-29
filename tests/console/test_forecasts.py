"""Integration tests for the `velofy.console.forecasts` module."""

import datetime as dt
import logging

import pytest
import sqlalchemy as sa

from tests import config as test_config
from velofy import db
from velofy.console import forecasts
from velofy.forecasts import models


@pytest.mark.db
class TestTacticalHeuristic:
    """Test the `tactical-forecasts` command."""

    @pytest.fixture
    def _busy_and_quiet_pixel(
        self,
        db_session,
        grid,
        pixel,
        make_address,
        make_restaurant,
        make_order,
    ):
        """Two `Pixel`s with just enough data to predict the `END` day.

        The first one has exactly 10 orders per day (i.e., "medium demand"),
        of which one is placed before 11:15. So, with an offset,
        the `OrderHistory` misses an order and the demand looks "low".

        The second one has "no demand".
        """
        quiet_pixel = db.Pixel(id=2, grid=grid, n_x=1, n_y=0)
        db_session.add(grid)

        restaurants = []
        for pixel_ in (pixel, quiet_pixel):
            address = make_address()
            address.pixels.append(pixel_)
            restaurants.append(make_restaurant(address=address))
        busy, quiet = restaurants

        for day in range(57):
            for minute in (5, *range(80, 89)):
                placed_at = test_config.START + dt.timedelta(days=day, minutes=minute)
                db_session.add(make_order(restaurant=busy, placed_at=placed_at))

        for day in (0, 56):
            placed_at = test_config.START + dt.timedelta(days=day)
            db_session.add(make_order(restaurant=quiet, placed_at=placed_at))

        db_session.commit()

    @pytest.fixture
    def load_forecasts(self, db_session):
        """Load all `Forecast`s in the database."""

        def func():
            return db_session.execute(
                sa.select(
                    db.Forecast.id,
                    db.Forecast.pixel_id,
                    db.Forecast.model,
                    db.Forecast.start_at,
                    db.Forecast.actual,
                    db.Forecast.prediction,
                ).order_by(db.Forecast.id),
            ).all()

        return func

    @pytest.mark.r
    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    @pytest.mark.parametrize(
        ["offset", "busy_actuals", "quiet_actuals"],
        [
            (0, [1, 9] + 10 * [0], [1] + 11 * [0]),
            # The orders before 11:15 are not in any time step
            (15, [0, 9] + 10 * [0], 12 * [0]),
        ],
    )
    def test_make_forecasts(
        self,
        cli,
        load_forecasts,
        offset,
        busy_actuals,
        quiet_actuals,
    ):
        """Make `Forecast`s for all `Pixel`s with the same `*Model`s."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--offset", str(offset)],
        )

        assert result.exit_code == 0

        rows = load_forecasts()

        for pixel_id, model, actuals in (
            (1, "hets", busy_actuals),
            (2, "trivial", quiet_actuals),
        ):
            in_pixel = [row for row in rows if row.pixel_id == pixel_id]
            assert {row.model for row in in_pixel} == {model}
            assert [row.start_at for row in in_pixel] == [
                dt.datetime.combine(test_config.END.date(), dt.time(hour, offset))
                for hour in range(11, 23)
            ]
            assert [row.actual for row in in_pixel] == actuals

    @pytest.mark.r
    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    @pytest.mark.parametrize(
        ["model", "pixel_id"],
        [("hets", 1), ("hsma", 1), ("rtarima", 1), ("trivial", 2), ("varima", 1)],
    )
    def test_choose_a_model(self, cli, load_forecasts, model, pixel_id):
        """Only the "trivial" model is used for the `Pixel` with "no demand"."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--offset", "15", "--model", model],
        )

        assert result.exit_code == 0

        rows = load_forecasts()

        assert {(row.pixel_id, row.model) for row in rows} == {(pixel_id, model)}
        assert [row.start_at for row in rows] == [
            dt.datetime.combine(test_config.END.date(), dt.time(hour, 15))
            for hour in range(11, 23)
        ]

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_log_the_progress(self, caplog, cli):
        """Log a message at the start, after each `Pixel`, and at the end."""
        caplog.set_level(logging.INFO, logger="velofy")

        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--offset", "15", "--model", "hsma"],
        )

        assert result.exit_code == 0

        label = "Paris, 1000 m, 60 min, 8 weeks, offset 15, hsma: "
        assert all(message.startswith(label) for message in caplog.messages)

        started, busy, quiet, finished = (
            message.removeprefix(label) for message in caplog.messages
        )
        assert started == "started"
        assert busy.startswith("finished pixel #1 (1 of 2) with 1 days after")
        assert quiet.startswith("finished pixel #2 (2 of 2) with 0 days after")
        assert finished == "finished"

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_short_training_horizon(self, cli, load_forecasts):
        """The first prediction is for the day right after the training horizon."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--train-horizon", "3", "--model", "hsma"],
        )

        assert result.exit_code == 0

        rows = load_forecasts()

        first_day = test_config.START.date() + dt.timedelta(weeks=3)
        n_days = (test_config.END.date() - first_day).days + 1
        assert rows[0].start_at.date() == first_day
        assert len(rows) == 12 * n_days
        assert {row.pixel_id for row in rows} == {1}

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    @pytest.mark.parametrize(
        ["from_", "to", "first", "last"],
        [
            (30, 32, 30, 32),
            (30, 30, 30, 30),
            (30, None, 30, 56),
            (None, 30, 21, 30),
            # The options do not make the time span longer
            (0, 100, 21, 56),
        ],
    )
    def test_choose_the_days(self, cli, load_forecasts, from_, to, first, last):
        """Only make `Forecast`s for the given days."""
        first_day = test_config.START.date()
        args = ["--city", "paris", "--train-horizon", "3", "--model", "hsma"]
        if from_ is not None:
            args += ["--from", str(first_day + dt.timedelta(days=from_))]
        if to is not None:
            args += ["--to", str(first_day + dt.timedelta(days=to))]

        result = cli.invoke(forecasts.tactical_heuristic, args)

        assert result.exit_code == 0
        assert [row.start_at.date() for row in load_forecasts()] == [
            first_day + dt.timedelta(days=day)
            for day in range(first, last + 1)
            for _ in range(12)
        ]

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_no_order_on_the_chosen_days(self, cli, load_forecasts):
        """There is nothing to predict after the last `Order`."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--from", "2020-01-01", "--model", "hsma"],
        )

        assert result.exit_code == 0
        assert not load_forecasts()

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_pixel_with_only_pre_orders(
        self,
        cli,
        db_session,
        grid,
        make_address,
        make_restaurant,
        make_order,
        load_forecasts,
    ):
        """Scheduled `Order`s are no demand, so there is nothing to predict."""
        pre_order_pixel = db.Pixel(id=3, grid=grid, n_x=2, n_y=0)
        db_session.add(pre_order_pixel)
        address = make_address()
        address.pixels.append(pre_order_pixel)
        restaurant = make_restaurant(address=address)
        db_session.add(make_order(restaurant=restaurant, scheduled=True))
        db_session.commit()

        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--model", "hsma"],
        )

        assert result.exit_code == 0
        assert {row.pixel_id for row in load_forecasts()} == {1}

    @pytest.mark.r
    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_keep_existing_forecasts(self, cli, db_session, load_forecasts):
        """Only make missing `Forecast`s and do not overwrite existing ones."""
        cli.invoke(forecasts.tactical_heuristic, ["--city", "paris"])

        # Mark a `Forecast` and simulate an interrupted run with a gap
        existing, missing = load_forecasts()[:2]
        db_session.execute(
            sa.update(db.Forecast)
            .where(db.Forecast.id == existing.id)
            .values(prediction=99, low80=99, high80=99, low95=99, high95=99),
        )
        db_session.execute(sa.delete(db.Forecast).where(db.Forecast.id == missing.id))
        db_session.commit()
        before = load_forecasts()

        result = cli.invoke(forecasts.tactical_heuristic, ["--city", "paris"])

        assert result.exit_code == 0

        after = load_forecasts()

        assert after[:-1] == before
        assert before[0].prediction == 99
        assert after[-1].start_at == missing.start_at

    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    @pytest.mark.parametrize(
        "model",
        [
            # Without a model and with "hets", the command calls R
            pytest.param(None, marks=pytest.mark.r),
            pytest.param("hets", marks=pytest.mark.r),
            "trivial",
        ],
    )
    def test_skip_existing_forecasts(self, cli, monkeypatch, model):
        """Do not even look at the `Forecast`s already in the database."""
        args = ["--city", "paris"]
        if model:
            args += ["--model", model]

        assert cli.invoke(forecasts.tactical_heuristic, args).exit_code == 0

        calls = []
        monkeypatch.setattr(
            models.ForecastingModelABC,
            "make_forecast",
            lambda *_args, **kwargs: calls.append(kwargs),
        )

        assert cli.invoke(forecasts.tactical_heuristic, args).exit_code == 0
        assert not calls

    @pytest.mark.usefixtures("db_session")
    def test_no_city(self, cli):
        """The city is not in the database."""
        result = cli.invoke(forecasts.tactical_heuristic, ["--city", "paris"])

        assert result.exit_code == 1
        assert "Paris is not in the database" in result.output

    def test_no_grid(self, cli, db_session, grid):
        """The city only has a `Grid` with another side length."""
        db_session.add(grid)
        db_session.commit()

        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--side-length", "707"],
        )

        assert result.exit_code == 1
        assert "Paris has no grid" in result.output


class TestInvalidOptions:
    """Test the `tactical-forecasts` command with invalid options.

    The command stops before it uses the database.
    """

    def test_from_after_to(self, cli):
        """The first day must not be after the last one."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--from", "2016-10-02", "--to", "2016-10-01"],
        )

        assert result.exit_code == 1
        assert '"--from" must not be after "--to"' in result.output

    def test_short_training_horizon_without_a_model(self, cli):
        """The heuristic only works for 7 and 8 weeks."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--train-horizon", "6"],
        )

        assert result.exit_code == 1
        assert 'requires "--model"' in result.output

    def test_offset_not_shorter_than_time_step(self, cli):
        """An offset of 45 minutes does not work with 30-minute time steps."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["--city", "paris", "--time-step", "30", "--offset", "45"],
        )

        assert result.exit_code == 1
        assert '"--offset" must be shorter than "--time-step"' in result.output

    def test_forget_the_city(self, cli):
        """There is no default for the city."""
        result = cli.invoke(forecasts.tactical_heuristic)

        assert result.exit_code == 2
        assert "Missing option '--city'" in result.output
