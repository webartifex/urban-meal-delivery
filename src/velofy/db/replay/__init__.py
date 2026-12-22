"""Provide the ORM models regarding the replay simulations.

Simulations model realistic and good behavior with random variables.
They do not model interactions with the app,
for example, when a `Courier` taps a button.

Both ad-hoc and scheduled orders are replayed.
The demand forecasts exclude the latter as they are known in advance,
but they keep the `Courier`s busy as well.

Distributions fitted from the historic data
must therefore exclude timestamps with known issues,
for example, the uncorrected ones
flagged by `Order.pickup_not_confirmed` or `Order.delivery_not_confirmed`.
"""

from velofy.db.replay.orders import ReplayedOrder
from velofy.db.replay.simulations import ReplaySimulation


__all__ = [
    "ReplaySimulation",
    "ReplayedOrder",
]
