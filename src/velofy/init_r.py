"""Initialize the R dependencies.

`load_r_packages()` imports the R packages that the forecasting methods need.

R only looks for them in two places:

- the project-local folder ".cache/r_libs"
- the system-level libraries (e.g., with packages installed via `apt`)

Missing R packages are installed from CRAN into the project-local folder.
The personal R library of the user is never used.
"""

import functools
import pathlib


R_PACKAGES = (
    "forecast",
    "zoo",
)

# Relative to the project's root folder, from where all commands are run
R_LIBRARY = pathlib.Path(".cache/r_libs")


def _install_r_packages(names: list[str]) -> None:  # pragma: no cover
    """Install R packages from CRAN into the project-local `R_LIBRARY`."""
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects
    from rpy2.robjects import packages as r_packages

    library = R_LIBRARY.resolve()
    library.mkdir(parents=True, exist_ok=True)

    # R ignores a folder that does not exist
    # => Register it again
    robjects.r[".libPaths"](str(library))

    r_packages.importr("utils").install_packages(
        robjects.StrVector(names),
        lib=str(library),
        repos="https://cloud.r-project.org",
    )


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
    from rpy2 import robjects
    from rpy2.rinterface_lib import callbacks as r_callbacks
    from rpy2.robjects import packages as r_packages

    # R's console messages would clutter the output => Suppress them
    # See: https://stackoverflow.com/a/63220287
    r_callbacks.consolewrite_print = _silence
    r_callbacks.consolewrite_warnerror = _silence

    # R then searches the `R_LIBRARY` and the system-level libraries
    # => This drops the user's personal library and the folders in `R_LIBS`
    robjects.r[".libPaths"](str(R_LIBRARY.resolve()))

    if missing := [name for name in R_PACKAGES if not r_packages.isinstalled(name)]:
        _install_r_packages(missing)  # pragma: no cover

    # The original error does not say how to install the packages
    # => Point to the notebook with instructions
    try:
        for name in R_PACKAGES:
            r_packages.importr(name)

    except r_packages.PackageNotInstalledError:  # pragma: no cover
        msg = 'see the "notebooks/00_r_dependencies.ipynb" notebook'
        raise r_packages.PackageNotInstalledError(msg) from None
