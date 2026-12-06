"""Provide the ORM models and a connection to the database.

Importing this sub-package registers all models with `Base`,
which `sqlalchemy` needs to resolve the relationships between them.
"""

from velofy.db.addresses import Address
from velofy.db.addresses_addresses import Path
from velofy.db.addresses_pixels import AddressPixelAssociation
from velofy.db.cities import City
from velofy.db.connection import session
from velofy.db.couriers import Courier
from velofy.db.customers import Customer
from velofy.db.forecasts import Forecast
from velofy.db.grids import Grid
from velofy.db.meta import Base
from velofy.db.orders import Order
from velofy.db.pixels import Pixel
from velofy.db.replay import ReplayedOrder
from velofy.db.replay import ReplaySimulation
from velofy.db.restaurants import Restaurant


__all__ = [
    "Address",
    "AddressPixelAssociation",
    "Base",
    "City",
    "Courier",
    "Customer",
    "Forecast",
    "Grid",
    "Order",
    "Path",
    "Pixel",
    "ReplaySimulation",
    "ReplayedOrder",
    "Restaurant",
    "session",
]
