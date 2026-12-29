"""Fetch paths from the Routes API.

The Routes API replaces the Directions API (Legacy).
Its polylines are denser than the steps from the old API
=> The old data are cleared and must be fetched again.

The data from Google Maps are either all there or all missing,
including when they were fetched.
"""

from alembic import op

from velofy import config as pkg_config


revision = "268da5bf985e"
down_revision = "5e0ae6b96d6a"


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        ADD COLUMN fetched_at TIMESTAMP;
        """,
    )
    op.execute(
        f"""
        UPDATE {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        SET
            bicycle_distance = NULL,
            bicycle_duration = NULL,
            directions = NULL;
        """,
    )
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        ADD CONSTRAINT ck_addresses_addresses_on_google_data_are_complete
        CHECK (
            num_nulls(bicycle_distance, bicycle_duration, directions, fetched_at)
            IN (0, 4)
        ),
        ADD CONSTRAINT ck_addresses_addresses_on_directions_have_a_start_and_an_end
        CHECK (json_array_length(directions) >= 2);
        """,
    )


def downgrade():
    """Downgrade to the previous revision."""
    # The old schema accepts the new data => They stay
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        DROP CONSTRAINT ck_addresses_addresses_on_directions_have_a_start_and_an_end,
        DROP CONSTRAINT ck_addresses_addresses_on_google_data_are_complete,
        DROP COLUMN fetched_at;
        """,
    )
