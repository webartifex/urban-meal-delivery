"""Verify that the R packages are installed correctly."""

import pytest

from velofy import init_r


@pytest.mark.r
def test_r_packages_installed():
    """Load the R packages with `load_r_packages()`.

    Doing this raises a `PackageNotInstalledError` if the
    mentioned R packages are not importable.

    They are installed into the project's ".cache/r_libs" folder on first use.
    """
    init_r.load_r_packages()


@pytest.mark.r
@pytest.mark.parametrize(["name", "version"], sorted(init_r.R_PACKAGES.items()))
def test_r_package_in_pinned_version(name, version):
    """The loaded R packages have the versions pinned in `R_PACKAGES`."""
    # Importing `rpy2.robjects` starts R => Only in tests marked with "r"
    from rpy2 import robjects

    init_r.load_r_packages()

    get_version = robjects.r("function(name) as.character(packageVersion(name))")
    result = get_version(name)[0]

    # R writes, e.g., "1.9-1" as "1.9.1"
    assert result == version.replace("-", ".")
