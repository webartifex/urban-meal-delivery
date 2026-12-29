"""Utils for the CLI scripts."""

import click


# The default help of `click` ends with a period, unlike the one of our options
help_option = click.help_option("--help", help="Show this message and exit")
