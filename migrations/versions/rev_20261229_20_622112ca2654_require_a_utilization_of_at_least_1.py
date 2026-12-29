"""Require a utilization of at least `1`.

All orders have a `utilization` from 1 to 100.
The `CHECK`s allowed a `0` as well, which does not occur.
"""

from alembic import op

from velofy import config as pkg_config


revision = "622112ca2654"
down_revision = "96e3440d5dce"


# The same check exists on both tables
TABLES = ("orders", "replayed_orders")


OLD_NAME = "utilization_from_0_to_100"
OLD_EXPRESSION = "0 <= utilization AND utilization <= 100"

NEW_NAME = "utilization_from_1_to_100"
NEW_EXPRESSION = "1 <= utilization AND utilization <= 100"


def upgrade():
    """Upgrade to the next revision."""
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" DROP CONSTRAINT ck_{table}_on_{OLD_NAME},"
            f" ADD CONSTRAINT ck_{table}_on_{NEW_NAME} CHECK ({NEW_EXPRESSION});",
        )


def downgrade():
    """Downgrade to the previous revision."""
    for table in reversed(TABLES):
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" DROP CONSTRAINT ck_{table}_on_{NEW_NAME},"
            f" ADD CONSTRAINT ck_{table}_on_{OLD_NAME} CHECK ({OLD_EXPRESSION});",
        )
