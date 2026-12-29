"""Provide the ORM's declarative base."""

import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config


# The first and the last hour of a day in which the platform takes orders
# => For the `CHECK` constraints on the operating hours
FIRST_HOUR = pkg_config.SERVICE_START
LAST_HOUR = pkg_config.SERVICE_END - 1


class Base(orm.DeclarativeBase):
    """The declarative base of all ORM models."""

    metadata = sa.MetaData(
        # The models map the cleaned data, not the original data
        schema=pkg_config.CLEAN_SCHEMA,
        # Deterministic constraint names => Migrations can refer to them
        # See: https://docs.sqlalchemy.org/en/stable/core/constraints.html#constraint-naming-conventions  # noqa: E501
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_to_%(referred_table_name)s_via_%(column_0_N_name)s",  # noqa: E501
            "uq": "uq_%(table_name)s_on_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_on_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_on_%(constraint_name)s",
            # PostgreSQL-only => No short key like the others
            psql.ExcludeConstraint: "ex_%(table_name)s_on_%(constraint_name)s",
        },
    )
