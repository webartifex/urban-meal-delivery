"""Provide package-wide configuration.

This module provides utils to create new `Config`s
on the fly, mainly for testing and migrating.

Within this package, use the `config` proxy at the package's top level
to access the current configuration.
"""

import datetime as dt
import os
import random
import string
import warnings

import dotenv


# Variables already set in the environment take precedence
# => The ".env" file only fills in the missing ones
dotenv.load_dotenv()


def random_schema_name() -> str:
    """Generate a random PostgreSQL schema name for testing."""
    letters = (random.choice(string.ascii_lowercase) for _ in range(10))  # noqa: S311
    name = "".join(letters)
    return f"temp_{name}"


def is_testing() -> bool:
    """Check if the `TESTING` environment variable is switched on.

    Returns:
        testing: `True` for "true", "yes", or "1";
            `False` for "false", "no", "0", or if not set

    Raises:
        ValueError: if `TESTING` has another value
    """
    value = os.getenv("TESTING", "").strip().lower()

    if value in {"1", "true", "yes"}:
        return True

    if value in {"0", "false", "no", ""}:
        return False

    msg = '`TESTING` must be either "true" or "false"'
    raise ValueError(msg)


class Config:
    """Configuration that applies in all situations."""

    # Application-specific settings
    # -----------------------------

    # Date after which the real-life data is discarded
    CUTOFF_DAY = dt.datetime(2017, 2, 1)

    # A scheduled pre-order made within this
    # time horizon counts as an ad-hoc order
    # => Some `CHECK`s use this limit, so a change needs a migration
    QUASI_AD_HOC_LIMIT = dt.timedelta(minutes=30)

    # Target cities of the analyses
    CITIES = ("Bordeaux", "Lyon", "Paris")

    # Ten full weeks with a stable demand in all cities, used for the simulations
    # => See "notebooks/13_study_period.ipynb" for the reasons
    STUDY_START = dt.date(2016, 9, 26)
    STUDY_END = dt.date(2016, 12, 4)

    # Operating hours of the platform
    # => `CHECK` constraints in the database enforce them as well;
    #    so, a change needs a migration (see `nox -s verify-db-objects`)
    SERVICE_START = 11
    SERVICE_END = 23

    # Side lengths of the pixel grids in meters
    # => They are the basis for the aggregated demand forecasts
    GRID_SIDE_LENGTHS = (707, 1000, 1414)

    # Time steps in minutes used to aggregate the
    # individual orders into time series
    # => Our study and the simulations only use 60-minute time steps
    TIME_STEPS = (15, 30, 60)

    # Minutes by which the first time step of a day starts after `SERVICE_START`
    # => An offset must be shorter than a time step
    OFFSETS = (0, 15, 30, 45)

    # Training horizons in full weeks for the forecasting models
    # => 7 and 8 weeks performed best according to our study
    TRAIN_HORIZONS = (3, 4, 5, 6, 7, 8)

    # Average daily demand below which our study
    # speaks of a pixel with "no demand"
    NO_DEMAND_LIMIT = 2.5

    # Colors for the visualizations in `folium`
    RESTAURANT_COLOR = "red"
    CUSTOMER_COLOR = "blue"
    NEUTRAL_COLOR = "black"
    HIGHLIGHT_COLOR = "#d70f64"

    # Implementation-specific settings
    # --------------------------------

    DATABASE_URI = os.getenv("DATABASE_URI", "")
    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")

    # The folder with the street maps and the networks for the routing
    OSRM_PATH = os.getenv("OSRM_PATH", "")

    # The PostgreSQL schema that holds the tables with the original data
    ORIGINAL_SCHEMA = os.getenv("ORIGINAL_SCHEMA") or "public"

    # The PostgreSQL schema that holds the tables with the cleaned data
    CLEAN_SCHEMA = os.getenv("CLEAN_SCHEMA") or "clean"

    # The PostgreSQL schema that holds the tables mapping the original data
    # to the cleaned data, which the data cleaning notebooks create
    # => The tables in this schema mainly show
    #    how the original data were deduplicated
    INTERIM_SCHEMA = os.getenv("INTERIM_SCHEMA") or "interim"

    ALEMBIC_TABLE = "alembic_version"
    ALEMBIC_TABLE_SCHEMA = "public"

    def __repr__(self) -> str:
        return "<configuration>"


class ProductionConfig(Config):
    """Configuration for the real dataset."""

    TESTING = False


class TestingConfig(Config):
    """Configuration for the test suite."""

    TESTING = True

    DATABASE_URI = os.getenv("DATABASE_URI_TESTING") or Config.DATABASE_URI

    # Tests must never call Google Maps with the real key
    # => A dummy, as the tests patch out all requests anyway
    GOOGLE_MAPS_API_KEY = "AIza-dummy-key-for-testing"

    # Fall back to a random schema per test run
    # => Test runs cannot collide in a shared database
    CLEAN_SCHEMA = os.getenv("CLEAN_SCHEMA_TESTING") or random_schema_name()


def make_config(env: str = "production") -> Config:
    """Create a new `Config`.

    Args:
        env: either "production" or "testing"

    Returns:
        config: a namespace with all configurations

    Raises:
        ValueError: if `env` is not as specified
    """
    configs = {
        "production": ProductionConfig,
        "testing": TestingConfig,
    }

    try:
        config = configs[env.strip().lower()]()
    except KeyError:
        msg = 'must be either "production" or "testing"'
        raise ValueError(msg) from None

    # `pytest` sets `TESTING` and fails all "db" tests without a database anyway
    # => Warn only outside `pytest`
    if not config.DATABASE_URI and not is_testing():
        warnings.warn(
            "bad configuration: no `DATABASE_URI` set in the environment",
            stacklevel=2,
        )

    return config


config = make_config("testing" if is_testing() else "production")
