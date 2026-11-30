"""Fixture for testing the CLI scripts."""

import pytest
from click import testing as cli_testing


@pytest.fixture
def cli() -> cli_testing.CliRunner:
    """Initialize Click's CLI Test Runner."""
    return cli_testing.CliRunner()
