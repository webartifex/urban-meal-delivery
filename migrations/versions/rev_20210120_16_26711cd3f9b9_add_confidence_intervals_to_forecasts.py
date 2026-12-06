"""Add confidence intervals to forecasts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as psql

from velofy import config as pkg_config


revision = "26711cd3f9b9"
down_revision = "e40623e10405"
branch_labels = None
depends_on = None


def upgrade():
    """Upgrade to the next revision."""
    op.alter_column(
        "forecasts",
        "method",
        new_column_name="model",
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.add_column(
        "forecasts",
        sa.Column("low80", psql.DOUBLE_PRECISION(), nullable=True),
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.add_column(
        "forecasts",
        sa.Column("high80", psql.DOUBLE_PRECISION(), nullable=True),
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.add_column(
        "forecasts",
        sa.Column("low95", psql.DOUBLE_PRECISION(), nullable=True),
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.add_column(
        "forecasts",
        sa.Column("high95", psql.DOUBLE_PRECISION(), nullable=True),
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_forecasts_on_ci_upper_and_lower_bounds"),
        "forecasts",
        """
        NOT (
            low80 IS NULL AND high80 IS NOT NULL
            OR
            low80 IS NOT NULL AND high80 IS NULL
            OR
            low95 IS NULL AND high95 IS NOT NULL
            OR
            low95 IS NOT NULL AND high95 IS NULL
        )
        """,
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.create_check_constraint(
        op.f("prediction_must_be_within_ci"),
        "forecasts",
        """
        NOT (
            prediction < low80
            OR
            prediction < low95
            OR
            prediction > high80
            OR
            prediction > high95
        )
        """,
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ci_upper_bound_greater_than_lower_bound"),
        "forecasts",
        """
        NOT (
            low80 > high80
            OR
            low95 > high95
        )
        """,
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ci95_must_be_wider_than_ci80"),
        "forecasts",
        """
        NOT (
            low80 < low95
            OR
            high80 > high95
        )
        """,
        schema=pkg_config.CLEAN_SCHEMA,
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.alter_column(
        "forecasts",
        "model",
        new_column_name="method",
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.drop_column(
        "forecasts",
        "low80",
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.drop_column(
        "forecasts",
        "high80",
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.drop_column(
        "forecasts",
        "low95",
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.drop_column(
        "forecasts",
        "high95",
        schema=pkg_config.CLEAN_SCHEMA,
    )
