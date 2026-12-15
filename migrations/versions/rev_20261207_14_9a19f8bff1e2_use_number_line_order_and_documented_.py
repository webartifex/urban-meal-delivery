"""Use number-line order and documented field names in checks.

Number-line order means that checks only use `<` and `<=`. So, constants
come first in lower bounds and last in upper bounds, e.g., `0 <= x`.

`EXTRACT(...)` accepts plural field names like `minutes` as aliases, and
PostgreSQL stores them as written. The checks use the names in the docs.
"""

from alembic import op

from velofy import config as pkg_config


revision = "9a19f8bff1e2"
down_revision = "6ed028fab13b"


# The same checks exist on "orders" and "replayed_orders"
ORDER_CHECKS = (
    (
        "ad_hoc_orders_within_business_hours",
        (
            "NOT (ad_hoc IS TRUE AND (EXTRACT(HOUR FROM placed_at) < 11"
            " OR 22 < EXTRACT(HOUR FROM placed_at)))"
        ),
        (
            "NOT (ad_hoc IS TRUE AND (EXTRACT(HOUR FROM placed_at) < 11"
            " OR EXTRACT(HOUR FROM placed_at) > 22))"
        ),
    ),
    (
        "scheduled_orders_must_be_at_quarters_of_an_hour",
        (
            "EXTRACT(MINUTE FROM scheduled_delivery_at)::INTEGER % 15 = 0"
            " AND EXTRACT(SECOND FROM scheduled_delivery_at)::INTEGER = 0"
        ),
        (
            "EXTRACT(MINUTES FROM scheduled_delivery_at)::INTEGER % 15 = 0"
            " AND EXTRACT(SECONDS FROM scheduled_delivery_at)::INTEGER = 0"
        ),
    ),
    (
        "scheduled_orders_within_business_hours",
        """
        NOT (ad_hoc IS FALSE AND (
            EXTRACT(HOUR FROM scheduled_delivery_at) <= 11
            AND NOT (
                EXTRACT(HOUR FROM scheduled_delivery_at) = 11
                AND EXTRACT(MINUTE FROM scheduled_delivery_at) = 45
            )
            OR 22 < EXTRACT(HOUR FROM scheduled_delivery_at)
        ))
        """,
        """
        NOT (ad_hoc IS FALSE AND (
            EXTRACT(HOUR FROM scheduled_delivery_at) <= 11
            AND NOT (
                EXTRACT(HOUR FROM scheduled_delivery_at) = 11
                AND EXTRACT(MINUTE FROM scheduled_delivery_at) = 45
            )
            OR EXTRACT(HOUR FROM scheduled_delivery_at) > 22
        ))
        """,
    ),
)

# (table, first index, columns) of the `ordered_timestamps_N` checks
# that compare the columns with `cancelled_at`
CANCELLED_AT = (
    (
        "orders",
        13,
        (
            "restaurant_notified_at",
            "restaurant_confirmed_at",
            "dispatch_at",
            "courier_notified_at",
            "courier_accepted_at",
            "reached_pickup_at",
            "pickup_at",
            "left_pickup_at",
            "reached_delivery_at",
        ),
    ),
    (
        "replayed_orders",
        14,
        (
            "restaurant_notified_at",
            "restaurant_confirmed_at",
            "restaurant_ready_at",
            "dispatch_at",
            "courier_notified_at",
            "courier_accepted_at",
            "reached_pickup_at",
        ),
    ),
)

# (table, constraint without the prefix, new expression, old expression)
CHECKS = (
    (
        "forecasts",
        "actuals_must_be_non_negative",
        "0 <= actual",
        "actual >= 0",
    ),
    (
        "forecasts",
        "ci95_must_be_wider_than_ci80",
        "NOT (low80 < low95 OR high95 < high80)",
        "NOT (low80 < low95 OR high80 > high95)",
    ),
    (
        "forecasts",
        "ci_upper_bound_greater_than_lower_bound",
        "NOT (high80 < low80 OR high95 < low95)",
        "NOT (low80 > high80 OR low95 > high95)",
    ),
    (
        "forecasts",
        "prediction_must_be_within_ci",
        (
            "NOT (prediction < low80 OR prediction < low95"
            " OR high80 < prediction OR high95 < prediction)"
        ),
        (
            "NOT (prediction < low80 OR prediction < low95"
            " OR prediction > high80 OR prediction > high95)"
        ),
    ),
    (
        "forecasts",
        "start_at_allows_no_seconds",
        "EXTRACT(SECOND FROM start_at) = 0",
        "EXTRACT(SECONDS FROM start_at) = 0",
    ),
    (
        "forecasts",
        "start_at_minutes_must_be_quarters_of_the_hour",
        "CAST(EXTRACT(MINUTE FROM start_at) AS INTEGER) % 15 = 0",
        "CAST(EXTRACT(MINUTES FROM start_at) AS INTEGER) % 15 = 0",
    ),
    (
        "forecasts",
        "start_at_must_be_within_operating_hours",
        "NOT (EXTRACT(HOUR FROM start_at) < 11 OR 22 < EXTRACT(HOUR FROM start_at))",
        "NOT (EXTRACT(HOUR FROM start_at) < 11 OR EXTRACT(HOUR FROM start_at) > 22)",
    ),
    (
        "forecasts",
        "time_step_must_be_positive",
        "0 < time_step",
        "time_step > 0",
    ),
    (
        "forecasts",
        "training_horizon_must_be_positive",
        "0 < train_horizon",
        "train_horizon > 0",
    ),
    (
        "replay_simulations",
        "run_is_a_count",
        "0 <= run",
        "run >= 0",
    ),
    *(
        (table, name, new_sqltext, old_sqltext)
        for table in ("orders", "replayed_orders")
        for name, new_sqltext, old_sqltext in ORDER_CHECKS
    ),
    *(
        (
            table,
            f"ordered_timestamps_{index}",
            f"{column} < cancelled_at",
            f"cancelled_at > {column}",
        )
        for table, first_index, columns in CANCELLED_AT
        for index, column in enumerate(columns, start=first_index)
    ),
)


def _recreate(table: str, name: str, sqltext: str) -> None:
    """Replace the check `name` on `table` with one for `sqltext`."""
    constraint = f"ck_{table}_on_{name}"
    # PostgreSQL allows only 63 characters in names
    # => `sqlalchemy` shortened this one with a hash when it created the table
    shortened = {
        "ck_replayed_orders_on_scheduled_orders_must_be_at_quarters_of_an_hour": (
            "ck_replayed_orders_on_scheduled_orders_must_be_at_quart_c770"
        ),
    }
    constraint = shortened.get(constraint, constraint)
    op.execute(
        f"ALTER TABLE {pkg_config.CLEAN_SCHEMA}.{table}"
        f" DROP CONSTRAINT {constraint},"
        f" ADD CONSTRAINT {constraint} CHECK ({sqltext});",
    )


def upgrade():
    """Upgrade to the next revision."""
    for table, name, new_sqltext, _old_sqltext in CHECKS:
        _recreate(table, name, new_sqltext)


def downgrade():
    """Downgrade to the previous revision."""
    for table, name, _new_sqltext, old_sqltext in CHECKS:
        _recreate(table, name, old_sqltext)
