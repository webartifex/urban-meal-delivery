"""Use `<=` for the upper bounds of the path checks."""

from alembic import op

from velofy import config as pkg_config


revision = "6ed028fab13b"
down_revision = "1bf309d9e804"


# (table, constraint, new expression, old expression)
CHECKS = (
    (
        "addresses_addresses",
        "ck_addresses_addresses_on_realistic_air_distance",
        "0 <= air_distance AND air_distance <= 20000",
        "0 <= air_distance AND air_distance < 20000",
    ),
    (
        "addresses_addresses",
        "ck_addresses_addresses_on_realistic_bicycle_distance",
        "bicycle_distance <= 25000",
        "bicycle_distance < 25000",
    ),
)


def upgrade():
    """Upgrade to the next revision."""
    for table, name, new_expression, _ in CHECKS:
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" DROP CONSTRAINT {name},"
            f" ADD CONSTRAINT {name} CHECK ({new_expression});",
        )


def downgrade():
    """Downgrade to the previous revision."""
    for table, name, _, old_expression in reversed(CHECKS):
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" DROP CONSTRAINT {name},"
            f" ADD CONSTRAINT {name} CHECK ({old_expression});",
        )
