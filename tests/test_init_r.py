"""Verify that the R packages are installed correctly."""

import pytest

from velofy import init_r


@pytest.mark.r
def test_r_packages_installed():
    """Load the R packages with `load_r_packages()`.

    Doing this raises a `PackageNotInstalledError` if the
    mentioned R packages are not importable.

    They must be installed externally. That happens either
    in the "notebooks/00_r_dependencies.ipynb" notebook or
    in the Forgejo Actions CI.
    """
    init_r.load_r_packages()
