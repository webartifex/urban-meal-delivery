"""Store actuals with forecast.

Revision: #c2af85bada01 at 2021-01-29 11:13:15
Revises: #e86290e7305e
"""

import sqlalchemy as sa
from alembic import op

from velofy import config as pkg_config


revision = "c2af85bada01"
down_revision = "e86290e7305e"
branch_labels = None
depends_on = None


def upgrade():
    """Upgrade to revision c2af85bada01."""
    op.add_column(
        "forecasts",
        sa.Column("actual", sa.SmallInteger(), nullable=False),
        schema=pkg_config.CLEAN_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_forecasts_on_actuals_must_be_non_negative"),
        "forecasts",
        "actual >= 0",
        schema=pkg_config.CLEAN_SCHEMA,
    )


def downgrade():
    """Downgrade to revision e86290e7305e."""
    op.drop_column("forecasts", "actual", schema=pkg_config.CLEAN_SCHEMA)
