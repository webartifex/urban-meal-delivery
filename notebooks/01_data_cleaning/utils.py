"""Helpers used by several of the data cleaning notebooks."""

import datetime as dt
import difflib
import hashlib
import json
import pathlib
import re
import types
import typing as t
import unicodedata

import folium
import numpy as np
import pandas as pd
import requests


# Common abbreviations in the names of French streets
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
        "ier": "1",
        "imp": "impasse",
        "pl": "place",
        "r": "rue",
        "st": "saint",
        "ste": "sainte",
    },
)
ARTICLES = frozenset(
    {
        "a",
        "au",
        "aux",
        "d",
        "de",
        "des",
        "du",
        "et",
        "l",
        "la",
        "le",
        "les",
    },
)

# The suffix of a house number may be abbreviated
SUFFIXES = types.MappingProxyType(
    {
        "b": "bis",
        "t": "ter",
        "q": "quater",
    }
)

# Only the first number counts in, e.g., "1-3 Bis" or "8,10"
REST_OF_NUMBER = r"(?:\s*[-/,]\s*\d+)*\s*(bis|ter|quater|[a-dqt])?"
NUMBER_FIRST = re.compile(rf"(\d{{1,4}}){REST_OF_NUMBER}\b[\s,]+(.+)$", re.IGNORECASE)
NUMBER_LAST = re.compile(rf"(.+?)[\s,]+(\d{{1,3}}){REST_OF_NUMBER}$", re.IGNORECASE)

# A zip code with a city after the street as in ", 75005 Paris"
ZIP_AND_CITY = re.compile(r"[\s,]+\d{5}\b[^\d]*")

# Numbers are written in many ways, e.g., "1er", "2eme", or "25e"
ORDINAL = re.compile(r"^(\d+)(?:ere?|i?eme|e|nde?)$")

# Numbers in the name of a street may be words or Roman numerals
NUMBERS = types.MappingProxyType(
    {
        "premier": "1",
        "premiere": "1",
        "deux": "2",
        "trois": "3",
        "quatre": "4",
        "cinq": "5",
        "six": "6",
        "sept": "7",
        "huit": "8",
        "neuf": "9",
        "dix": "10",
        "onze": "11",
        "douze": "12",
        "treize": "13",
        "quatorze": "14",
        "quinze": "15",
        "seize": "16",
        "vingt": "20",
        "trente": "30",
        "ii": "2",
        "iii": "3",
        "iv": "4",
        "vi": "6",
        "vii": "7",
        "viii": "8",
        "ix": "9",
        "xi": "11",
        "xii": "12",
        "xiii": "13",
        "xiv": "14",
        "xv": "15",
        "xvi": "16",
        "xvii": "17",
        "xviii": "18",
        "xix": "19",
        "xx": "20",
        "xxi": "21",
        "xxii": "22",
        "xxiii": "23",
        "xxx": "30",
    },
)

# The suffix of a house number may come first as in "Bis Rue Barbes 12"
SUFFIX_FIRST = re.compile(r"(bis|ter|quater)\s+(.+)$", re.IGNORECASE)

# A degree of latitude has about 111,320 meters
METERS_PER_DEGREE = 111_320

# Letters that have no plain counterpart in Unicode
LIGATURES = str.maketrans(
    {
        "æ": "ae",
        "Æ": "AE",
        "œ": "oe",
        "Œ": "OE",
    },
)

# A key consists of a house number, maybe with a suffix, and a street's name
KEY_PARTS = r"^(?P<number>\d+)[a-z0-9]* (?P<name>.+)$"

# Tiles of about 450 meters make it fast to find what is near a location
TILE_LATITUDE = 0.004
TILE_LONGITUDE = 0.006
NEIGHBORS = tuple(10_000 * north + east for north in (-1, 0, 1) for east in (-1, 0, 1))

# Version 3 of the Geocoding API by Google Maps
GEOCODING_URL = "https://maps.googleapis.com/maps/api/geocode/json"
GEOCODING_TIMEOUT = 30


def _read_register(file: pathlib.Path) -> pd.DataFrame:
    """Read all houses from one of the register's files."""
    data = pd.read_csv(
        file,
        sep=";",
        usecols=[
            "id",
            "numero",
            "rep",
            "nom_voie",
            "code_postal",
            "lon",
            "lat",
        ],
        dtype={
            "id": "string",
            "rep": "string",
            "nom_voie": "string",
            "code_postal": "string",
            "lon": float,
            "lat": float,
        },
        keep_default_na=False,
        na_values=[""],
    ).dropna(
        subset=[
            "numero",
            "nom_voie",
            "lon",
            "lat",
        ],
    )

    names = {name: simplify(name) for name in data["nom_voie"].unique()}

    suffixes = data["rep"].fillna("").str.lower().replace(dict(SUFFIXES))

    data["key"] = (
        data["numero"].astype(int).astype(str)
        + suffixes.astype(str)
        + " "
        + data["nom_voie"].map(names).astype(str)
    )

    return data.rename(
        columns={
            "id": "house_id",
            "code_postal": "house_zip_code",
            "lat": "house_latitude",
            "lon": "house_longitude",
        },
    )[
        [
            "house_id",
            "key",
            "house_zip_code",
            "house_latitude",
            "house_longitude",
        ]
    ]


def _similarity(name: str, other: str) -> float:
    """Rate how similar the names of two streets are between 0 and 1.

    Two names are the same if one has all the words of the other. So,
    "saint honore" and "rue saint honore" are the same. Otherwise, the
    names are compared by their letters, which tolerates typos.
    """
    words, other_words = set(name.split()), set(other.split())
    if words <= other_words or other_words <= words:
        return 1.0
    return difflib.SequenceMatcher(None, name, other).ratio()


def _tiles(latitude: pd.Series, longitude: pd.Series) -> pd.Series:
    """Map locations to the numbers of the tiles they are in."""
    north = np.floor(latitude / TILE_LATITUDE).astype(int)
    east = np.floor(longitude / TILE_LONGITUDE).astype(int)
    return 10_000 * north + east


def checksum(data: pd.DataFrame) -> str:
    """Calculate the SHA256 checksum of all values in the `data`.

    Two `pd.DataFrame`s have the same checksum only if they have the same
    index, columns, and values. So, a notebook can verify that it still
    comes to the exact same result when it is run again.
    """
    return hashlib.sha256(data.to_json(date_format="iso").encode()).hexdigest()


def draw_locations(data: pd.DataFrame, *, other: str = "register") -> folium.Map:
    """Draw the two locations of each of the addresses in the `data`.

    The location by Google Maps is red and the `other` one is blue, which
    is the one of the house in the register by default. A line connects
    the two. Hovering over a location shows the address as the customer
    wrote it and the source. If the `data` have a "restaurant" column,
    the names in it are shown as well.
    """
    canvas = folium.Map()

    for row in data.itertuples():
        google = (row.latitude, row.longitude)
        house = (row.house_latitude, row.house_longitude)

        label = f"#{row.Index}: {row.street}"
        restaurant = getattr(row, "restaurant", None)
        if isinstance(restaurant, str):
            label = f"{label} [{restaurant}]"

        folium.PolyLine([google, house], color="gray", weight=2).add_to(canvas)
        folium.CircleMarker(
            google,
            radius=6,
            color="red",
            fill=True,
            tooltip=f"{label} (Google Maps)",
        ).add_to(canvas)
        folium.CircleMarker(
            house,
            radius=6,
            color="blue",
            fill=True,
            tooltip=f"{label} ({other}, {row.meters:.0f} m)",
        ).add_to(canvas)

    if len(data):
        latitudes = pd.concat([data["latitude"], data["house_latitude"]])
        longitudes = pd.concat([data["longitude"], data["house_longitude"]])
        canvas.fit_bounds(
            [
                (latitudes.min(), longitudes.min()),
                (latitudes.max(), longitudes.max()),
            ],
        )

    return canvas


def file_checksum(file: pathlib.Path) -> str:
    """Calculate the SHA256 checksum of a `file`."""
    with file.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def find_houses(
    addresses: pd.DataFrame,
    houses: pd.DataFrame,
    *,
    same_house: int,
) -> pd.DataFrame:
    """Find the house of each of the `addresses` among the `houses`.

    The house of an address is the closest one with the same street and
    house number (= "key"). With another zip code, which is then deemed
    wrong, it may only be up to `same_house` meters away.

    If there is no such house, the suffix of the house number is ignored.
    So, "6 Bis" is looked up as "6".

    A house within `same_house` meters is preferred to one farther away,
    even if it has another zip code or lacks the suffix: The zip code may
    be the one of another town that has the same street.

    The `addresses` without a house are not part of the result.
    """
    columns = ["id", "key", "zip_code", "latitude", "longitude"]
    exact = addresses.reset_index()[columns].assign(without_suffix=False)
    plain = exact.assign(key=exact["key"].map(without_suffix), without_suffix=True)
    plain = plain[plain["key"] != exact["key"]]

    found = pd.concat([exact, plain]).merge(houses, on="key")

    found["meters"] = meters_between(
        found["latitude"],
        found["longitude"],
        found["house_latitude"],
        found["house_longitude"],
    )
    # Without a zip code, any house has another one
    other_zip_code = found["zip_code"].astype("string") != found["house_zip_code"]
    found["other_zip_code"] = other_zip_code.fillna(value=True)

    found = found[~found["other_zip_code"] | (found["meters"] <= same_house)]
    # A house nearby is preferred to one farther away
    found["far"] = found["meters"] > same_house
    found = found.sort_values(
        ["far", "without_suffix", "other_zip_code", "meters", "house_id"],
    )
    found = found.drop_duplicates("id").set_index("id").sort_index()

    return found[
        [
            "house_id",
            "house_zip_code",
            "house_latitude",
            "house_longitude",
            "meters",
            "other_zip_code",
            "without_suffix",
        ]
    ]


def find_similar_houses(
    addresses: pd.DataFrame,
    houses: pd.DataFrame,
    *,
    same_house: int,
    similar_name: float,
) -> pd.DataFrame:
    """Find the house of each of the `addresses` by a similar street name.

    The house of an address is the closest one with the same house number
    whose street name has a similarity of at least `similar_name`. With
    another zip code, it may only be up to `same_house` meters away, and a
    house within that distance is preferred to one farther away. The suffix
    of the house number is ignored if needed.

    Beyond `same_house` meters, typos are not tolerated: One of the two
    names must have all the words of the other.

    An address gets no house if houses in several streets qualify. The same
    holds if the street exists just as it is written, either within
    `same_house` meters or closer than the house: Then, the name is right
    and the register lacks the house number.

    The `addresses` without a house are not part of the result.
    """
    columns = ["id", "key", "zip_code", "latitude", "longitude"]
    left = addresses.reset_index()[columns]
    left = left.join(left["key"].str.extract(KEY_PARTS)).dropna(subset="number")
    left = left.merge(pd.DataFrame({"neighbor": NEIGHBORS}), how="cross")
    left["tile"] = _tiles(left["latitude"], left["longitude"]) + left["neighbor"]

    right = houses.rename(columns={"key": "house_key"})
    parts = right["house_key"].str.extract(KEY_PARTS)
    right = right.assign(
        number=parts["number"],
        house_name=parts["name"],
        tile=_tiles(right["house_latitude"], right["house_longitude"]),
    )

    # How far away is the street just as it is written?
    names = right[["tile", "house_name", "house_latitude", "house_longitude"]]
    names = names.rename(columns={"house_name": "name"})
    known = left.merge(names, on=["tile", "name"])
    known["known_meters"] = meters_between(
        known["latitude"],
        known["longitude"],
        known["house_latitude"],
        known["house_longitude"],
    )
    known = known.groupby("id")["known_meters"].min()

    found = left.merge(right, on=["number", "tile"])

    found["meters"] = meters_between(
        found["latitude"],
        found["longitude"],
        found["house_latitude"],
        found["house_longitude"],
    )
    # Without a zip code, any house has another one
    other_zip_code = found["zip_code"].astype("string") != found["house_zip_code"]
    found["other_zip_code"] = other_zip_code.fillna(value=True)
    found["far"] = found["meters"] > same_house
    found = found[~found["far"] | ~found["other_zip_code"]]

    similarity = [
        _similarity(name, house_name)
        for name, house_name in zip(found["name"], found["house_name"], strict=True)
    ]
    similarity = pd.Series(similarity, index=found.index)
    # Far away, typos are not tolerated
    found = found[(similarity == 1) | (~found["far"] & (similarity >= similar_name))]

    found = found.join(known, on="id")
    found = found[~(found["known_meters"] <= found["meters"].clip(lower=same_house))]

    nearest = found.groupby("id")["far"].transform("min")
    found = found[found["far"] == nearest]

    streets = found.groupby("id")["house_name"].transform("nunique")
    found = found[streets == 1]

    found = found.assign(
        without_suffix=(
            found["key"].str.split(" ").str[0]
            != found["house_key"].str.split(" ").str[0]
        ),
    )
    found = found.sort_values(["without_suffix", "meters", "house_id"])
    found = found.drop_duplicates("id").set_index("id").sort_index()

    return found[
        [
            "house_id",
            "house_zip_code",
            "house_latitude",
            "house_longitude",
            "meters",
            "other_zip_code",
            "without_suffix",
            "house_key",
        ]
    ]


def find_streets(
    addresses: pd.DataFrame,
    houses: pd.DataFrame,
    *,
    similar_name: float,
) -> pd.DataFrame:
    """Find the street of each of the `addresses` among the `houses`.

    The street of an address is one near it whose name has a similarity
    of at least `similar_name` with the street as it is written. The house
    numbers are ignored. A street with the very same name is preferred.

    The result has the street's name and the meters to its closest house.
    The `addresses` without a street are not part of the result.
    """
    left = addresses.reset_index()[["id", "key", "latitude", "longitude"]]
    left["name"] = left["key"].str.extract(KEY_PARTS)["name"].fillna(left["key"])
    left = left.merge(pd.DataFrame({"neighbor": NEIGHBORS}), how="cross")
    left["tile"] = _tiles(left["latitude"], left["longitude"]) + left["neighbor"]

    right = houses.assign(
        street_name=houses["key"].str.extract(KEY_PARTS)["name"],
        tile=_tiles(houses["house_latitude"], houses["house_longitude"]),
    ).dropna(subset="street_name")

    pairs = left[["name", "tile"]].drop_duplicates()
    pairs = pairs.merge(right[["street_name", "tile"]].drop_duplicates(), on="tile")
    pairs = pairs[["name", "street_name"]].drop_duplicates()
    similarity = [
        _similarity(name, street_name)
        for name, street_name in zip(pairs["name"], pairs["street_name"], strict=True)
    ]
    pairs = pairs[pd.Series(similarity, index=pairs.index) >= similar_name]

    found = left.merge(pairs, on="name").merge(right, on=["street_name", "tile"])

    found["meters"] = meters_between(
        found["latitude"],
        found["longitude"],
        found["house_latitude"],
        found["house_longitude"],
    )
    found["same_name"] = found["name"] == found["street_name"]

    found = found.sort_values(["same_name", "meters"], ascending=[False, True])
    found = found.drop_duplicates("id").set_index("id").sort_index()

    return found[["street_name", "meters"]]


def geocode(queries: pd.Series, file: pathlib.Path, *, key: str) -> pd.DataFrame:
    """Ask Google Maps where the addresses in the `queries` are.

    The `file` is a cache with one line of JSON per query: Only queries
    that are not in it are sent to the Geocoding API, and each answer is
    appended to it right away. So, an interrupted run loses nothing, and
    no query is ever paid for twice.

    Args:
        queries: the texts of the addresses to look up
        file: the cache, which is created if it does not exist
        key: the API key for Google Maps

    Returns:
        a table with the index of the `queries` that describes the
        first result by Google Maps: its location, "place_id",
        "location_type", and "types", whether it is a "partial_match",
        and the number of "results"; a query without a result has
        no location

    Raises:
        RuntimeError: if Google Maps refuses a request, or if there is
            no `key` although a query is not in the `file`
    """
    answers = {}
    if file.exists():
        with file.open(encoding="utf-8") as cache:
            for line in cache:
                answer = json.loads(line)
                answers[answer["query"]] = answer["results"]

    missing = sorted(set(queries) - answers.keys())
    if missing and not key:
        msg = f"{len(missing)} queries are not in the cache and there is no key"
        raise RuntimeError(msg)

    if missing:
        file.parent.mkdir(parents=True, exist_ok=True)

        with requests.Session() as session, file.open("a", encoding="utf-8") as cache:
            for query in missing:
                response = session.get(
                    GEOCODING_URL,
                    params={
                        "address": query,
                        "region": "fr",
                        "language": "fr",
                        "key": key,
                    },
                    timeout=GEOCODING_TIMEOUT,
                )
                response.raise_for_status()
                answer = response.json()

                if answer["status"] not in {"OK", "ZERO_RESULTS"}:
                    msg = f"Google Maps answered {answer['status']!r}: "
                    msg += answer.get("error_message", "no message")
                    raise RuntimeError(msg)

                answers[query] = answer["results"]
                line = {
                    "query": query,
                    "requested_at": dt.datetime.now(dt.UTC).isoformat(),
                    "results": answer["results"],
                }
                cache.write(json.dumps(line, ensure_ascii=False) + "\n")
                cache.flush()

    first = {
        query: {
            "latitude": results[0]["geometry"]["location"]["lat"],
            "longitude": results[0]["geometry"]["location"]["lng"],
            "place_id": results[0]["place_id"],
            "location_type": results[0]["geometry"]["location_type"],
            "types": ", ".join(results[0]["types"]),
            "partial_match": results[0].get("partial_match", False),
            "results": len(results),
        }
        if results
        else {"results": 0}
        for query, results in answers.items()
    }
    columns = [
        "latitude",
        "longitude",
        "place_id",
        "location_type",
        "types",
        "partial_match",
        "results",
    ]

    return (
        pd.DataFrame.from_dict(first, orient="index", columns=columns)
        .reindex(queries)
        .set_axis(queries.index)
    )


def load_houses(folder: pathlib.Path, keys: pd.Series) -> pd.DataFrame:
    """Load the houses from the register files in the `folder`.

    Only the houses whose street and house number are among the `keys`
    are loaded, as the register has millions of houses.
    """
    houses = []

    for file in sorted(folder.glob("adresses-*.csv.gz")):
        data = _read_register(file)
        houses.append(data[data["key"].isin(keys)])

    return pd.concat(houses, ignore_index=True)


def load_houses_near(folder: pathlib.Path, addresses: pd.DataFrame) -> pd.DataFrame:
    """Load the houses from the register files in the `folder`.

    Only the houses near the `addresses` are loaded. "Near" means in the
    same tile or in one of the eight tiles around it.
    """
    tiles = _tiles(addresses["latitude"], addresses["longitude"])
    tiles = {tile + neighbor for tile in tiles.unique() for neighbor in NEIGHBORS}

    houses = []

    for file in sorted(folder.glob("adresses-*.csv.gz")):
        data = _read_register(file)
        near = _tiles(data["house_latitude"], data["house_longitude"]).isin(tiles)
        houses.append(data[near])

    return pd.concat(houses, ignore_index=True)


def make_key(street: str) -> str:
    """Make different spellings of a street with a house number equal.

    For example, "7 Rue De L'Isly" and "Rue de l'Isly 7" get the same key.
    """
    street = ZIP_AND_CITY.sub(" ", street).strip()
    if match := NUMBER_FIRST.match(street):
        number, suffix, name = match.groups()
        # The number may be repeated as in "11 Rue Saint Charles 11"
        name = re.sub(rf"[\s,]+0*{int(number)}$", "", name)
    elif match := NUMBER_LAST.match(street):
        name, number, suffix = match.groups()
        if not suffix and (start := SUFFIX_FIRST.match(name)):
            suffix, name = start.groups()
    else:
        return simplify(street)
    suffix = (suffix or "").lower()
    return f"{int(number)}{SUFFIXES.get(suffix, suffix)} {simplify(name)}"


def merged_ids(
    data: pd.DataFrame,
    by: list[str],
    *,
    keep: t.Literal["first", "last"] = "first",
) -> pd.Series:
    """Map the ID of each row to the ID of the row it is merged into.

    All rows with the same values in the `by` columns are duplicates.
    They are merged into the one with the lowest (= "first")
    or the highest (= "last") ID. The IDs are the index of the `data`.

    Missing values in the `by` columns are equal to one another.
    """
    ids = data.index.to_series()
    groups = ids.groupby([data[name] for name in by], dropna=False)
    return groups.transform("min" if keep == "first" else "max")


def meters_between(
    latitude: pd.Series,
    longitude: pd.Series,
    other_latitude: pd.Series,
    other_longitude: pd.Series,
) -> pd.Series:
    """Calculate the air distances between two locations in meters."""
    north = latitude - other_latitude
    east = (longitude - other_longitude) * np.cos(np.radians(latitude))
    return METERS_PER_DEGREE * np.hypot(north, east)


def simplify(name: str) -> str:
    """Make different spellings of a street's name equal."""
    name = unicodedata.normalize("NFKD", name.translate(LIGATURES))
    name = name.encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", name.lower())
    words = [ORDINAL.sub(r"\1", word) for word in words]
    words = [NUMBERS.get(word, word) for word in words]
    words = [ABBREVIATIONS.get(word, word) for word in words]
    return " ".join(word for word in words if word not in ARTICLES)


def to_local_time(column: pd.Series) -> pd.Series:
    """Convert timestamps from UTC to Europe/Paris and strip the microseconds."""
    return (
        column.dt.tz_localize("UTC")
        .dt.tz_convert("Europe/Paris")
        .dt.tz_localize(None)
        .dt.floor("s")
    )


def without_accents(column: pd.Series) -> pd.Series:
    """Replace accented letters with plain ones and drop other non-ASCII symbols."""
    return (
        column.str.translate(LIGATURES)
        .str.normalize("NFKD")
        .str.encode("ascii", errors="ignore")
        .str.decode("ascii")
        .astype("string")
    )


def without_suffix(key: str) -> str:
    """Remove the suffix of the house number from a `key`.

    For example, "6bis rue capucins" becomes "6 rue capucins".
    """
    return re.sub(r"^(\d+)[a-z]+ ", r"\1 ", key)
