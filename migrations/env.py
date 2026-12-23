"""Configure `alembic`'s migration environment."""

import os
from logging import config as log_config

import sqlalchemy as sa
from alembic import context

from velofy import config as pkg_config
from velofy import db


# Disable the "--sql" option, a.k.a., the "offline mode"
# See: https://alembic.sqlalchemy.org/en/latest/offline.html
if context.is_offline_mode():
    msg = 'the "--sql" option is not implemented in this project'
    raise NotImplementedError(msg)


# Set up the default Python logger from the alembic.ini file
# => Keep the package's loggers working when the test suite runs the migrations
log_config.fileConfig(
    context.config.config_file_name,
    disable_existing_loggers=False,
)


def include_object(obj, _name, type_, _reflected, _compare_to):
    """Only include the clean schema in "--autogenerate" migrations.

    `alembic` calls this hook for every object in the database and the ORM models.
    Returning `False` leaves an object out of the comparison.

    See:
        https://alembic.sqlalchemy.org/en/latest/api/runtime.html#alembic.runtime.environment.EnvironmentContext.configure.params.include_object
    """
    # `Column`s have no `.schema` => Filter their `Table`s instead
    if type_ == "table":
        return obj.schema == pkg_config.CLEAN_SCHEMA
    # The migrations add foreign keys into the original data as sanity checks
    # => The ORM models do not know them
    if type_ == "foreign_key_constraint":
        return obj.referred_table.schema == pkg_config.CLEAN_SCHEMA
    return True


# The migrations need only one `connection`
# => Without a pool, `.close()` closes it instead of keeping it open in the pool
engine = sa.create_engine(pkg_config.DATABASE_URI, poolclass=sa.pool.NullPool)

# Tests keep their own version table to not touch the real one
# => tests/conftest.py drops it after the test run
version_table_suffix = f"_{pkg_config.CLEAN_SCHEMA}" if os.getenv("TESTING") else ""

with engine.connect() as connection:
    context.configure(
        connection=connection,
        include_object=include_object,
        include_schemas=True,
        target_metadata=db.Base.metadata,
        version_table=f"{pkg_config.ALEMBIC_TABLE}{version_table_suffix}",
        version_table_schema=pkg_config.ALEMBIC_TABLE_SCHEMA,
    )

    with context.begin_transaction():
        context.run_migrations()
