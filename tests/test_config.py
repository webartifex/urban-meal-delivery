"""Test the package's configuration module."""

import warnings

import pytest

from velofy import configuration


envs = ["production", "testing"]


@pytest.mark.parametrize("env", envs)
def test_config_repr(env):
    """`Config`s have the text representation "<configuration>"."""
    config = configuration.make_config(env)

    assert str(config) == "<configuration>"


def test_invalid_config():
    """There are only 'production' and 'testing' configurations."""
    with pytest.raises(ValueError, match='"production" or "testing"'):
        configuration.make_config("invalid")


@pytest.mark.parametrize("env", envs)
def test_database_uri_set(env, monkeypatch):
    """Package does NOT emit warning if `DATABASE_URI` is set."""
    uri = "postgresql://user:password@localhost/db"
    monkeypatch.setattr(configuration.ProductionConfig, "DATABASE_URI", uri)
    monkeypatch.setattr(configuration.TestingConfig, "DATABASE_URI", uri)

    # `pytest-env` sets `TESTING`, which silences the warning in any case
    monkeypatch.delenv("TESTING", raising=False)

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        configuration.make_config(env)

    assert len(record) == 0


@pytest.mark.parametrize("env", envs)
def test_no_database_uri_set_with_testing_env_var(env, monkeypatch):
    """Package does NOT emit a warning without `DATABASE_URI` if `TESTING` is set."""
    monkeypatch.setattr(configuration.ProductionConfig, "DATABASE_URI", None)
    monkeypatch.setattr(configuration.TestingConfig, "DATABASE_URI", None)

    monkeypatch.setenv("TESTING", "true")

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        configuration.make_config(env)

    assert len(record) == 0


@pytest.mark.parametrize("env", envs)
def test_no_database_uri_set_without_testing_env_var(env, monkeypatch):
    """Package emits a warning without `DATABASE_URI` if `TESTING` is not set."""
    monkeypatch.setattr(configuration.ProductionConfig, "DATABASE_URI", None)
    monkeypatch.setattr(configuration.TestingConfig, "DATABASE_URI", None)

    monkeypatch.delenv("TESTING", raising=False)

    with pytest.warns(UserWarning, match="no `DATABASE_URI`"):
        configuration.make_config(env)


@pytest.mark.parametrize("value", ["true", "True", " TRUE ", "yes", "1"])
def test_testing_switched_on(value, monkeypatch):
    """The `TESTING` variable is on for "true", "yes", and "1"."""
    monkeypatch.setenv("TESTING", value)

    assert configuration.is_testing() is True


@pytest.mark.parametrize("value", ["false", "False", "FALSE", "no", "0", "", None])
def test_testing_switched_off(value, monkeypatch):
    """The `TESTING` variable is off for "false", "no", "0", or if empty or not set."""
    if value is None:
        monkeypatch.delenv("TESTING", raising=False)
    else:
        monkeypatch.setenv("TESTING", value)

    assert configuration.is_testing() is False


@pytest.mark.parametrize("value", ["on", "off", "ture", "2"])
def test_testing_with_an_unknown_value(value, monkeypatch):
    """A typo must not silently select the wrong configuration."""
    monkeypatch.setenv("TESTING", value)

    with pytest.raises(ValueError, match="`TESTING` must be"):
        configuration.is_testing()


def test_random_testing_schema():
    """CLEAN_SCHEMA is randomized if not set explicitly."""
    result = configuration.random_schema_name()

    assert isinstance(result, str)
    assert result.startswith("temp_")
    assert len(result) == 15
