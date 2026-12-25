"""The entry point for all CLI scripts in the project."""

import logging

import click

import velofy
from velofy.console import decorators


def show_version(
    ctx: click.Context,
    _param: click.Parameter,
    # `click` passes all arguments to callbacks positionally
    value: bool,  # noqa: FBT001
) -> None:
    """Show the package's version."""
    # Without "--version" or "-V" or during shell completion (= `resilient_parsing`),
    # continue with the command
    if not value or ctx.resilient_parsing:
        return

    # Colors make the package name and the version stand out
    pkg_name = click.style(velofy.__pkg_name__, fg="green")
    version = click.style(velofy.__version__, fg="blue")
    # Include a warning for development versions
    warning = (
        click.style(" (development)", fg="red") if ".dev" in velofy.__version__ else ""
    )
    click.echo(f"{pkg_name}, version {version}{warning}")
    ctx.exit()


@click.group()
@click.option(
    "--version",
    "-V",
    is_flag=True,
    callback=show_version,
    is_eager=True,
    expose_value=False,
    help="Show the version and exit",
)
@decorators.help_option
def entry_point() -> None:
    """The velofy research project."""
    # Other packages only log warnings and errors
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger(velofy.__pkg_name__).setLevel(logging.INFO)
