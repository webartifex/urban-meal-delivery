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
from velofy.console import decorators
from velofy.forecasts import models
from velofy.forecasts import timify


logger = logging.getLogger(__name__)


def choose_model(
    order_history: timify.OrderHistory,
    pixel_id: int,
    *,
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
        best_model = models.choose_tactical_model(
            order_history,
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
@click.option(
    "--city",
    required=True,
    type=click.Choice(pkg_config.CITIES, case_sensitive=False),
    help="Where to predict demand",
)
@click.option(
    "--side-length",
    default=1000,
    show_default=True,
    type=click.Choice(pkg_config.GRID_SIDE_LENGTHS),
    help="Pixel side length in meters",
)
@click.option(
    "--time-step",
    default=60,
    show_default=True,
    type=click.Choice(pkg_config.TIME_STEPS),
    help="Minutes per forecast",
)
@click.option(
    "--train-horizon",
    default=8,
    show_default=True,
    type=click.Choice(pkg_config.TRAIN_HORIZONS),
    help="Weeks of training data",
)
@click.option(
    "--offset",
    default=0,
    show_default=True,
    type=click.Choice(pkg_config.OFFSETS),
    help="Minutes to start later",
)
@click.option(
    "--from",
    "from_day",
    show_default="first possible day",
    type=click.DateTime(["%Y-%m-%d"]),
    metavar="YYYY-MM-DD",
    help="First day to predict",
)
@click.option(
    "--to",
    "to_day",
    show_default="last day with orders",
    type=click.DateTime(["%Y-%m-%d"]),
    metavar="YYYY-MM-DD",
    help="Last day to predict",
)
@click.option(
    "--model",
    type=click.Choice(list(models.TACTICAL_MODELS)),
    help="Use only this model",
)
@decorators.help_option
def tactical_heuristic(  # noqa: C901,DOC001,PLR0912,PLR0913
    *,
    city: str,
    side_length: int,
    time_step: int,
    train_horizon: int,
    offset: int,
    from_day: dt.datetime | None,
    to_day: dt.datetime | None,
    model: str | None,
) -> None:
    """Predict demand for pixels in a city.

    Existing forecasts are kept, so an interrupted run can be continued.

    Without --model, the most promising model is chosen for each pixel and day,
    which requires a --train-horizon of 7 or 8 weeks.

    With --model, pixels with less than 2.5 orders per day are skipped.
    The "trivial" model is the opposite: It is only used for these pixels.
    """
    # Input validation

    if offset >= time_step:
        msg = '"--offset" must be shorter than "--time-step"'
        raise click.ClickException(msg)

    if from_day and to_day and from_day > to_day:
        msg = '"--from" must not be after "--to"'
        raise click.ClickException(msg)

    # The heuristic has no rules for shorter training horizons
    if model is None and train_horizon < 7:
        msg = 'a "--train-horizon" of less than 7 weeks requires "--model"'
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
        msg = f'{city} has no grid with a "--side-length" of {side_length}'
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

        # Only ad-hoc `Order`s count as demand
        # => A `Pixel` with only scheduled ones is not in the `order_history`
        try:
            first_order_at = order_history.first_order_at(pixel_id=pixel.id)
        except LookupError:
            logger.info(
                "%s: skipped pixel #%d (%d of %d) without ad-hoc orders",
                label,
                pixel.id,
                index,
                len(grid.pixels),
            )
            continue

        # Start `train_horizon` weeks after the first `Order`
        first_day = first_order_at.date() + dt.timedelta(weeks=train_horizon)
        last_day = order_history.last_order_at(pixel_id=pixel.id).date()

        # The options can only make this time span shorter
        first_day = max(first_day, (from_day or dt.datetime.min).date())
        last_day = min(last_day, (to_day or dt.datetime.max).date())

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
