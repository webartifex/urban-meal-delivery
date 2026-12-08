"""Test the utilities for sizing the markers on the maps."""

import pytest

from velofy.db import utils


@pytest.mark.parametrize(
    ["n_orders", "radius"],
    [
        (0, 1),
        (9, 1),
        (10, 5),
        (99, 5),
        (100, 10),
        (499, 10),
        (500, 15),
        (999, 15),
        (1000, 20),
    ],
)
def test_radii_for_many_orders(n_orders, radius):
    """The radius grows with the `n_orders` at an address."""
    result = utils.scale_radius(n_orders, utils.RADII_FOR_MANY_ORDERS)

    assert result == radius


@pytest.mark.parametrize(
    ["n_orders", "radius"],
    [(0, 1), (1, 1), (2, 5), (4, 5), (5, 10), (9, 10), (10, 15), (24, 15), (25, 20)],
)
def test_radii_for_few_orders(n_orders, radius):
    """The radius grows with the `n_orders` of one customer or restaurant."""
    result = utils.scale_radius(n_orders, utils.RADII_FOR_FEW_ORDERS)

    assert result == radius
