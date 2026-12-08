"""Rename the checks on `n_x` and `n_y`."""

from alembic import op

from velofy import config as pkg_config


revision = "1bf309d9e804"
down_revision = "e5b4b207f490"


# (table, old name, new name)
RENAMES = [
    (
        "pixels",
        "ck_pixels_on_n_x_is_positive",
        "ck_pixels_on_n_x_is_non_negative",
    ),
    (
        "pixels",
        "ck_pixels_on_n_y_is_positive",
        "ck_pixels_on_n_y_is_non_negative",
    ),
]


def upgrade():
    """Upgrade to the next revision."""
    for table, old_name, new_name in RENAMES:
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" RENAME CONSTRAINT {old_name} TO {new_name};",
        )


def downgrade():
    """Downgrade to the previous revision."""
    for table, old_name, new_name in reversed(RENAMES):
        op.execute(
            f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
            f" RENAME CONSTRAINT {new_name} TO {old_name};",
        )
