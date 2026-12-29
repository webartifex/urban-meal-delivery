"""CLI script to create pixel grids."""

import click
import sqlalchemy as sa

from velofy import config as pkg_config
from velofy import db
from velofy.console import decorators


@click.command()
@decorators.help_option
def gridify() -> None:
    """Create pixel grids for the cities.

    The pixels have side lengths of 707, 1000, and 1414 meters.
    Pixels without a pickup address are left out.

    Existing grids are kept, so the command can be run again.
    """
    cities = db.session.scalars(sa.select(db.City)).all()
    click.echo(f"{len(cities)} cities retrieved from the database")

    for city in cities:
        click.echo(f"\nCreating grids for {city.name}")

        grids = []
        existing = {grid.side_length: grid for grid in city.grids}

        for side_length in pkg_config.GRID_SIDE_LENGTHS:
            # A grid in the database is never created again or changed
            if side_length in existing:
                click.echo(
                    f"Grid with a side length of {side_length} meters exists already",
                )
                grids.append(existing[side_length])
                continue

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

        # Only pickup `Address`es are assigned to `Pixel`s
        # => Compare with them and not with all `Address`es in the `city`
        n_pickup_addresses = db.session.execute(
            sa.select(sa.func.count(sa.distinct(db.Order.pickup_address_id)))
            .join(db.Address, db.Address.id == db.Order.pickup_address_id)
            .where(db.Address.city == city),
        ).scalar_one()

        click.echo(
            f"=> Assigned {n_assigned} out of {n_pickup_addresses}"
            f" pickup addresses in {city.name}",
        )

    db.session.commit()
