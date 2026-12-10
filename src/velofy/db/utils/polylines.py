"""Encode and decode polylines with Google's algorithm.

See:
    https://developers.google.com/maps/documentation/utilities/polylinealgorithm
"""

import collections.abc as cabc
import itertools


# Coordinates are stored as integers with 5 decimals
_PRECISION = 100_000

# Each character carries 5 bits of a value, offset to be printable
_CHUNK_BITS = 5
_CHUNK_MASK = 0b11111
_CONTINUATION_BIT = 0b100000
_OFFSET = 63


def encode_polyline(points: cabc.Iterable[tuple[float, float]]) -> str:
    """Encode latitude-longitude pairs as a polyline.

    The coordinates are rounded to 5 decimals (= about 1 m).

    Args:
        points: the latitude-longitude pairs along the polyline

    Returns:
        the encoded polyline

    Example:
        >>> encode_polyline([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])
        '_p~iF~ps|U_ulLnnqC_mqNvxq`@'
    """
    chars = []
    previous = (0, 0)

    for latitude, longitude in points:
        current = (round(latitude * _PRECISION), round(longitude * _PRECISION))

        # Each coordinate is stored as the difference to the previous point
        for delta in (current[0] - previous[0], current[1] - previous[1]):
            value = ~(delta << 1) if delta < 0 else delta << 1

            while value >= _CONTINUATION_BIT:
                chars.append(chr((_CONTINUATION_BIT | (value & _CHUNK_MASK)) + _OFFSET))
                value >>= _CHUNK_BITS

            chars.append(chr(value + _OFFSET))

        previous = current

    return "".join(chars)


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a polyline into latitude-longitude pairs.

    Args:
        encoded: the polyline as returned by Google Maps

    Returns:
        the latitude-longitude pairs along the polyline

    Raises:
        ValueError: if `encoded` contains an invalid character
            or ends in the middle of a point

    Example:
        >>> decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
        [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    """
    deltas = []
    value = shift = 0

    for char in encoded:
        chunk = ord(char) - _OFFSET
        if not 0 <= chunk < 2 * _CONTINUATION_BIT:
            msg = f"invalid character {char!r} in the polyline"
            raise ValueError(msg)

        value |= (chunk & _CHUNK_MASK) << shift
        shift += _CHUNK_BITS

        # Without the continuation bit, the chunk is a value's last one
        if not chunk & _CONTINUATION_BIT:
            deltas.append(~(value >> 1) if value & 1 else value >> 1)
            value = shift = 0

    if shift or len(deltas) % 2:
        msg = "the polyline ends in the middle of a point"
        raise ValueError(msg)

    points = []
    latitude = longitude = 0

    for delta_latitude, delta_longitude in itertools.batched(deltas, 2, strict=True):
        latitude += delta_latitude
        longitude += delta_longitude
        points.append((latitude / _PRECISION, longitude / _PRECISION))

    return points
