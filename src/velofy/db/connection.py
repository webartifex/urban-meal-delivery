"""Provide connection utils for the ORM layer.

The `session` object is used as a global within the `velofy` package,
like `db.session` in Flask-SQLAlchemy: It is a proxy to one session per thread.
The engine and the session are only created on first use;
so, importing the package does not require a database.
"""

import functools
import typing as t

import sqlalchemy as sa
from sqlalchemy import orm

from velofy import config as pkg_config


@functools.cache
def get_engine() -> sa.Engine:
    """The engine for the configured `DATABASE_URI`, created on first use."""
    return sa.create_engine(t.cast(str, pkg_config.DATABASE_URI))


# `scoped_session()` accepts any session factory but its stubs expect a `sessionmaker`
# => The lambda defers creating the engine to first use
session: orm.scoped_session[orm.Session] = orm.scoped_session(
    t.cast(
        "orm.sessionmaker[orm.Session]",
        lambda: orm.Session(bind=get_engine()),
    ),
)
