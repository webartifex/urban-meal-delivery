"""Integration tests for the `velofy.console.forecasts` module."""

import datetime as dt

import pytest
import sqlalchemy as sa

from tests import config as test_config
from velofy import db
from velofy.console import forecasts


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
    def test_without_an_offset(self, cli, load_forecasts):
        """Make `Forecast`s for all `Pixel`s."""
        result = cli.invoke(forecasts.tactical_heuristic, ["paris"])

        assert result.exit_code == 0

        rows = load_forecasts()

        full_hours = [dt.time(hour) for hour in range(11, 23)]
        for pixel_id, model in ((1, "hets"), (2, "trivial")):
            times = [row.start_at.time() for row in rows if row.pixel_id == pixel_id]
            assert times == full_hours
            assert {row.model for row in rows if row.pixel_id == pixel_id} == {model}

    @pytest.mark.r
    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_with_an_offset(self, cli, load_forecasts):
        """Make `Forecast`s only for `Pixel`s with medium or high demand."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["paris", "1000", "60", "8", "15"],
        )

        assert result.exit_code == 0

        rows = load_forecasts()

        assert {(row.pixel_id, row.model) for row in rows} == {(1, "hets")}
        assert [row.start_at for row in rows] == [
            dt.datetime.combine(test_config.END.date(), dt.time(hour, 15))
            for hour in range(11, 23)
        ]
        # The orders placed from 12:20 on are in the time step starting at 12:15
        assert [row.actual for row in rows] == [0, 9] + 10 * [0]

    @pytest.mark.r
    @pytest.mark.usefixtures("_busy_and_quiet_pixel")
    def test_keep_existing_forecasts(self, cli, db_session, load_forecasts):
        """Only make missing `Forecast`s and do not overwrite existing ones."""
        cli.invoke(forecasts.tactical_heuristic, ["paris"])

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

        result = cli.invoke(forecasts.tactical_heuristic, ["paris"])

        assert result.exit_code == 0

        after = load_forecasts()

        assert after[:-1] == before
        assert before[0].prediction == 99
        assert after[-1].start_at == missing.start_at

    def test_offset_not_shorter_than_time_step(self, cli):
        """An offset of 45 minutes does not work with 30-minute time steps."""
        result = cli.invoke(
            forecasts.tactical_heuristic,
            ["paris", "1000", "30", "8", "45"],
        )

        assert result.exit_code == 1
        assert '"OFFSET" must be shorter than "TIME_STEP"' in result.output

    @pytest.mark.usefixtures("db_session")
    def test_no_city(self, cli):
        """The city is not in the database."""
        result = cli.invoke(forecasts.tactical_heuristic, ["paris"])

        assert result.exit_code == 1
        assert "Paris is not in the database" in result.output

    def test_no_grid(self, cli, db_session, grid):
        """The city only has a `Grid` with another side length."""
        db_session.add(grid)
        db_session.commit()

        result = cli.invoke(forecasts.tactical_heuristic, ["paris", "707"])

        assert result.exit_code == 1
        assert "Paris has no grid" in result.output
