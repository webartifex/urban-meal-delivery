"""Store the directions of paths as JSON arrays.

The "directions" column in "addresses_addresses" is of type `JSON`,
but `Path.sync_with_google_maps()` stored a JSON-encoded string in it.
So, the data was encoded twice: PostgreSQL saw one JSON string
instead of an array of latitude-longitude pairs.

The `WHERE` clauses make both directions safe to run more than once.
"""

from alembic import op

from velofy import config as pkg_config


revision = "e5b4b207f490"
down_revision = "09c70662dda4"
branch_labels = None
depends_on = None


def upgrade():
    """Upgrade to the next revision."""
    op.execute(
        f"""
        UPDATE
            {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        SET
            -- `#>> '{{}}'` extracts the text of a JSON string; `::json` parses it
            directions = (directions #>> '{{}}')::json
        WHERE
            json_typeof(directions) = 'string';
        """,
    )


def downgrade():
    """Downgrade to the previous revision."""
    op.execute(
        f"""
        UPDATE
            {pkg_config.CLEAN_SCHEMA}.addresses_addresses
        SET
            directions = to_json(directions::text)
        WHERE
            json_typeof(directions) = 'array';
        """,
    )
