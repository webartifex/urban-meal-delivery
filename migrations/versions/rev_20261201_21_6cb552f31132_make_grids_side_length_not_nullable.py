"""Make `grids.side_length` not nullable."""

import sqlalchemy as sa
from alembic import op

from velofy import config as pkg_config


revision = "6cb552f31132"
down_revision = "81aa304d7a6e"
branch_labels = None
depends_on = None


def upgrade():
    """Upgrade to the next revision."""
    op.alter_column(
        "grids",
        "side_length",
        existing_type=sa.SmallInteger(),
        nullable=False,
        schema=pkg_config.CLEAN_SCHEMA,
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.alter_column(
        "grids",
        "side_length",
        existing_type=sa.SmallInteger(),
        nullable=True,
        schema=pkg_config.CLEAN_SCHEMA,
    )
