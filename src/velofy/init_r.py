"""Initialize the R dependencies.

`load_r_packages()` imports the R packages that the forecasting methods need,
in the versions pinned in `R_PACKAGES`.

R only looks for them in the project-local folder ".cache/r_libs".

If an R package is missing there or has another version,
all of them are installed again, from a copy of CRAN as of a fixed day.

R packages installed system-wide (e.g., via `apt`)
or in the personal R library of the user are never used.
Only the packages that are a part of R itself come from the system.
"""

import functools
import pathlib
import shutil
import types


# "forecast" brings along all the R packages it needs (e.g., "zoo")
R_PACKAGES = types.MappingProxyType(
    {
        "forecast": "9.1.0",
    },
)

# CRAN as of a fixed day, on which it had the versions in `R_PACKAGES`
# => This pins the versions of all the R packages they need as well
CRAN_SNAPSHOT = "https://packagemanager.posit.co/cran/2026-12-15"

# Relative to the project's root folder, from where all commands are run
R_LIBRARY = pathlib.Path(".cache/r_libs")


def _search_only_the_r_library() -> None:
    """Make R look for packages in the `R_LIBRARY` only.

    R always searches the folder with the packages that are a part of itself.
    """
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects

    # This drops the system-wide packages, the user's personal library,
    # and the folders in the `R_LIBS` environment variable
    robjects.r[".libPaths"](
        str(R_LIBRARY.resolve()),
        **{"include.site": False},
    )


def _is_pinned(name: str) -> bool:
    """Check if an R package is installed in its pinned version."""
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects

    # R compares the versions as it treats, e.g., "1.9-1" and "1.9.1" as equal
    is_pinned = robjects.r(
        "function(name, version) "
        "nzchar(system.file(package = name)) && packageVersion(name) == version",
    )

    return bool(is_pinned(name, R_PACKAGES[name])[0])


def _install_r_packages() -> None:  # pragma: no cover
    """Install the `R_PACKAGES` into an empty `R_LIBRARY`.

    Raises:
        RuntimeError: if the `CRAN_SNAPSHOT` has other versions
    """
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects
    from rpy2.robjects import packages as r_packages

    library = R_LIBRARY.resolve()

    # Start from scratch => No R package from another day's CRAN is left
    shutil.rmtree(library, ignore_errors=True)
    library.mkdir(parents=True)

    # R ignores a folder that does not exist
    # => Register it again
    _search_only_the_r_library()

    r_packages.importr("utils").install_packages(
        robjects.StrVector(list(R_PACKAGES)),
        lib=str(library),
        repos=CRAN_SNAPSHOT,
    )

    # Otherwise, every run would install the R packages again
    if not all(_is_pinned(name) for name in R_PACKAGES):
        msg = "the `CRAN_SNAPSHOT` does not have the versions in `R_PACKAGES`"
        raise RuntimeError(msg)


def _silence(*_args: object, **_kwargs: object) -> None:  # pragma: no cover
    """Swallow a message from R's console."""


@functools.cache  # because the packages are imported only once
def load_r_packages() -> None:
    """Import the R packages that the forecasting methods need.

    Raises:
        r_packages.PackageNotInstalledError: if an R package is not installed
    """
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2.rinterface_lib import callbacks as r_callbacks
    from rpy2.robjects import packages as r_packages

    # R's console messages would clutter the output => Suppress them
    # See: https://stackoverflow.com/a/63220287
    r_callbacks.consolewrite_print = _silence
    r_callbacks.consolewrite_warnerror = _silence

    _search_only_the_r_library()

    if not all(_is_pinned(name) for name in R_PACKAGES):
        _install_r_packages()  # pragma: no cover

    # The original error does not say how to install the packages
    # => Point to the documentation
    try:
        for name in R_PACKAGES:
            r_packages.importr(name)

    except r_packages.PackageNotInstalledError:  # pragma: no cover
        msg = 'see the "Prerequisites" in the documentation (docs/index.rst)'
        raise r_packages.PackageNotInstalledError(msg) from None
