"""Add the houses of the addresses.

The official French register of addresses, the "Base Adresse Nationale",
has an ID and a location for each house.

"notebooks/11_locations_of_the_houses.ipynb" fills in the new columns.
They stay empty for the addresses that are not in the register.
"""

from alembic import op

from velofy import config as pkg_config


revision = "b3f0a9d2c617"
down_revision = "7929a8438fb7"


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.addresses

        ADD COLUMN house_id VARCHAR(50),
        ADD COLUMN house_latitude DOUBLE PRECISION,
        ADD COLUMN house_longitude DOUBLE PRECISION,

        ADD CONSTRAINT ck_addresses_on_house_data_are_complete
        CHECK (
            num_nulls(house_id, house_latitude, house_longitude)
            IN (0, 3)
        ),

        ADD CONSTRAINT ck_addresses_on_house_latitude_between_90_degrees
        CHECK (
            -90 <= house_latitude
            AND
            house_latitude <= 90
        ),

        ADD CONSTRAINT ck_addresses_on_house_longitude_between_180_degrees
        CHECK (
            -180 <= house_longitude
            AND
            house_longitude <= 180
        );
        """,
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.execute(
        f"""
        ALTER TABLE {pkg_config.CLEAN_SCHEMA}.addresses

        DROP CONSTRAINT ck_addresses_on_house_data_are_complete,
        DROP CONSTRAINT ck_addresses_on_house_latitude_between_90_degrees,
        DROP CONSTRAINT ck_addresses_on_house_longitude_between_180_degrees,

        DROP COLUMN house_id,
        DROP COLUMN house_latitude,
        DROP COLUMN house_longitude;
        """,
    )
