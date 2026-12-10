"""CLI script to create pixel grids."""

import click
import sqlalchemy as sa

from velofy import config as pkg_config
from velofy import db
from velofy.console import decorators


@click.command()
@decorators.db_revision("e86290e7305e")
def gridify() -> None:  # pragma: no cover  note:b1f68d24
    """Create grids for all cities.

    This command creates grids with pixels of various
    side lengths (specified in `velofy.config`).

    Pixels are only generated if they contain at least one
    (pickup or delivery) address.

    All data are persisted to the database.
    """
    cities = db.session.scalars(sa.select(db.City)).all()
    click.echo(f"{len(cities)} cities retrieved from the database")

    for city in cities:
        click.echo(f"\nCreating grids for {city.name}")

        grids = []

        for side_length in pkg_config.GRID_SIDE_LENGTHS:
            click.echo(f"Creating grid with a side length of {side_length} meters")

            grid = db.Grid.gridify(city=city, side_length=side_length)
            db.session.add(grid)
            grids.append(grid)

            click.echo(f" -> created {len(grid.pixels)} pixels")

        # The number of assigned addresses is the same for all `side_length`s
        # => Counting them for the last grid suffices
        last_grid_id = grids[-1].id
        n_assigned = db.session.execute(
            sa.select(sa.func.count())
            .select_from(db.AddressPixelAssociation)
            .where(db.AddressPixelAssociation.grid_id == last_grid_id),
        ).scalar_one()
        click.echo(
            f"=> Assigned {n_assigned} out of {len(city.addresses)}"
            f" addresses in {city.name}",
        )

    db.session.commit()
