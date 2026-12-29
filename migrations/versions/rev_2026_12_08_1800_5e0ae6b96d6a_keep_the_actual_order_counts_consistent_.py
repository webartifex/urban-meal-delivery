"""Keep the `.actual` order counts consistent across the models.

A model is a `.model` with its `.train_horizon`
=> The `.actual` order count of a forecast must not depend on it.

GiST needs the `btree_gist` extension for `=` on plain columns.
"""

from alembic import op

from velofy import config as pkg_config


revision = "5e0ae6b96d6a"
down_revision = "913eea208017"


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        """
        CREATE EXTENSION IF NOT EXISTS btree_gist;
        """,
    )
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.forecasts
        ADD CONSTRAINT ex_forecasts_on_actuals_agree_across_models
        EXCLUDE USING gist (
            pixel_id WITH =,
            start_at WITH =,
            time_step WITH =,
            actual WITH <>
        );
        """,
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.forecasts
        DROP CONSTRAINT ex_forecasts_on_actuals_agree_across_models;
        """,
    )

    # Other objects may use the extension => It stays
