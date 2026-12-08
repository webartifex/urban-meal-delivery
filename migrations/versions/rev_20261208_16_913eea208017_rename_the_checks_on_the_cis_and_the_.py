"""Rename the checks on the CIs and the operating hours.

The checks on the confidence intervals allow equal bounds
=> Their names no longer claim "greater" and "wider".

The platform's hours are called "operating hours" everywhere.
"""

from alembic import op

from velofy import config as pkg_config


revision = "913eea208017"
down_revision = "68e3afb41c5a"


# (table, old name, new name)
RENAMES = (
    (
        "forecasts",
        "ck_forecasts_on_ci_upper_bound_greater_than_lower_bound",
        "ck_forecasts_on_ci_lower_bound_not_above_upper_bound",
    ),
    (
        "forecasts",
        "ck_forecasts_on_ci95_must_be_wider_than_ci80",
        "ck_forecasts_on_ci95_not_narrower_than_ci80",
    ),
    (
        "orders",
        "ck_orders_on_ad_hoc_orders_within_business_hours",
        "ck_orders_on_ad_hoc_orders_within_operating_hours",
    ),
    (
        "orders",
        "ck_orders_on_scheduled_orders_within_business_hours",
        "ck_orders_on_scheduled_orders_within_operating_hours",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_ad_hoc_orders_within_business_hours",
        "ck_replayed_orders_on_ad_hoc_orders_within_operating_hours",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_orders_dispatched_in_business_hours",
        "ck_replayed_orders_on_orders_dispatched_in_operating_hours",
    ),
    (
        "replayed_orders",
        "ck_replayed_orders_on_scheduled_orders_within_business_hours",
        "ck_replayed_orders_on_scheduled_orders_within_operating_hours",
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
