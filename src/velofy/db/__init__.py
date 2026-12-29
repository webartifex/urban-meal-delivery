"""Provide the ORM models and a connection to the database.

Importing this sub-package registers all models with `Base`,
which `sqlalchemy` needs to resolve the relationships between them.

All ORM models share one layout, in this order:

- `__tablename__`s
- Column definitions
- `__table_args__`
- Relationships
- `__repr__()`s
- Properties
- Methods

Section titles in the comments help navigate the `class`es.

The column definitions follow these rules:

- Every column is defined over several lines
- An empty line separates all columns (and all relationships)
- Columns without a topic come first, then groups titled `-- <Topic> --`

The `__table_args__` follow these rules:

- Groups come in the following order:

  + Primary key
  + Unique constraints
  + Exclusion constraints
  + Foreign keys
  + Check constraints
  + Indexes

- Within a group, the items follow the order of the columns, if possible
- Check constraints have descriptive short names
- Indexes have explicit names in the form of "ix_<table>_on_<column>"

Comments:

- Go above what they describe
- On a whole group, stand between its title and its first item,
  with empty lines around them
- An empty `#` line separates a group's comment from its first item's

Methods that several models have keep the same order:

- Properties: the domain ones first, `.map` last
- Methods: alternative constructors first (e.g., `from_*()`),
  `clear_map()` and `draw*()` last
"""

from velofy.db.addresses import Address
from velofy.db.addresses_addresses import GooglePath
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
    "GooglePath",
    "Grid",
    "Order",
    "Pixel",
    "ReplaySimulation",
    "ReplayedOrder",
    "Restaurant",
    "session",
]
