"""Verify that the R packages are installed correctly."""

import pytest

from velofy import init_r


@pytest.mark.r
def test_r_packages_installed():
    """Load the R packages with `load_r_packages()`.

    Doing this raises a `PackageNotInstalledError` if the
    mentioned R packages are not importable.

    They come from the system (e.g., via `apt` in the Forgejo Actions CI)
    or are installed into the project's ".cache/r_libs" folder on first use.
    """
    init_r.load_r_packages()
