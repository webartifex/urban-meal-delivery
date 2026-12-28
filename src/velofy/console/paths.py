"""CLI script to fetch the bicycle paths from Google Maps."""

import click
import requests
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import db
from velofy.console import decorators


@click.command()
@click.option(
    "--yes",
    is_flag=True,
    help="Skip the confirmation prompt (e.g., for unattended runs)",
)
@decorators.help_option
def sync_paths(*, yes: bool) -> None:
    """Fetch bicycle paths from Google Maps.

    Each missing path needs one call to the Routes API,
    which may result in costs.

    Existing paths are kept, so an interrupted run can be continued.
    """
    paths = db.session.scalars(
        sa.select(db.GooglePath)
        .where(db.GooglePath.bicycle_distance.is_(None))
        .order_by(db.GooglePath.first_address_id, db.GooglePath.second_address_id),
    ).all()
    click.echo(f"{len(paths)} paths without data from Google Maps")

    if not paths:
        return

    if not yes:
        click.confirm(f"Make {len(paths)} calls to the Routes API?", abort=True)

    failures = []
    n_fetched = 0

    for path in paths:
        # A rollback expires the `path` => Keep its ids for the report
        ids = (path.first_address_id, path.second_address_id)

        try:
            # Commits each `path` on its own
            path.sync_with_google_maps()
        except (requests.RequestException, RuntimeError, sa_exc.IntegrityError) as exc:
            db.session.rollback()
            failures.append((ids, exc))

            # The quota is exceeded => All further calls would fail as well
            if (
                isinstance(exc, requests.HTTPError)
                and exc.response.status_code == requests.codes.too_many_requests
            ):
                # Google's response names the exceeded quota
                click.echo(exc.response.text, err=True)
                break
        else:
            n_fetched += 1

    click.echo(f"=> Fetched {n_fetched} paths")

    for (first_id, second_id), exc in failures:
        click.echo(f"Path from {first_id} to {second_id} failed: {exc}", err=True)

    if failures:
        msg = f"{len(failures)} paths failed"
        raise click.ClickException(msg)
