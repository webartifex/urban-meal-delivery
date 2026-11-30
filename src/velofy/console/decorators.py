"""Utils for the CLI scripts."""

import collections.abc as cabc
import functools
import os
import subprocess  # noqa:S404
import sys
import typing as t

import click


def db_revision(rev: str) -> cabc.Callable[..., cabc.Callable[..., t.Any]]:
    """A decorator ensuring the database is at a given revision."""

    def decorator(func: cabc.Callable[..., t.Any]) -> cabc.Callable[..., t.Any]:
        @functools.wraps(func)
        def ensure(*args: t.Any, **kwargs: t.Any) -> t.Any:
            """Do not execute the `func` if the revision does not match."""
            # Skip in tests as the database then either has no or the latest revision
            if not os.getenv("TESTING"):  # pragma: no cover
                result = subprocess.run(  # noqa:S603,S607
                    ["alembic", "current"],  # noqa:S607
                    capture_output=True,
                    check=False,
                    encoding="utf8",
                )

                if not result.stdout.startswith(rev):
                    click.echo(
                        click.style(f"Database is not at revision {rev}", fg="red"),
                    )
                    sys.exit(1)

            return func(*args, **kwargs)

        return ensure

    return decorator
