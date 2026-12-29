"""Rename the check on the train horizon.

Revision "8bfb928a31f8" renamed the column `training_horizon`
into `train_horizon`. The check on it kept the old name.
"""

from alembic import op

from velofy import config as pkg_config


revision = "54d68e10b428"
down_revision = "622112ca2654"


TABLE = "forecasts"
OLD_NAME = "ck_forecasts_on_training_horizon_must_be_positive"
NEW_NAME = "ck_forecasts_on_train_horizon_must_be_positive"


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
