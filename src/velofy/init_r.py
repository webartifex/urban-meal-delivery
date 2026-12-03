"""Initialize the R dependencies.

The purpose of this module is to import all the R packages that are installed
into a sub-folder (see `config.R_LIBS_PATH`) in the project's root directory.

The Jupyter notebook "research/00_r_dependencies.ipynb" can be used to install all
R dependencies on a Ubuntu/Debian based system.
"""

from rpy2.rinterface_lib import callbacks as r_callbacks
from rpy2.robjects import packages as r_packages


# R's console messages would clutter the output => Suppress them
# Source: https://stackoverflow.com/a/63220287
r_callbacks.consolewrite_print = lambda *_args, **_kwargs: None  # pragma: no cover
r_callbacks.consolewrite_warnerror = lambda *_args, **_kwargs: None  # pragma: no cover


# For clarity and convenience, re-raise the error that results from missing R
# dependencies with clearer instructions as to how to deal with it
try:
    r_packages.importr("forecast")
    r_packages.importr("zoo")

except r_packages.PackageNotInstalledError:  # pragma: no cover
    msg = 'See the "research/00_r_dependencies.ipynb" notebook!'
    raise r_packages.PackageNotInstalledError(msg) from None
