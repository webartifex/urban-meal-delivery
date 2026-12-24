"""Utils for the CLI scripts."""

import collections.abc as cabc
import functools

import click
from alembic.runtime import migration

import velofy
from velofy.db import connection


# The default help of `click` ends with a period, unlike the one of our options
help_option = click.help_option("--help", help="Show this message and exit")


def current_db_revision() -> str | None:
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


def db_revision[**P, R](
    rev: str,
) -> cabc.Callable[[cabc.Callable[P, R]], cabc.Callable[P, R]]:
    """A decorator ensuring the database is at a given revision.

    The data are transformed and analyzed in stages. For scientific reasons,
    a completed stage must not be repeated. So, the CLI command of a stage
    only runs at the revision the stage was carried out at and refuses
    to run once the database has moved on to a later revision.
    """

    def decorator(func: cabc.Callable[P, R]) -> cabc.Callable[P, R]:
        @functools.wraps(func)
        def ensure(*args: P.args, **kwargs: P.kwargs) -> R:
            """Do not execute the `func` if the revision does not match."""
            current = current_db_revision()

            if current != rev:
                msg = (
                    f"database is at revision {current}, but this stage requires {rev}"
                )
                raise click.ClickException(msg)

            return func(*args, **kwargs)

        return ensure

    return decorator
