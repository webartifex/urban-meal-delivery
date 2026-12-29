"""Test the `routing` module with a small street grid."""

import itertools
import re
from xml.etree import ElementTree as ET

import pytest

from velofy import config as pkg_config
from velofy import db
from velofy import routing
from velofy.db import utils


# Number of streets in each direction
N_STREETS = 10

# About 111 and 110 meters between two streets in Paris
LATITUDE_STEP = 0.001
LONGITUDE_STEP = 0.0015


def make_crossing(row, column):
    """Create an `Address` at a crossing."""
    return db.Address(
        latitude=48.85 + row * LATITUDE_STEP,
        longitude=2.35 + column * LONGITUDE_STEP,
    )


def make_map():
    """Create a map in the format of OpenStreetMap."""
    osm = ET.Element("osm", version="0.6")
    indexes = range(N_STREETS)

    node_ids = {}
    for node_id, crossing in enumerate(itertools.product(indexes, indexes), start=1):
        node_ids[crossing] = str(node_id)
        address = make_crossing(*crossing)
        ET.SubElement(
            osm,
            "node",
            id=str(node_id),
            version="1",
            lat=f"{address.latitude:.4f}",
            lon=f"{address.longitude:.4f}",
        )

    streets = [[(row, column) for column in indexes] for row in indexes]
    streets += [[(row, column) for row in indexes] for column in indexes]
    for street_id, crossings in enumerate(streets, start=1):
        street = ET.SubElement(osm, "way", id=str(street_id), version="1")
        for crossing in crossings:
            ET.SubElement(street, "nd", ref=node_ids[crossing])
        ET.SubElement(street, "tag", k="highway", v="residential")

    return ET.tostring(osm, encoding="unicode")


@pytest.fixture(scope="module")
def osrm_path(tmp_path_factory):
    """A folder with the network of a made-up "Paris"."""
    path = tmp_path_factory.mktemp("osrm")
    map_file = path / "paris.osm"
    map_file.write_text(make_map())
    routing.build_network(map_file)
    return path


@pytest.fixture
def network(osrm_path, monkeypatch):
    """The `Network` of a made-up "Paris"."""
    monkeypatch.setattr(pkg_config, "OSRM_PATH", str(osrm_path))
    return routing.Network("Paris")


class TestNetwork:
    """Test the `Network` class."""

    def test_no_network(self, osrm_path, monkeypatch):
        """The error tells where the network is missing."""
        monkeypatch.setattr(pkg_config, "OSRM_PATH", str(osrm_path))

        with pytest.raises(FileNotFoundError, match="Lyon in the `OSRM_PATH` folder"):
            routing.Network("Lyon")

    def test_text_representation(self, network):
        """`Network`s have the city in their text representation."""
        assert repr(network) == "<Network(Paris)>"

    def test_follow_the_streets(self, network):
        """A `Path` goes along the grid and not diagonally."""
        path = network.path(make_crossing(0, 0), make_crossing(3, 4))

        assert path.distance == pytest.approx(3 * 111 + 4 * 110, rel=0.01)
        assert path.duration > 0

    def test_waypoints(self, network):
        """The `.waypoints` are the crossings from the start to the end."""
        path = network.path(make_crossing(2, 1), make_crossing(2, 4))

        crossings = [make_crossing(2, column) for column in range(1, 5)]
        assert path.waypoints == [
            utils.Location(crossing.latitude, crossing.longitude)
            for crossing in crossings
        ]

    def test_text_representation_of_a_path(self, network):
        """`Path`s do not show their many `.waypoints`."""
        path = network.path(make_crossing(2, 1), make_crossing(2, 4))

        assert re.fullmatch(r"<Path: 3\d\d meters in \d+ seconds>", repr(path))

    def test_same_address(self, network):
        """There is nothing to ride between the same addresses."""
        address = make_crossing(2, 2)

        path = network.path(address, address)

        assert path.distance == path.duration == 0

    def test_address_outside_the_map(self, network):
        """OSRM must not silently use a street that is far away."""
        lyon = db.Address(latitude=45.76, longitude=4.83)

        with pytest.raises(RuntimeError, match="found no path: NoSegment"):
            network.path(make_crossing(0, 0), lyon)

        with pytest.raises(RuntimeError, match="found no paths: NoSegment"):
            network.matrix([make_crossing(0, 0)], [lyon])

    def test_matrix_has_the_same_paths(self, network):
        """`.matrix()` has one row per origin and one column per destination."""
        origins = [make_crossing(0, 0), make_crossing(5, 1)]
        destinations = [make_crossing(3, 4), make_crossing(9, 9), make_crossing(5, 1)]

        matrix = network.matrix(origins, destinations)

        assert matrix.distances.shape == matrix.durations.shape == (2, 3)
        for row, origin in enumerate(origins):
            for column, destination in enumerate(destinations):
                path = network.path(origin, destination)
                distance = matrix.distances[row, column]
                duration = matrix.durations[row, column]
                assert distance == pytest.approx(path.distance, abs=1)
                assert duration == pytest.approx(path.duration, abs=1)

    @pytest.mark.parametrize(["n_origins", "n_destinations"], [(0, 2), (2, 0), (0, 0)])
    def test_empty_matrix(self, network, n_origins, n_destinations):
        """Without any addresses, there are no paths."""
        addresses = [make_crossing(0, 0), make_crossing(1, 1)]

        matrix = network.matrix(
            addresses[:n_origins],
            addresses[:n_destinations],
        )

        shape = (n_origins, n_destinations)
        assert matrix.distances.shape == matrix.durations.shape == shape


class TestBuildNetwork:
    """Test the `build_network()` function."""

    def test_invalid_map(self, tmp_path):
        """The error shows the message by OSRM."""
        map_file = tmp_path / "paris.osm"
        map_file.write_text("not a map")

        with pytest.raises(RuntimeError, match='"osrm extract" failed'):
            routing.build_network(map_file)
