"""CLI script to forecast demand.

The main purpose of this script is to pre-populate the `db.Forecast` table
with demand predictions such that they can readily be used by the
predictive routing algorithms.
"""

import datetime as dt
import logging
import time

import click
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import config as pkg_config
from velofy import db
from velofy.forecasts import models
from velofy.forecasts import timify


logger = logging.getLogger(__name__)


def choose_model(
    order_history: timify.OrderHistory,
    pixel_id: int,
    predict_day: dt.date,
    train_horizon: int,
    model: str | None,
) -> type[models.ForecastingModelABC] | None:
    """Choose the forecasting `*Model` for a `Pixel` on a day.

    Args:
        order_history: without an offset as the demand must include all `Order`s
        pixel_id: `Pixel` for which demand is predicted
        predict_day: day for which demand is predicted
        train_horizon: weeks of historic data used for the prediction
        model: name of the `*Model`; `None` means the most promising one

    Returns:
        the `*Model`; `None` if it does not apply to the demand level
    """
    if model is None:
        best_model = order_history.choose_tactical_model(
            pixel_id=pixel_id,
            predict_day=predict_day,
            train_horizon=train_horizon,
        )
        return type(best_model)

    add = order_history.avg_daily_demand(
        pixel_id=pixel_id,
        predict_day=predict_day,
        train_horizon=train_horizon,
    )
    no_demand = add < pkg_config.NO_DEMAND_LIMIT

    # Only the trivial `*Model` is for "no demand"
    if no_demand == (model == models.TrivialModel.name):
        return models.TACTICAL_MODELS[model]

    return None


def find_existing(
    pixel: db.Pixel,
    time_step: int,
    train_horizon: int,
) -> set[tuple[str, dt.datetime]]:
    """Find all `Forecast`s of a `Pixel` that are already in the database.

    One query per `Pixel` is a lot faster than one per `Forecast`.

    Args:
        pixel: `Pixel` for which demand is predicted
        time_step: length of one time step in minutes
        train_horizon: weeks of historic data used for the prediction

    Returns:
        the names of the `*Model`s together with the starts of the time steps
    """
    rows = db.session.execute(
        sa.select(db.Forecast.model, db.Forecast.start_at).filter_by(
            pixel=pixel,
            time_step=time_step,
            train_horizon=train_horizon,
        ),
    )
    return {(model, start_at) for model, start_at in rows}


@click.command()
@click.argument(
    "city",
    default="Paris",
    metavar="[CITY]",
    type=click.Choice(pkg_config.CITIES, case_sensitive=False),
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
@click.option(
    "--model",
    type=click.Choice(list(models.TACTICAL_MODELS)),
    help="Use this model instead of the most promising one.",
)
def tactical_heuristic(  # noqa: C901,D417,DOC001,PLR0913
    city: str,
    side_length: int,
    time_step: int,
    train_horizon: int,
    offset: int,
    *,
    model: str | None,
) -> None:
    """Predict demand for all pixels and days in a city.

    This command makes demand `Forecast`s for all `Pixel`s and days
    for tactical purposes with the heuristic specified in
    `velofy.forecasts.timify.OrderHistory.choose_tactical_model()`.

    According to this heuristic, there is exactly one `Forecast` per
    `Pixel` and time step (e.g., hour of the day with 60-minute time steps)
    given the lengths of the training horizon and a time step. That is so
    as the heuristic chooses the most promising forecasting `*Model`.

    With `--model`, all `Forecast`s are made with this `*Model` instead.
    Then, `Pixel`s with "no demand" on a day (i.e., less than 2.5 orders per
    day on average) are skipped. The "trivial" `*Model` is the opposite:
    It is only used for them. So, all `*Model`s together leave no gaps.

    All `Forecast`s are persisted to the database so that they can be readily
    used by the predictive routing algorithms.

    `Forecast`s already in the database are neither made again nor overwritten.
    So, this command can be interrupted at any point in time and then
    simply continues where it left off the next time it is executed.

    Arguments:

    CITY: one of "Bordeaux", "Lyon", or "Paris" (=default)

    SIDE_LENGTH: of a pixel in the grid in meters; defaults to `1000`

    TIME_STEP: length of one time step in minutes; defaults to `60`

    TRAIN_HORIZON: length of the training horizon in weeks; defaults to `8`;
    less than `7` weeks require the `--model` option

    OFFSET: minutes by which the time steps start later; defaults to `0`
    """  # noqa: D412 => Formatted as `click` help text
    # Input validation

    if offset >= time_step:
        msg = '"OFFSET" must be shorter than "TIME_STEP"'
        raise click.ClickException(msg)

    # The heuristic has no rules for shorter training horizons
    if model is None and train_horizon < 7:
        msg = 'a "TRAIN_HORIZON" of less than 7 weeks requires "--model"'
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

    # Several of these commands may run at the same time
    # => Each message must tell which one it belongs to
    label = (
        f"{city}, {side_length} m, {time_step} min, {train_horizon} weeks, "
        f"offset {offset}, {model or 'best model'}"
    )
    logger.info("%s: started", label)
    started_at = time.monotonic()

    # The historic order data are loaded on first use
    order_history = timify.OrderHistory(grid=grid, time_step=time_step)
    shifted_order_history = timify.OrderHistory(
        grid=grid,
        time_step=time_step,
        offset=offset,
    )

    for index, pixel in enumerate(grid.pixels, start=1):
        n_days = 0
        existing = find_existing(pixel, time_step, train_horizon)

        # Start `train_horizon` weeks after the first `Order`
        first_day = order_history.first_order_at(pixel_id=pixel.id).date()
        first_day += dt.timedelta(weeks=train_horizon)
        last_day = order_history.last_order_at(pixel_id=pixel.id).date()

        # Go over all days in chronological order
        for day in range((last_day - first_day).days + 1):
            predict_day = first_day + dt.timedelta(days=day)

            model_cls = choose_model(
                order_history=order_history,
                pixel_id=pixel.id,
                predict_day=predict_day,
                train_horizon=train_horizon,
                model=model,
            )

            if model_cls is None:
                continue

            # Without an `offset`, the data need not be loaded twice
            chosen_model = model_cls(
                order_history=shifted_order_history if offset else order_history,
            )

            # Only loop over the time steps corresponding to working hours
            predict_at = dt.datetime.combine(
                predict_day,
                dt.time(pkg_config.SERVICE_START, offset),
            )
            while predict_at.hour < pkg_config.SERVICE_END:
                if (chosen_model.name, predict_at) not in existing:
                    chosen_model.make_forecast(
                        pixel=pixel,
                        predict_at=predict_at,
                        train_horizon=train_horizon,
                    )

                predict_at += dt.timedelta(minutes=time_step)

            n_days += 1

        logger.info(
            "%s: finished pixel #%d (%d of %d) with %d days after %.1f minutes",
            label,
            pixel.id,
            index,
            len(grid.pixels),
            n_days,
            (time.monotonic() - started_at) / 60,
        )

    logger.info("%s: finished", label)
