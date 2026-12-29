"""Use number-line order in the `CHECK` on the directions.

Number-line order means that checks only use `<` and `<=`.
So, constants come first in lower bounds and last in upper bounds.

Revision "9a19f8bff1e2" rewrote all checks that way. The check on the
`.directions` came after it, with revision "268da5bf985e", and used `>=`.
"""

from alembic import op

from velofy import config as pkg_config


revision = "96e3440d5dce"
down_revision = "c5d8e1f7a402"


TABLE = "addresses_addresses"
CHECK = "ck_addresses_addresses_on_directions_have_a_start_and_an_end"

OLD_EXPRESSION = "json_array_length(directions) >= 2"
NEW_EXPRESSION = "2 <= json_array_length(directions)"


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{TABLE}"
        f" DROP CONSTRAINT {CHECK},"
        f" ADD CONSTRAINT {CHECK} CHECK ({NEW_EXPRESSION});",
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.execute(
        f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{TABLE}"
        f" DROP CONSTRAINT {CHECK},"
        f" ADD CONSTRAINT {CHECK} CHECK ({OLD_EXPRESSION});",
    )
