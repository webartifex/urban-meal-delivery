"""Calculate bicycle paths with OSRM.

The "Open Source Routing Machine" (OSRM) runs inside Python without a server.
It needs one `Network` of streets per city, made by `build_network()`
with a map from OpenStreetMap. All files are in the `config.OSRM_PATH` folder.

Example:
    >>> # xdoctest: +REQUIRES(env:OSRM_PATH)
    >>> notre_dame = db.Address(latitude=48.8530, longitude=2.3499)
    >>> eiffel_tower = db.Address(latitude=48.8584, longitude=2.2945)
    >>> network = Network("Paris")
    >>> network.path(notre_dame, eiffel_tower)  # The numbers depend on the map
    <Path: ... meters in ... seconds>

See:
    https://project-osrm.org/
"""

import collections.abc as cabc
import dataclasses
import pathlib
import subprocess  # noqa: S404
import sys
import typing as t

import numpy as np
import numpy.typing as npt
import osrm

from velofy import config as pkg_config
from velofy import db
from velofy.db import utils


# OSRM starts and ends a path at the closest street, however far away it is
# => The limit turns addresses outside the map into errors
MAX_DISTANCE_TO_STREET = 1000  # in meters


@dataclasses.dataclass(frozen=True)
class Path:
    """The fastest way by bicycle between two `Address`es."""

    # In meters
    distance: float

    # In seconds
    duration: float

    # Along the streets, from the start to the end
    # => Without an origin, so `Location.relate_to()` must set one first
    #    before their `.x` and `.y` can be used
    waypoints: list[utils.Location]

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__}:"
            f" {self.distance:.0f} meters in {self.duration:.0f} seconds>"
        )


@dataclasses.dataclass(frozen=True, eq=False)
class Matrix:
    """The fastest ways by bicycle between many `Address`es.

    Both arrays have one row per origin and one column per destination.
    Pairs without any path are `NaN`.
    """

    # In meters
    distances: npt.NDArray[np.float64]

    # In seconds
    durations: npt.NDArray[np.float64]


class Network:
    """The streets of a city that can be used by bicycle."""

    def __init__(self, city_name: str) -> None:
        """Load the network of a city.

        Args:
            city_name: name of the city (e.g., "Paris")

        Raises:
            FileNotFoundError: if there is no network in `config.OSRM_PATH`
        """
        folder = pathlib.Path(pkg_config.OSRM_PATH).expanduser()
        path = folder / f"{city_name.lower()}.osrm"

        # OSRM only says that some files are missing
        if not path.with_suffix(".osrm.mldgr").exists():
            msg = f'no network for {city_name} in the "OSRM_PATH" folder'
            raise FileNotFoundError(msg)

        self._city_name = city_name

        self._engine = osrm.OSRM(
            algorithm="MLD",
            storage_config=str(path),
            use_shared_memory=False,
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}({self._city_name})>"

    def path(
        self,
        origin: db.Address,
        destination: db.Address,
    ) -> Path:
        """Find the fastest path between two addresses.

        Args:
            origin: where the path starts
            destination: where the path ends

        Returns:
            fastest path

        Raises:
            RuntimeError: if an address is too far away from all streets
        """
        parameters = osrm.RouteParameters(
            coordinates=_to_coordinates([origin, destination]),
            radiuses=(MAX_DISTANCE_TO_STREET,) * 2,
            overview="full",
            geometries="geojson",
        )

        try:
            result = self._engine.Route(parameters)
        except RuntimeError as exc:
            msg = f"OSRM found no path: {exc}"
            raise RuntimeError(msg) from exc

        route = result["routes"][0]

        return Path(
            distance=route["distance"],
            duration=route["duration"],
            waypoints=[
                utils.Location(latitude, longitude)
                for longitude, latitude in route["geometry"]["coordinates"]
            ],
        )

    def matrix(
        self,
        origins: cabc.Sequence[db.Address],
        destinations: cabc.Sequence[db.Address],
    ) -> Matrix:
        """Find the fastest paths from all `origins` to all `destinations`.

        This is a lot faster than calling `.path()` for each pair
        with the only downside that there are no waypoints
        but only `.distances` and `.durations`.

        Args:
            origins: where the paths start
            destinations: where the paths end

        Returns:
            matrix of distances and durations for all paths

        Raises:
            RuntimeError: if an address is too far away from all streets
        """
        shape = (len(origins), len(destinations))

        # OSRM takes an empty list as "use all addresses"
        if 0 in shape:
            return Matrix(distances=np.empty(shape), durations=np.empty(shape))

        addresses = (*origins, *destinations)

        parameters = osrm.TableParameters(
            coordinates=_to_coordinates(addresses),
            sources=range(len(origins)),
            destinations=range(len(origins), len(addresses)),
            radiuses=(MAX_DISTANCE_TO_STREET,) * len(addresses),
            annotations=("distance", "duration"),
        )

        try:
            table = self._engine.Table(parameters)
        except RuntimeError as exc:
            msg = f"OSRM found no paths: {exc}"
            raise RuntimeError(msg) from exc

        return Matrix(
            distances=_to_array(table["distances"]),
            durations=_to_array(table["durations"]),
        )


def build_network(map_file: pathlib.Path) -> None:
    """Make the files for a `Network` out of a map.

    They are written next to the map
    (e.g., "paris.osm.pbf" => "paris.osrm.*").

    Args:
        map_file: a map from OpenStreetMap, named after its city

    Raises:
        RuntimeError: if OSRM cannot use the map
    """
    profile = pathlib.Path(osrm.__file__).parent / "share/profiles/bicycle.lua"
    network = map_file.with_name(f"{map_file.name.partition('.')[0]}.osrm")

    for command in (
        ("extract", "--profile", str(profile), str(map_file)),
        ("partition", str(network)),
        ("customize", str(network)),
    ):
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "osrm", *command],
            capture_output=True,
            text=True,
            check=False,
        )

        if result.returncode != 0:
            msg = f'"osrm {command[0]}" failed: {result.stdout}{result.stderr}'
            raise RuntimeError(msg)


def _to_coordinates(
    addresses: cabc.Iterable[db.Address],
) -> tuple[tuple[float, float], ...]:
    """Convert `Address`es into the longitude-latitude pairs that OSRM expects."""
    return tuple((address.longitude, address.latitude) for address in addresses)


def _to_array(table: t.Any) -> npt.NDArray[np.float64]:
    """Convert a table by OSRM, with `NaN` for pairs without any path."""
    return np.array([tuple(row) for row in table], dtype=np.float64)
