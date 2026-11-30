"""Provide connection utils for the ORM layer.

This module defines fully configured `engine`, `connection`, and `session`
objects to be used as globals within the `velofy` package.

If a database is not guaranteed to be available, they are set to `None`.
That is the case on the CI server.
"""

import os
from typing import cast

import sqlalchemy as sa
from sqlalchemy import engine as engine_mod
from sqlalchemy import orm

import velofy


if os.getenv("TESTING"):
    # Placeholders that the test fixtures replace
    engine: engine_mod.Engine = None  # type: ignore[assignment]
    connection: engine_mod.Connection = None  # type: ignore[assignment]
    session: orm.Session = None  # type: ignore[assignment]

else:  # pragma: no cover
    engine = sa.create_engine(cast(str, velofy.config.DATABASE_URI))
    connection = engine.connect()
    session = orm.sessionmaker(bind=connection)()
