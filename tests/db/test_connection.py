"""Test the connection utils in `velofy.db.connection`."""

import functools

import pytest
import sqlalchemy as sa

from velofy import config as pkg_config
from velofy.db import connection


@pytest.fixture
def _made_up_database(monkeypatch):
    """Use a made-up `DATABASE_URI` and a fresh cache in `get_engine()`.

    The tests here only build an `Engine` and never connect.
    So, they must not depend on a database set in the environment.
    """
    monkeypatch.setattr(
        pkg_config,
        "DATABASE_URI",
        "postgresql://user:password@localhost/db",
    )

    # `get_engine()` caches its engine for the whole test run
    # => Without a fresh cache, an `Engine` built by an earlier test
    #    would hide the made-up `DATABASE_URI`, and the made-up `Engine`
    #    would stay in the cache for the tests that follow
    monkeypatch.setattr(
        connection,
        "get_engine",
        functools.cache(connection.get_engine.__wrapped__),
    )


@pytest.mark.usefixtures("_made_up_database")
def test_engine_uses_the_configured_database():
    """`get_engine()` connects to the `DATABASE_URI`."""
    result = connection.get_engine()

    assert result.url == sa.make_url(pkg_config.DATABASE_URI)


@pytest.mark.usefixtures("_made_up_database")
def test_session_is_bound_to_the_engine():
    """The `session` proxy creates sessions bound to `get_engine()`."""
    session = connection.session()

    try:
        assert session.get_bind() is connection.get_engine()
    finally:
        connection.session.remove()
