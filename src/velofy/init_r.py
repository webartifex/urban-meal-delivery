"""Initialize the R dependencies.

Import the R packages that live in a project-local folder
(see `pkg_config.R_LIBS_PATH`) with `load_r_packages()`.

The Jupyter notebook "notebooks/00_r_dependencies.ipynb" can be used
to install all R dependencies on a Debian based system.
"""

import functools
import pathlib


R_PACKAGES = ("forecast", "zoo")


def _install_r_packages(names: list[str]) -> None:  # pragma: no cover
    """Install R packages from CRAN into the user's personal R library."""
    # Importing `rpy2.robjects` starts R and is heavy
    # => Only when a method runs
    from rpy2 import robjects
    from rpy2.robjects import packages as r_packages

    # R provides one personal library per user and R version
    path = robjects.r('Sys.getenv("R_LIBS_USER")')[0]
    library = pathlib.Path(path).expanduser()
    library.mkdir(parents=True, exist_ok=True)

    # R ignores the folder if it did not exist at startup
    # => Register it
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
    from rpy2.rinterface_lib import callbacks as r_callbacks
    from rpy2.robjects import packages as r_packages

    # R's console messages would clutter the output => Suppress them
    # See: https://stackoverflow.com/a/63220287
    r_callbacks.consolewrite_print = _silence
    r_callbacks.consolewrite_warnerror = _silence

    if missing := [name for name in R_PACKAGES if not r_packages.isinstalled(name)]:
        _install_r_packages(missing)  # pragma: no cover

    # The original error does not say how to install the packages
    # => Point to the notebook with instructions
    try:
        r_packages.importr("forecast")
        r_packages.importr("zoo")

    except r_packages.PackageNotInstalledError:  # pragma: no cover
        msg = 'see the "notebooks/00_r_dependencies.ipynb" notebook'
        raise r_packages.PackageNotInstalledError(msg) from None
