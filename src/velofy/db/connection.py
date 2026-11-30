"""Provide connection utils for the ORM layer.

This module defines a fully configured `session` object
to be used as a global within the `velofy` package.

If a database is not guaranteed to be available, it is set to `None`.
That is the case on the CI server.
"""

import os
from typing import cast

import sqlalchemy as sa
from sqlalchemy import orm

import velofy


if os.getenv("TESTING"):
    # Placeholder that the test fixtures replace
    session: orm.Session = None  # type: ignore[assignment]

else:  # pragma: no cover
    engine = sa.create_engine(cast(str, velofy.config.DATABASE_URI))
    session = orm.Session(bind=engine)
