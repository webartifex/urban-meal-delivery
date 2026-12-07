"""Configure `alembic`'s migration environment."""

import os
from logging import config as log_config

import sqlalchemy as sa
from alembic import context

from velofy import config as pkg_config
from velofy import db


# Disable the --sql option, a.k.a., the "offline mode"
if context.is_offline_mode():
    msg = 'the "--sql" option is not implemented in this project'
    raise NotImplementedError(msg)


# Set up the default Python logger from the alembic.ini file
log_config.fileConfig(context.config.config_file_name)


def include_object(obj, _name, type_, _reflected, _compare_to):
    """Only include the clean schema in "--autogenerate" migrations."""
    # `Column`s have no `.schema` => Filter their `Table`s instead
    return not (type_ == "table" and obj.schema != pkg_config.CLEAN_SCHEMA)


# Without a `pool`, the `connection` really closes after the migrations
engine = sa.create_engine(pkg_config.DATABASE_URI, poolclass=sa.pool.NullPool)

# Tests keep their own version table to not touch the real one
# => tests/conftest.py drops it after the test run
version_table_suffix = f"_{pkg_config.CLEAN_SCHEMA}" if os.getenv("TESTING") else ""

with engine.connect() as connection:
    context.configure(
        connection=connection,
        include_object=include_object,
        target_metadata=db.Base.metadata,
        version_table=f"{pkg_config.ALEMBIC_TABLE}{version_table_suffix}",
        version_table_schema=pkg_config.ALEMBIC_TABLE_SCHEMA,
    )

    with context.begin_transaction():
        context.run_migrations()
