"""Utils for the CLI scripts."""

import collections.abc as cabc
import functools
import os
import sys
import typing as t

import click
from alembic.runtime import migration

import velofy
from velofy.db import connection


def current_db_revision() -> str | None:  # pragma: no cover
    """The `alembic` revision the database is at."""
    with connection.get_engine().connect() as conn:
        context = migration.MigrationContext.configure(
            conn,
            opts={
                "version_table": velofy.config.ALEMBIC_TABLE,
                "version_table_schema": velofy.config.ALEMBIC_TABLE_SCHEMA,
            },
        )
        return context.get_current_revision()


def db_revision(rev: str) -> cabc.Callable[..., cabc.Callable[..., t.Any]]:
    """A decorator ensuring the database is at a given revision.

    The data are transformed and analyzed in stages. For scientific reasons,
    a completed stage must not be repeated. So, the CLI command of a stage
    only runs at the revision the stage was carried out at and refuses
    to run once the database has moved on to a later revision.
    """

    def decorator(func: cabc.Callable[..., t.Any]) -> cabc.Callable[..., t.Any]:
        @functools.wraps(func)
        def ensure(*args: t.Any, **kwargs: t.Any) -> t.Any:
            """Do not execute the `func` if the revision does not match."""
            # Skip in tests as the database then either has no or the latest revision
            if not os.getenv("TESTING"):  # pragma: no cover
                current = current_db_revision()

                if current != rev:
                    click.echo(
                        click.style(
                            f"Database is at revision {current},"
                            f" but this stage requires {rev}",
                            fg="red",
                        ),
                    )
                    sys.exit(1)

            return func(*args, **kwargs)

        return ensure

    return decorator
