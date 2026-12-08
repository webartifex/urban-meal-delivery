"""Utilities for sizing the markers on the maps."""

# `(min_orders, radius)` pairs in descending order

# For counts of all orders at an address
RADII_FOR_MANY_ORDERS = ((1000, 20), (500, 15), (100, 10), (10, 5))

# For counts of the orders of one customer or restaurant
RADII_FOR_FEW_ORDERS = ((25, 20), (10, 15), (5, 10), (2, 5))


def scale_radius(n_orders: int, radii: tuple[tuple[int, int], ...]) -> int:
    """The radius of a marker on a map showing `n_orders`.

    Args:
        n_orders: the number of orders the marker shows
        radii: `(min_orders, radius)` pairs in descending order

    Returns:
        radius: of the first pair with `min_orders <= n_orders`, or else 1
    """
    for min_orders, radius in radii:
        if min_orders <= n_orders:
            return radius
    return 1
