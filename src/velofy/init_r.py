"""Initialize the R dependencies.

Import the R packages that live in a project-local folder
(see `pkg_config.R_LIBS_PATH`).

The Jupyter notebook "research/00_r_dependencies.ipynb" can be used
to install all R dependencies on a Debian based system.
"""

from rpy2.rinterface_lib import callbacks as r_callbacks
from rpy2.robjects import packages as r_packages


# R's console messages would clutter the output => Suppress them
# See: https://stackoverflow.com/a/63220287
r_callbacks.consolewrite_print = lambda *_args, **_kwargs: None  # pragma: no cover
r_callbacks.consolewrite_warnerror = lambda *_args, **_kwargs: None  # pragma: no cover


# The original error does not say how to install the packages
# => Point to the notebook with instructions
try:
    r_packages.importr("forecast")
    r_packages.importr("zoo")

except r_packages.PackageNotInstalledError:  # pragma: no cover
    msg = 'See the "research/00_r_dependencies.ipynb" notebook!'
    raise r_packages.PackageNotInstalledError(msg) from None
