"""Test the ORM's `GooglePath` model."""

import datetime as dt
import http

import pytest
import requests
import sqlalchemy as sa
from geopy import distance as geo_distance
from sqlalchemy import exc as sa_exc

from velofy import db
from velofy.db import addresses_addresses
from velofy.db import utils


# A short route in Bordeaux
POINTS = ((44.83423, -0.57037), (44.83434, -0.56901), (44.85541, -0.56721))
POLYLINE = utils.encode_polyline(POINTS)


class FakeResponse:
    """A stand-in for a `requests.Response` from the Routes API."""

    def __init__(self, data, status_code=http.HTTPStatus.OK):
        """Store the `data` to return as JSON and the `status_code`."""
        self.data = data
        self.status_code = status_code

    def raise_for_status(self):
        """Raise a `requests.HTTPError` for an error status like `requests` does."""
        if self.status_code >= http.HTTPStatus.BAD_REQUEST:
            msg = f"{self.status_code} error"
            raise requests.HTTPError(msg)

    def json(self):
        """Return the `data` like a parsed JSON body."""
        return self.data


@pytest.fixture
def another_address(make_address):
    """Another `Address` in the `city`."""
    return make_address()


@pytest.fixture
def path(address, another_address, make_address):
    """A `GooglePath` from `address` to `another_address`."""
    air_distance = geo_distance.great_circle(
        address.location.lat_lng,
        another_address.location.lat_lng,
    ).meters

    # 5 latitude-longitude pairs make up the "path" from
    # `.first_address` to `.second_address`
    directions = [
        [float(add.latitude), float(add.longitude)]
        for add in (make_address() for _ in range(5))
    ]

    return db.GooglePath(
        first_address=address,
        second_address=another_address,
        air_distance=round(air_distance),
        bicycle_distance=round(1.25 * air_distance),
        bicycle_duration=300,
        _directions=directions,
        fetched_at=dt.datetime(2026, 12, 1, 12, 0),
    )


class TestSpecialMethods:
    """Test special methods in `GooglePath`."""

    def test_create_an_address_address_association(self, path):
        """Test instantiation of a new `GooglePath`."""
        assert path is not None


@pytest.mark.db
@pytest.mark.no_cover
class TestConstraints:
    """Test the database constraints defined in `GooglePath`."""

    def test_insert_into_database(self, db_session, path):
        """Insert an instance into the (empty) database."""
        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 0
        )

        db_session.add(path)
        db_session.commit()

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

    def test_delete_a_referenced_first_address(self, db_session, path):
        """Remove a record that is referenced with a FK."""
        db_session.add(path)
        db_session.commit()

        # Must delete without ORM as otherwise an UPDATE statement is emitted
        stmt = sa.delete(db.Address).where(db.Address.id == path.first_address.id)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_addresses_to_addresses_via_first_address",
        ):
            db_session.execute(stmt)

    def test_delete_a_referenced_second_address(self, db_session, path):
        """Remove a record that is referenced with a FK."""
        db_session.add(path)
        db_session.commit()

        # Must delete without ORM as otherwise an UPDATE statement is emitted
        stmt = sa.delete(db.Address).where(db.Address.id == path.second_address.id)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_addresses_to_addresses_via_second_address",
        ):
            db_session.execute(stmt)

    def test_reference_an_invalid_city(self, db_session, address, another_address):
        """Insert a record with an invalid foreign key."""
        db_session.add(address)
        db_session.add(another_address)
        db_session.commit()

        # Must insert without ORM as otherwise `sqlalchemy` figures out
        # that something is wrong before any query is sent to the database
        stmt = sa.insert(db.GooglePath).values(
            first_address_id=address.id,
            second_address_id=another_address.id,
            city_id=999,
            air_distance=123,
        )

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_addresses_to_addresses_via_first_address",
        ):
            db_session.execute(stmt)

    def test_redundant_addresses(self, db_session, path):
        """Insert a record that violates a unique constraint."""
        db_session.add(path)
        db_session.commit()

        # Must insert without ORM as otherwise `sqlalchemy` figures out
        # that something is wrong before any query is sent to the database
        stmt = sa.insert(db.GooglePath).values(
            first_address_id=path.first_address.id,
            second_address_id=path.second_address.id,
            city_id=path.city_id,
            air_distance=path.air_distance,
        )

        with pytest.raises(sa_exc.IntegrityError, match="duplicate key value"):
            db_session.execute(stmt)

    def test_symmetric_addresses(self, db_session, path):
        """Insert a record that violates a check constraint."""
        db_session.add(path)
        db_session.commit()

        another_path = db.GooglePath(
            first_address=path.second_address,
            second_address=path.first_address,
            air_distance=path.air_distance,
        )
        db_session.add(another_path)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="ck_addresses_addresses_on_distances_are_symmetric_for_bicycles",
        ):
            db_session.commit()

    def test_negative_air_distance(self, db_session, path):
        """Insert an instance with invalid data."""
        path.air_distance = -1
        db_session.add(path)

        with pytest.raises(sa_exc.IntegrityError, match="realistic_air_distance"):
            db_session.commit()

    def test_air_distance_too_large(self, db_session, path):
        """Insert an instance with invalid data."""
        path.air_distance = 20_001
        path.bicycle_distance = 21_000
        db_session.add(path)

        with pytest.raises(sa_exc.IntegrityError, match="realistic_air_distance"):
            db_session.commit()

    def test_bicycle_distance_too_large(self, db_session, path):
        """Insert an instance with invalid data."""
        path.bicycle_distance = 25_001
        db_session.add(path)

        with pytest.raises(sa_exc.IntegrityError, match="realistic_bicycle_distance"):
            db_session.commit()

    def test_bicycle_distance_shorter_than_air_distance(self, db_session, path):
        """Insert an instance with invalid data."""
        path.bicycle_distance = round(0.75 * path.air_distance)
        db_session.add(path)

        with pytest.raises(sa_exc.IntegrityError, match="air_distance_is_shortest"):
            db_session.commit()

    @pytest.mark.parametrize("duration", [-1, 3601])
    def test_unrealistic_bicycle_travel_time(self, db_session, path, duration):
        """Insert an instance with invalid data."""
        path.bicycle_duration = duration
        db_session.add(path)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="realistic_bicycle_travel_time",
        ):
            db_session.commit()

    @pytest.mark.parametrize(
        "column",
        ["bicycle_distance", "bicycle_duration", "_directions", "fetched_at"],
    )
    def test_incomplete_google_data(self, db_session, path, column):
        """Insert an instance with invalid data."""
        setattr(path, column, None)
        db_session.add(path)

        with pytest.raises(sa_exc.IntegrityError, match="google_data_are_complete"):
            db_session.commit()

    def test_directions_with_one_point(self, db_session, path):
        """Insert an instance with invalid data."""
        path._directions = path._directions[:1]
        db_session.add(path)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="directions_have_a_start_and_an_end",
        ):
            db_session.commit()


@pytest.mark.db
@pytest.mark.usefixtures("_prepare_db")
class TestFromAddresses:
    """Test the alternative constructor `GooglePath.from_addresses()`.

    Includes tests for the convenience method `GooglePath.from_order()`,
    which redirects to `GooglePath.from_addresses()`.
    """

    @pytest.fixture
    def _prepare_db(self, db_session, address):
        """Put the `address` into the database.

        `Address`es must be in the database as otherwise the `.city_id` column
        cannot be resolved in `GooglePath.from_addresses()`.
        """
        db_session.add(address)

    def test_make_path_instance(
        self,
        db_session,
        address,
        another_address,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 0
        )

        db.GooglePath.from_addresses(address, another_address)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

    def test_make_the_same_path_instance_twice(
        self,
        db_session,
        address,
        another_address,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 0
        )

        db.GooglePath.from_addresses(address, another_address)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

        db.GooglePath.from_addresses(another_address, address)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

    def test_structure_of_return_value(self, address, another_address):
        """Test instantiation of a new `GooglePath` instance."""
        results = db.GooglePath.from_addresses(address, another_address)

        assert isinstance(results, list)

    def test_instances_must_have_air_distance(
        self,
        address,
        another_address,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        paths = db.GooglePath.from_addresses(address, another_address)

        result = paths[0]

        assert result.air_distance is not None

    def test_do_not_sync_instances_with_google_maps(
        self,
        address,
        another_address,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        paths = db.GooglePath.from_addresses(address, another_address)

        result = paths[0]

        assert result.bicycle_distance is None
        assert result.bicycle_duration is None

    def test_sync_instances_with_google_maps(
        self,
        address,
        another_address,
        monkeypatch,
    ):
        """Test instantiation of a new `GooglePath` instance."""

        def sync(self):
            self.bicycle_distance = 1.25 * self.air_distance
            self.bicycle_duration = 300

        monkeypatch.setattr(db.GooglePath, "sync_with_google_maps", sync)

        paths = db.GooglePath.from_addresses(address, another_address, google_maps=True)

        result = paths[0]

        assert result.bicycle_distance is not None
        assert result.bicycle_duration is not None

    def test_one_path_for_two_addresses(self, address, another_address):
        """Test instantiation of a new `GooglePath` instance."""
        result = len(db.GooglePath.from_addresses(address, another_address))

        assert result == 1

    def test_three_paths_for_three_addresses(self, make_address):
        """Test instantiation of a new `GooglePath` instance."""
        result = len(db.GooglePath.from_addresses(*[make_address() for _ in range(3)]))

        assert result == 3

    def test_six_paths_for_four_addresses(self, make_address):
        """Test instantiation of a new `GooglePath` instance."""
        result = len(db.GooglePath.from_addresses(*[make_address() for _ in range(4)]))

        assert result == 6

    # Tests for the `GooglePath.from_order()` convenience method

    def test_make_path_instance_from_order(
        self,
        db_session,
        order,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 0
        )

        db.GooglePath.from_order(order)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

    def test_make_the_same_path_instance_from_order_twice(
        self,
        db_session,
        order,
    ):
        """Test instantiation of a new `GooglePath` instance."""
        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 0
        )

        db.GooglePath.from_order(order)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

        db.GooglePath.from_order(order)

        assert (
            db_session.scalar(sa.select(sa.func.count()).select_from(db.GooglePath))
            == 1
        )

    def test_structure_of_return_value_from_order(self, order):
        """Test instantiation of a new `GooglePath` instance."""
        result = db.GooglePath.from_order(order)

        assert isinstance(result, db.GooglePath)

    def test_sync_instance_from_order_with_google_maps(
        self,
        order,
        monkeypatch,
    ):
        """Test instantiation of a new `GooglePath` instance."""

        def sync(self):
            self.bicycle_distance = 1.25 * self.air_distance
            self.bicycle_duration = 300

        monkeypatch.setattr(db.GooglePath, "sync_with_google_maps", sync)

        result = db.GooglePath.from_order(order, google_maps=True)

        assert result.bicycle_distance is not None
        assert result.bicycle_duration is not None


@pytest.mark.db
@pytest.mark.usefixtures("_fake_google_api", "db_session")
class TestSyncWithGoogleMaps:
    """Test the `GooglePath.sync_with_google_maps()` method."""

    @pytest.fixture
    def api_response(self):
        """A typical response by the Google Maps Routes API."""
        return {
            "routes": [
                {
                    # An artificially high distance of `9999` ensures
                    # that the synced bicycle distance exceeds the fake air distance
                    "distanceMeters": 9999,
                    "duration": "596s",
                    "polyline": {"encodedPolyline": POLYLINE},
                },
            ],
        }

    @pytest.fixture
    def requests_sent(self):
        """The keyword arguments of all requests sent to the Routes API."""
        return []

    @pytest.fixture
    def _fake_google_api(self, api_response, requests_sent, monkeypatch):
        """Patch out the call to the Google Maps Routes API."""

        def post(_url, **kwargs):
            requests_sent.append(kwargs)
            return FakeResponse(api_response)

        monkeypatch.setattr(addresses_addresses._ROUTES_API_SESSION, "post", post)

    def test_sync_instances_with_google_maps(self, path):
        """Call the method for a `GooglePath` without Google data."""
        path.bicycle_distance = None
        path.bicycle_duration = None
        path._directions = None
        path.fetched_at = None

        path.sync_with_google_maps()

        assert path.bicycle_distance == 9_999
        assert path.bicycle_duration == 596
        assert path._directions == [list(point) for point in POINTS]
        assert path.fetched_at is not None

    def test_request_bicycle_routes(self, path, requests_sent):
        """Ask the Routes API for a bicycle route with a field mask."""
        path.bicycle_distance = None

        path.sync_with_google_maps()

        (request,) = requests_sent
        assert request["json"]["travelMode"] == "BICYCLE"
        assert (
            "routes.polyline.encodedPolyline" in request["headers"]["X-Goog-FieldMask"]
        )

    def test_distance_below_the_air_distance(self, path, api_response):
        """Close addresses may be farther apart than Google's points on the road."""
        path.bicycle_distance = None
        api_response["routes"][0]["distanceMeters"] = path.air_distance - 1

        path.sync_with_google_maps()

        assert path.bicycle_distance == path.air_distance

    def test_zero_distance(self, path, api_response):
        """The Routes API omits fields with default values."""
        path.air_distance = 0
        path.bicycle_distance = None
        del api_response["routes"][0]["distanceMeters"]
        del api_response["routes"][0]["duration"]
        # A route of 0 meters comes with only one point
        api_response["routes"][0]["polyline"]["encodedPolyline"] = (
            utils.encode_polyline(POINTS[:1])
        )

        path.sync_with_google_maps()

        assert path.bicycle_distance == 0
        assert path.bicycle_duration == 0
        assert path._directions == [list(POINTS[0]), list(POINTS[0])]

    def test_no_route(self, path, api_response):
        """Google Maps finds no route."""
        path.bicycle_distance = None
        api_response.clear()

        with pytest.raises(RuntimeError, match="no route"):
            path.sync_with_google_maps()

    def test_failed_request(self, path, monkeypatch):
        """The Routes API answers with an error."""
        path.bicycle_distance = None
        monkeypatch.setattr(
            addresses_addresses._ROUTES_API_SESSION,
            "post",
            lambda _url, **_kwargs: FakeResponse({}, http.HTTPStatus.FORBIDDEN),
        )

        with pytest.raises(requests.HTTPError):
            path.sync_with_google_maps()

    def test_retry_only_if_the_quota_is_exceeded(self):
        """Other errors would not go away by trying again."""
        retries = addresses_addresses._ROUTES_API_SESSION.get_adapter(
            addresses_addresses._ROUTES_API_URL,
        ).max_retries

        assert retries.is_retry("POST", http.HTTPStatus.TOO_MANY_REQUESTS)
        assert not retries.is_retry("POST", http.HTTPStatus.FORBIDDEN)

    def test_repeated_sync_instances_with_google_maps(self, path, requests_sent):
        """Call the method for a `GooglePath` with Google data.

        That call should immediately return without changing any data.

        We use the `path`'s "Google" data from above.
        """
        old_distance = path.bicycle_distance
        old_duration = path.bicycle_duration
        old_directions = path._directions
        old_fetched_at = path.fetched_at

        path.sync_with_google_maps()

        assert path.bicycle_distance is old_distance
        assert path.bicycle_duration is old_duration
        assert path._directions is old_directions
        assert path.fetched_at is old_fetched_at
        assert not requests_sent

    def test_force_sync_with_google_maps(self, path, requests_sent):
        """Replace the data that are already stored."""
        old_fetched_at = path.fetched_at
        assert path.waypoints

        path.sync_with_google_maps(force=True)

        assert len(requests_sent) == 1
        assert path.bicycle_distance == 9_999
        assert path._directions == [list(point) for point in POINTS]
        assert path.fetched_at != old_fetched_at
        assert "waypoints" not in vars(path)

    def test_keep_the_data_after_a_failed_force_sync(self, path, api_response):
        """The stored data are only replaced with new ones."""
        old_distance = path.bicycle_distance
        api_response.clear()

        with pytest.raises(RuntimeError, match="no route"):
            path.sync_with_google_maps(force=True)

        assert path.bicycle_distance == old_distance

    def test_expire_cache(self, path, requests_sent):
        """After `.expire_cache()`, the next sync fetches the data again."""
        assert path.waypoints

        path.expire_cache()

        assert path.bicycle_distance is None
        assert path.bicycle_duration is None
        assert path.fetched_at is None
        with pytest.raises(RuntimeError, match="not set"):
            len(path.waypoints)

        path.sync_with_google_maps()

        assert len(requests_sent) == 1
        assert path.bicycle_distance == 9_999


class TestProperties:
    """Test properties in `GooglePath`."""

    def test_waypoints_no_directions(self, path):
        """Test `GooglePath.waypoints` property."""
        path._directions = None

        with pytest.raises(RuntimeError, match="not set"):
            int(path.waypoints)

    def test_waypoints_structure(self, path):
        """Test `GooglePath.waypoints` property."""
        result = path.waypoints

        assert isinstance(result, list)
        assert isinstance(result[0], utils.Location)

    def test_waypoints_content(self, path):
        """Test `GooglePath.waypoints` property."""
        result = path.waypoints

        # The 5 points of the `path` fixture, with its start and end,
        # which are not the `.first_address` and `.second_address` themselves
        assert len(result) == 5

    def test_waypoints_is_cached(self, path):
        """Test `GooglePath.waypoints` property."""
        result1 = path.waypoints
        result2 = path.waypoints

        assert result1 is result2
