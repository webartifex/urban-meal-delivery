"""Integration test for the `velofy.console.gridify` module."""

import pytest
import sqlalchemy as sa

import velofy
from velofy import db
from velofy.console import gridify


@pytest.mark.db
def test_two_pixels_with_two_addresses(
    cli,
    db_session,
    monkeypatch,
    city,
    make_address,
    make_restaurant,
    make_order,
):
    """Two `Address`es in distinct `Pixel`s.

    This is roughly the same test case as
    `tests.db.test_grids.test_two_pixels_with_two_addresses`.
    The difference is that the result is written to the database.
    """
    # Two `Address`es in distinct `Pixel`s: one in the lower-left `Pixel`, ...
    address1 = make_address(latitude=48.8357377, longitude=2.2517412)
    # ... and another one in the upper-right one
    address2 = make_address(latitude=48.8898312, longitude=2.4357622)

    # `Restaurant`s with one `Order` each make the `Address`es pickup addresses
    restaurant1 = make_restaurant(address=address1)
    restaurant2 = make_restaurant(address=address2)
    order1 = make_order(restaurant=restaurant1)
    order2 = make_order(restaurant=restaurant2)

    db_session.add(order1)
    db_session.add(order2)
    db_session.commit()

    side_length = max(city.total_x // 2, city.total_y // 2) + 1

    # Hack the configuration regarding the grids to be created
    monkeypatch.setattr(velofy.config, "GRID_SIDE_LENGTHS", (side_length,))

    # The `gridify` stage is locked to the revision it was carried out at
    monkeypatch.setattr(
        gridify.decorators,
        "current_db_revision",
        lambda: "c5d8e1f7a402",
    )

    result = cli.invoke(gridify.gridify)

    assert result.exit_code == 0

    assert db_session.scalar(sa.select(sa.func.count()).select_from(db.Grid)) == 1
    assert db_session.scalar(sa.select(sa.func.count()).select_from(db.Pixel)) == 2


@pytest.mark.db
def test_existing_grids_are_kept(cli, db_session, monkeypatch, city):
    """A second run keeps the `Grid`s of the first one and adds none."""
    db_session.add(city)
    db_session.commit()

    monkeypatch.setattr(velofy.config, "GRID_SIDE_LENGTHS", (1000,))

    # The `gridify` stage is locked to the revision it was carried out at
    monkeypatch.setattr(
        gridify.decorators,
        "current_db_revision",
        lambda: "c5d8e1f7a402",
    )

    first = cli.invoke(gridify.gridify)
    second = cli.invoke(gridify.gridify)

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert "exists already" in second.output

    assert db_session.scalar(sa.select(sa.func.count()).select_from(db.Grid)) == 1
