"""Rename the check on the capacity of the couriers.

The check allows a capacity of exactly 200 liters
=> Its name no longer claims "under".
"""

from alembic import op

from velofy import config as pkg_config


revision = "050a1394d409"
down_revision = "54d68e10b428"


TABLE = "couriers"
OLD_NAME = "ck_couriers_on_capacity_under_200_liters"
NEW_NAME = "ck_couriers_on_capacity_up_to_200_liters"


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{TABLE}"
        f" RENAME CONSTRAINT {OLD_NAME} TO {NEW_NAME};",
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.execute(
        f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{TABLE}"
        f" RENAME CONSTRAINT {NEW_NAME} TO {OLD_NAME};",
    )
