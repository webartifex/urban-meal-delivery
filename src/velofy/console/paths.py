"""CLI script to fetch the bicycle paths from Google Maps."""

import click
import requests
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import db


@click.command()
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
def sync_paths(*, yes: bool) -> None:
    """Fetch the bicycle paths from Google Maps.

    Only `Path`s without data from Google Maps are fetched,
    with one call to the Routes API per `Path`, which may result in costs.

    Each `Path` is committed on its own
    => An interrupted run keeps the `Path`s fetched so far.

    Args:
        yes: skip the confirmation prompt (e.g., for unattended runs)

    Raises:
        click.ClickException: if fetching fails for any `Path`
    """
    paths = db.session.scalars(
        sa.select(db.Path)
        .where(db.Path.bicycle_distance.is_(None))
        .order_by(db.Path.first_address_id, db.Path.second_address_id),
    ).all()
    click.echo(f"{len(paths)} paths without data from Google Maps")

    if not paths:
        return

    if not yes:
        click.confirm(f"Make {len(paths)} calls to the Routes API?", abort=True)

    failures = []

    for path in paths:
        # A rollback expires the `path` => Keep its ids for the report
        ids = (path.first_address_id, path.second_address_id)

        try:
            path.sync_with_google_maps()
        except (requests.RequestException, RuntimeError, sa_exc.IntegrityError) as exc:
            db.session.rollback()
            failures.append((ids, exc))

    click.echo(f"=> Fetched {len(paths) - len(failures)} paths")

    for (first_id, second_id), exc in failures:
        click.echo(f"Path from {first_id} to {second_id} failed: {exc}", err=True)

    if failures:
        msg = f"{len(failures)} paths failed"
        raise click.ClickException(msg)
