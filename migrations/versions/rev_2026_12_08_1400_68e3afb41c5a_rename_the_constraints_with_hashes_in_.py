"""Rename the constraints with hashes in their names.

PostgreSQL allows only 63 characters in names.
`sqlalchemy` shortens longer ones and appends a hash of the full name.
The new names fit.

Also, the `CHECK`s in "orders" follow their counterparts in "replayed_orders".
"""

from alembic import op

from velofy import config as pkg_config


revision = "68e3afb41c5a"
down_revision = "9a19f8bff1e2"


RENAMES = (  # (table, old_name, new_name)
    (
        "addresses_addresses",
        "fk_addresses_addresses_to_addresses_via_first_address_i_fcae",
        "fk_addresses_addresses_to_addresses_via_first_address",
    ),
    (
        "addresses_addresses",
        "fk_addresses_addresses_to_addresses_via_second_address__412c",
        "fk_addresses_addresses_to_addresses_via_second_address",
    ),
    (
        "orders",
        "ck_orders_on_estimated_prep_buffer_between_0_and_900",
        "ck_orders_on_estimated_prep_buffer_from_0_to_900",
    ),
    (
        "orders",
        "ck_orders_on_estimated_prep_buffer_must_be_whole_minutes",
        "ck_orders_on_estimated_prep_buffer_in_whole_minutes",
    ),
    (
        "orders",
        "ck_orders_on_estimated_prep_duration_between_0_and_2700",
        "ck_orders_on_estimated_prep_duration_from_0_to_2700",
    ),
    (
        "orders",
        "ck_orders_on_estimated_prep_duration_must_be_whole_minutes",
        "ck_orders_on_estimated_prep_duration_in_whole_minutes",
    ),
    (
        "orders",
        "ck_orders_on_scheduled_orders_must_be_at_quarters_of_an_hour",
        "ck_orders_on_scheduled_orders_at_quarters_of_an_hour",
    ),
    (
        "orders",
        "ck_orders_on_utilization_between_0_and_100",
        "ck_orders_on_utilization_from_0_to_100",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_cancellations_may_only_occur_befo_e482",
        "ck_replayed_orders_on_cancellations_only_before_pickup",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_estimated_prep_duration_between_0_d15f",
        "ck_replayed_orders_on_estimated_prep_duration_from_0_to_3600",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_estimated_prep_duration_must_be_w_7021",
        "ck_replayed_orders_on_estimated_prep_duration_in_whole_minutes",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_orders_must_be_either_cancelled_o_360b",
        "ck_replayed_orders_on_cancelled_or_fully_simulated",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_scheduled_orders_must_be_at_quart_c770",
        "ck_replayed_orders_on_scheduled_orders_at_quarters_of_an_hour",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_utilization_between_0_and_100",
        "ck_replayed_orders_on_utilization_from_0_to_100",
    ),
)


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
