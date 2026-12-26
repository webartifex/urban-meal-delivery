"""Correct the primary addresses.

All addresses of the same place share a primary address.
The data cleaning got some of these places wrong as it
- ignored how far apart two addresses are
  (e.g., the same street and house number in two suburbs),
- grouped all addresses at the same location
  (e.g., Google sometimes returns one location for two houses), and
- removed the hyphens from the house numbers (e.g., "1-3" and "13").

Now, two addresses are the same place
if they have the same street and house number, and
- the same zip code, or
- another zip code but are close to each other.

"notebooks/02_primary_addresses.ipynb" explains the reasons.
"""

import collections
import math
import re
import types
import unicodedata

import sqlalchemy as sa
from alembic import op

from velofy import config as pkg_config


revision = "7929a8438fb7"
down_revision = "268da5bf985e"


# Between two addresses with different zip codes in meters
MAX_DISTANCE = 200

ABBREVIATIONS = types.MappingProxyType(
    {
        "all": "allee",
        "av": "avenue",
        "ave": "avenue",
        "bd": "boulevard",
        "bld": "boulevard",
        "blvd": "boulevard",
        "bvd": "boulevard",
        "dr": "docteur",
        "fbg": "faubourg",
        "fg": "faubourg",
        "gal": "general",
        "imp": "impasse",
        "pl": "place",
        "r": "rue",
        "st": "saint",
        "ste": "sainte",
    },
)
ARTICLES = frozenset(
    {"a", "au", "aux", "d", "de", "des", "du", "et", "l", "la", "le", "les"},
)

# The suffix of a house number may be abbreviated
SUFFIXES = types.MappingProxyType({"b": "bis", "t": "ter", "q": "quater"})

# Only the first number counts in, e.g., "1-3 Bis"
REST_OF_NUMBER = r"(?:\s*[-/]\s*\d+)*\s*(bis|ter|quater|[a-d])?"
NUMBER_FIRST = re.compile(rf"(\d{{1,4}}){REST_OF_NUMBER}\b[\s,]+(.+)$", re.IGNORECASE)
NUMBER_LAST = re.compile(rf"(.+?)[\s,]+(\d{{1,3}}){REST_OF_NUMBER}$", re.IGNORECASE)


def simplify(name):
    """Make different spellings of a street's name equal."""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", name.lower())
    words = [ABBREVIATIONS.get(word, word) for word in words]
    return " ".join(word for word in words if word not in ARTICLES)


def make_key(street):
    """Make different spellings of a street with a house number equal."""
    street = street.strip()
    if match := NUMBER_FIRST.match(street):
        number, suffix, name = match.groups()
    elif match := NUMBER_LAST.match(street):
        name, number, suffix = match.groups()
    else:
        return simplify(street)
    suffix = (suffix or "").lower()
    return f"{int(number)}{SUFFIXES.get(suffix, suffix)} {simplify(name)}"


def is_same_place(address, other):
    """Check if two addresses with the same key are the same place."""
    if address.zip_code == other.zip_code:
        return True
    # A degree of latitude has about 111,320 meters
    north = address.latitude - other.latitude
    east = (address.longitude - other.longitude) * math.cos(
        math.radians(address.latitude),
    )
    return 111_320 * math.hypot(north, east) <= MAX_DISTANCE


def upgrade():
    """Upgrade to the next revision."""
    connection = op.get_bind()

    addresses = connection.execute(
        sa.text(
            f"""
            SELECT
                id,
                primary_id,
                city_id,
                street,
                zip_code,
                latitude,
                longitude
            FROM {pkg_config.CLEAN_SCHEMA}.addresses
            ORDER BY id;
            """,
        ),
    ).all()

    # The first address of a place is its primary address
    primaries = collections.defaultdict(list)
    changes = []
    for address in addresses:
        candidates = primaries[address.city_id, make_key(address.street)]
        for primary in candidates:
            if is_same_place(primary, address):
                break
        else:
            primary = address
            candidates.append(address)

        if address.primary_id != primary.id:
            changes.append({"id": address.id, "primary_id": primary.id})

    if changes:
        connection.execute(
            sa.text(
                f"""
                UPDATE {pkg_config.CLEAN_SCHEMA}.addresses
                SET primary_id = :primary_id
                WHERE id = :id;
                """,
            ),
            changes,
        )


def downgrade():
    """Downgrade to the previous revision."""
    # The old schema accepts the new primary addresses => They stay
