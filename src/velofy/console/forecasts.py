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
from velofy.forecasts import models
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
@click.argument(
    "offset",
    default=0,
    metavar="[OFFSET]",
    type=click.Choice(pkg_config.OFFSETS),
)
def tactical_heuristic(  # noqa: D417,DOC001
    city: str,
    side_length: int,
    time_step: int,
    train_horizon: int,
    offset: int,
) -> None:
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

    `Forecast`s already in the database are neither made again nor overwritten.
    So, this command can be interrupted at any point in time and then
    simply continues where it left off the next time it is executed.

    With an `OFFSET`, `Forecast`s are only made for `Pixel`s and days with
    medium or high demand as the simulations do not use any others.

    Arguments:

    CITY: one of "Bordeaux", "Lyon", or "Paris" (=default)

    SIDE_LENGTH: of a pixel in the grid in meters; defaults to `1000`

    TIME_STEP: length of one time step in minutes; defaults to `60`

    TRAIN_HORIZON: length of the training horizon in weeks; defaults to `8`

    OFFSET: minutes by which the time steps start later; defaults to `0`
    """  # noqa: D412 => Formatted as `click` help text
    # Input validation

    if offset >= time_step:
        msg = '"OFFSET" must be shorter than "TIME_STEP"'
        raise click.ClickException(msg)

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
        msg = f'{city} has no grid with a "SIDE_LENGTH" of {side_length}'
        raise click.ClickException(msg)

    click.echo(
        "Parameters: "
        f"city={city}, grid.side_length={side_length}, "
        f"time_step={time_step}, train_horizon={train_horizon}, offset={offset}",
    )

    # The historic order data are loaded on first use
    order_history = timify.OrderHistory(grid=grid, time_step=time_step)
    shifted_order_history = timify.OrderHistory(
        grid=grid,
        time_step=time_step,
        offset=offset,
    )

    # Run the tactical heuristic

    for pixel in grid.pixels:
        # Start `train_horizon` weeks after the first `Order`
        predict_day = order_history.first_order_at(pixel_id=pixel.id).date()
        predict_day += dt.timedelta(weeks=train_horizon)
        last_day = order_history.last_order_at(pixel_id=pixel.id).date()

        # Go over all days in chronological order ...
        while predict_day <= last_day:
            # ... and choose the most promising `*Model` for that day
            # => Without the `offset` as the demand must include all `Order`s
            model = order_history.choose_tactical_model(
                pixel_id=pixel.id,
                predict_day=predict_day,
                train_horizon=train_horizon,
            )

            if offset:
                # Skip days with no or low demand
                if not isinstance(model, models.HorizontalETSModel):
                    predict_day += dt.timedelta(days=1)
                    continue

                model = models.HorizontalETSModel(order_history=shifted_order_history)

            click.echo(
                f"Predicting pixel #{pixel.id} in {city} "
                f"for {predict_day} with {model.name}",
            )

            # Only loop over the time steps corresponding to working hours
            predict_at = dt.datetime.combine(
                predict_day,
                dt.time(pkg_config.SERVICE_START, offset),
            )
            while predict_at.hour < pkg_config.SERVICE_END:
                model.make_forecast(
                    pixel=pixel,
                    predict_at=predict_at,
                    train_horizon=train_horizon,
                )

                predict_at += dt.timedelta(minutes=time_step)

            predict_day += dt.timedelta(days=1)
