"""Correct the shifted locations.

The platform entered many restaurants with the wrong location. In most cases,
it is about 160 meters too far in the west. The locations of some customers
are wrong as well.

The GPS data of the couriers show where the addresses really are.
Only wrong locations are corrected. The original data still have the old ones.

Pixels and forecasts depend on the locations. So, the ones made with the wrong
locations are removed. "notebooks/06_gridification.ipynb" and
"notebooks/10_tactical_demand_forecasting.ipynb" make them again.

"notebooks/03_locations_of_the_houses.ipynb" must fill in the houses first.
"notebooks/04_shifted_restaurants.ipynb" and
"notebooks/05_locations_from_the_couriers.ipynb" explain the reasons.
"""

import logging
import math

import sqlalchemy as sa
from alembic import op

from velofy import config as pkg_config


revision = "c5d8e1f7a402"
down_revision = "b3f0a9d2c617"


logger = logging.getLogger("alembic.corrections")

# The types of the events in the original data
PICKUP = 2
DELIVERY = 3

# A restaurant needs that many events for a reliable median
MIN_EVENTS = 10

# A restaurant's location is right if the couriers are that close, in meters
MAX_DISTANCE = 60

# Customers are only checked if their two locations are farther apart, in meters
# => One of them must be closer to the couriers than that
MAX_DISTANCE_CUSTOMERS = 100


def get_meters(location, other):
    """Calculate the air distance between two latitude-longitude pairs."""
    # A degree of latitude has about 111,320 meters
    north = location[0] - other[0]
    east = (location[1] - other[1]) * math.cos(math.radians(location[0]))
    return 111_320 * math.hypot(north, east)


def is_shifted(platform, house):
    """Check if a location has the typical shift to the west of its house."""
    return (
        -0.0025 <= platform[1] - house[1] <= -0.0019
        and abs(platform[0] - house[0]) < 0.0003
    )


def correct_restaurant(platform, house, couriers, n_events):
    """Find the right location of a restaurant, `None` if there is no change."""
    if n_events < MIN_EVENTS:
        return house if house and is_shifted(platform, house) else None
    if get_meters(couriers, platform) <= MAX_DISTANCE:
        return None
    if house and get_meters(couriers, house) <= MAX_DISTANCE:
        return house
    return couriers


def correct_customer(platform, house, couriers):
    """Find the right location of a customer, `None` if there is no change."""
    if get_meters(platform, house) <= MAX_DISTANCE_CUSTOMERS:
        return None
    to_house = get_meters(couriers, house)
    if to_house <= MAX_DISTANCE_CUSTOMERS and to_house <= get_meters(
        couriers,
        platform,
    ):
        return house
    return None


def load_addresses(connection, column, event_type):
    """Load addresses with their house and the median location of the couriers."""
    return connection.execute(
        sa.text(
            f"""
            WITH couriers AS (
                SELECT
                    orders.{column} AS address_id,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY events.courier_lat
                    ) AS latitude,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY events.courier_long
                    ) AS longitude,
                    COUNT(*) AS n_events
                FROM {pkg_config.ORIGINAL_SCHEMA}.order_events AS events
                JOIN {pkg_config.CLEAN_SCHEMA}.orders
                    ON orders.id = events.order_id
                WHERE
                    events.event_type_cd = :event_type
                    AND
                    events.courier_lat IS NOT NULL
                GROUP BY 1
            )
            SELECT
                addresses.id,
                addresses.latitude,
                addresses.longitude,
                addresses.house_latitude,
                addresses.house_longitude,
                couriers.latitude AS courier_latitude,
                couriers.longitude AS courier_longitude,
                COALESCE(couriers.n_events, 0) AS n_events
            FROM {pkg_config.CLEAN_SCHEMA}.addresses
            LEFT JOIN couriers
                ON couriers.address_id = addresses.id
            WHERE
                addresses.id IN (
                    SELECT {column}
                    FROM {pkg_config.CLEAN_SCHEMA}.orders
                )
            ORDER BY addresses.id;
            """,
        ),
        {"event_type": event_type},
    ).all()


def find_corrections(connection):
    """Find the right locations of all addresses that must be corrected."""
    pickups = load_addresses(connection, "pickup_address_id", PICKUP)
    pickup_ids = {address.id for address in pickups}
    deliveries = load_addresses(connection, "delivery_address_id", DELIVERY)

    restaurants, customers = {}, {}
    for address in pickups:
        platform = address.latitude, address.longitude
        house = address.house_latitude, address.house_longitude
        couriers = address.courier_latitude, address.courier_longitude
        restaurants[address.id] = correct_restaurant(
            platform,
            None if None in house else house,
            couriers,
            address.n_events,
        )
    for address in deliveries:
        platform = address.latitude, address.longitude
        house = address.house_latitude, address.house_longitude
        couriers = address.courier_latitude, address.courier_longitude
        if address.id in pickup_ids or None in house or None in couriers:
            continue
        customers[address.id] = correct_customer(platform, house, couriers)

    restaurants = {key: value for key, value in restaurants.items() if value}
    customers = {key: value for key, value in customers.items() if value}
    logger.info("Restaurants to correct: %d", len(restaurants))
    logger.info("Customers to correct: %d", len(customers))

    return restaurants | customers


def change_locations(connection, locations):
    """Change the locations of addresses and remove everything based on them."""
    if not locations:
        return

    connection.execute(
        sa.text(
            f"""
            UPDATE {pkg_config.CLEAN_SCHEMA}.addresses
            SET
                latitude = :latitude,
                longitude = :longitude
            WHERE id = :id;
            """,
        ),
        [
            {"id": address_id, "latitude": latitude, "longitude": longitude}
            for address_id, (latitude, longitude) in locations.items()
        ],
    )

    connection.execute(
        sa.text(
            f"""
            DELETE FROM {pkg_config.CLEAN_SCHEMA}.addresses_addresses
            WHERE
                first_address_id = ANY(:ids)
                OR
                second_address_id = ANY(:ids);
            """,
        ),
        {"ids": list(locations)},
    )

    connection.execute(
        sa.text(
            f"""
            TRUNCATE
                {pkg_config.CLEAN_SCHEMA}.forecasts,
                {pkg_config.CLEAN_SCHEMA}.addresses_pixels,
                {pkg_config.CLEAN_SCHEMA}.pixels,
                {pkg_config.CLEAN_SCHEMA}.grids
            RESTART IDENTITY;
            """,
        ),
    )


def upgrade():
    """Upgrade to the next revision."""
    connection = op.get_bind()

    n_addresses, n_houses = connection.execute(
        sa.text(
            f"""
            SELECT
                COUNT(*),
                COUNT(house_id)
            FROM {pkg_config.CLEAN_SCHEMA}.addresses;
            """,
        ),
    ).one()
    # The test suite has no original data
    if not n_addresses:
        return
    if not n_houses:
        msg = 'run "notebooks/03_locations_of_the_houses.ipynb" first'
        raise RuntimeError(msg)

    change_locations(connection, find_corrections(connection))


def downgrade():
    """Downgrade to the previous revision."""
    connection = op.get_bind()

    n_addresses = connection.scalar(
        sa.text(f"SELECT COUNT(*) FROM {pkg_config.CLEAN_SCHEMA}.addresses;"),
    )
    if not n_addresses:
        return

    # The original data have the old locations
    rows = connection.execute(
        sa.text(
            f"""
            SELECT
                addresses.id,
                original.latitude::DOUBLE PRECISION AS latitude,
                original.longitude::DOUBLE PRECISION AS longitude
            FROM {pkg_config.CLEAN_SCHEMA}.addresses
            JOIN {pkg_config.ORIGINAL_SCHEMA}.addresses AS original
                ON original.id = addresses.id
            WHERE
                original.latitude::DOUBLE PRECISION <> addresses.latitude
                OR
                original.longitude::DOUBLE PRECISION <> addresses.longitude;
            """,
        ),
    ).all()
    change_locations(
        connection,
        {row.id: (row.latitude, row.longitude) for row in rows},
    )
