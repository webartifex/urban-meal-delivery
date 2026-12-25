"""Configure `sphinx`."""

import re
import typing as t

from sphinx import application

import velofy


project = velofy.__pkg_name__
author = velofy.__author__
project_copyright = f"2020-%Y, {author}"
version = release = velofy.__version__

# `|today|` is the current year, as used in the license
today_fmt = "%Y"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx_autodoc_typehints",
]

# Show `names` in the docstrings as code
default_role = "code"

# Keep the quotes in the docstrings as they are
smartquotes = False

# Show `Order` instead of `velofy.db.orders.Order`
add_module_names = False

# Document everything in a module in the order of the source code
autodoc_default_options = {
    "members": True,
    "undoc-members": True,
}
autodoc_member_order = "bysource"

# Some imports in `sqlalchemy` only work for type checkers
suppress_warnings = ["sphinx_autodoc_typehints.guarded_import"]

# These websites block automated requests
linkcheck_ignore = [
    r"https://www\.sciencedirect\.com/.*",
]


def hide_module_summaries(*args: t.Any) -> None:
    """Hide a module's docstring if it only has one line.

    The classes and functions below it say the same in more detail.
    """
    what, lines = args[1], args[-1]
    if what == "module" and len([line for line in lines if line]) == 1:
        lines.clear()


def separate_suffixes(*args: t.Any) -> None:
    """Make `sphinx` accept a suffix after a name, as in "`Order`s"."""
    lines = args[-1]
    lines[:] = [
        re.sub(
            r"(`[^`]+`)(\w?)",
            lambda match: rf"{match[1]}\ {match[2]}" if match[2] else match[1],
            line,
        )
        for line in lines
    ]


def setup(app: application.Sphinx) -> None:
    """Register the functions that `sphinx` calls for every docstring."""
    app.connect("autodoc-process-docstring", hide_module_summaries)
    app.connect("autodoc-process-docstring", separate_suffixes)
