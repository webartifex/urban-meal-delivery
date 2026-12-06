"""CLI script to forecast demand.

The main purpose of this script is to pre-populate the `db.Forecast` table
with demand predictions such that they can readily be used by the
predictive routing algorithms.
"""

import datetime as dt

import click
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import config as pkg_config
from velofy import db
from velofy.console import decorators
from velofy.forecasts import timify


@click.command()
@click.argument(
    "city",
    default="Paris",
    metavar="[CITY]",
    type=click.Choice(["Bordeaux", "Lyon", "Paris"], case_sensitive=False),
)
@click.argument(
    "side_length",
    default=1000,
    metavar="[SIDE_LENGTH]",
    type=click.Choice(pkg_config.GRID_SIDE_LENGTHS),
)
@click.argument(
    "time_step",
    default=60,
    metavar="[TIME_STEP]",
    type=click.Choice(pkg_config.TIME_STEPS),
)
@click.argument(
    "train_horizon",
    default=8,
    metavar="[TRAIN_HORIZON]",
    type=click.Choice(pkg_config.TRAIN_HORIZONS),
)
@decorators.db_revision("8bfb928a31f8")
def tactical_heuristic(  # noqa:D417,DOC001
    city: str,
    side_length: int,
    time_step: int,
    train_horizon: int,
) -> None:  # pragma: no cover
    """Predict demand for all pixels and days in a city.

    This command makes demand `Forecast`s for all `Pixel`s and days
    for tactical purposes with the heuristic specified in
    `velofy.forecasts.timify.OrderHistory.choose_tactical_model()`.

    According to this heuristic, there is exactly one `Forecast` per
    `Pixel` and time step (e.g., hour of the day with 60-minute time steps)
    given the lengths of the training horizon and a time step. That is so
    as the heuristic chooses the most promising forecasting `*Model`.

    All `Forecast`s are persisted to the database so that they can be readily
    used by the predictive routing algorithms.

    This command first checks which `Forecast`s still need to be made
    and then does its work. So, it can be interrupted at any point in
    time and then simply continues where it left off the next time it
    is executed.

    Important: In a future revision, this command may need to be adapted such
    that it does not simply obtain the last time step for which a `Forecast`
    was made and continues from there. The reason is that another future command
    may make predictions using all available forecasting `*Model`s per `Pixel`
    and time step.

    Arguments:

    CITY: one of "Bordeaux", "Lyon", or "Paris" (=default)

    SIDE_LENGTH: of a pixel in the grid in meters; defaults to `1000`

    TIME_STEP: length of one time step in minutes; defaults to `60`

    TRAIN_HORIZON: length of the training horizon in weeks; defaults to `8`
    """  # noqa:D412,D417 => Formatted as `click` help text
    # Input validation

    # `click` already checks the choices, but the database may lack the data
    try:
        city_obj = db.session.scalars(sa.select(db.City).filter_by(name=city)).one()
    except sa_exc.NoResultFound:
        msg = f"{city} is not in the database"
        raise click.ClickException(msg) from None

    for grid in city_obj.grids:
        if grid.side_length == side_length:
            break
    else:
        msg = f"{city} has no grid with a SIDE_LENGTH of {side_length}"
        raise click.ClickException(msg)

    click.echo(
        "Parameters: "
        f"city={city}, grid.side_length={side_length}, "
        f"time_step={time_step}, train_horizon={train_horizon}",
    )

    # Load the historic order data
    order_history = timify.OrderHistory(grid=grid, time_step=time_step)
    order_history.aggregate_orders()

    # Run the tactical heuristic

    for pixel in grid.pixels:
        # Continue on the day of the last prediction ...
        # (assuming that no other command makes `Forecast`s)
        last_predict_at = db.session.scalar(
            sa.select(sa.func.max(db.Forecast.start_at))
            .join(db.Pixel, db.Forecast.pixel_id == db.Pixel.id)
            .join(db.Grid, db.Pixel.grid_id == db.Grid.id)
            .where(db.Forecast.pixel == pixel)
            .where(db.Grid.side_length == side_length)
            .where(db.Forecast.time_step == time_step)
            .where(db.Forecast.train_horizon == train_horizon),
        )
        # ... or start `train_horizon` weeks after the first `Order`
        # if no `Forecast`s are in the database yet
        if last_predict_at is None:
            predict_day = order_history.first_order_at(pixel_id=pixel.id).date()
            predict_day += dt.timedelta(weeks=train_horizon)
        else:
            predict_day = last_predict_at.date()

        # Go over all days in chronological order ...
        while predict_day <= order_history.last_order_at(pixel_id=pixel.id).date():
            # ... and choose the most promising `*Model` for that day
            model = order_history.choose_tactical_model(
                pixel_id=pixel.id,
                predict_day=predict_day,
                train_horizon=train_horizon,
            )
            click.echo(
                f"Predicting pixel #{pixel.id} in {city} "
                f"for {predict_day} with {model.name}",
            )

            # Only loop over the time steps corresponding to working hours
            predict_at = dt.datetime(
                predict_day.year,
                predict_day.month,
                predict_day.day,
                pkg_config.SERVICE_START,
            )
            while predict_at.hour < pkg_config.SERVICE_END:
                model.make_forecast(
                    pixel=pixel,
                    predict_at=predict_at,
                    train_horizon=train_horizon,
                )

                predict_at += dt.timedelta(minutes=time_step)

            predict_day += dt.timedelta(days=1)
