"""Test the polyline utilities."""

import pytest

from velofy.db import utils


# The example in Google's documentation of the algorithm
POINTS = ((38.5, -120.2), (40.7, -120.95), (43.252, -126.453))
ENCODED = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


class TestEncodePolyline:
    """Test the `encode_polyline()` function."""

    def test_documented_example(self):
        """Encode the example in Google's documentation."""
        assert utils.encode_polyline(POINTS) == ENCODED

    def test_no_points(self):
        """An empty polyline has no characters."""
        assert not utils.encode_polyline([])

    def test_round_to_five_decimals(self):
        """Coordinates are rounded to 5 decimals."""
        assert utils.encode_polyline([(38.500001, -120.199999)]) == ENCODED[:10]


class TestDecodePolyline:
    """Test the `decode_polyline()` function."""

    def test_documented_example(self):
        """Decode the example in Google's documentation."""
        assert utils.decode_polyline(ENCODED) == list(POINTS)

    def test_no_characters(self):
        """An empty polyline has no points."""
        assert not utils.decode_polyline("")

    def test_round_trip(self):
        """Decoding reverses encoding for coordinates with 5 decimals."""
        points = [
            (48.85661, 2.35222),
            (48.8566, 2.35),
            (48.86, 2.3),
            (48.80001, 2.29999),
        ]

        assert utils.decode_polyline(utils.encode_polyline(points)) == points

    def test_invalid_character(self):
        """Characters outside the encoding's range are rejected."""
        with pytest.raises(ValueError, match="invalid character"):
            utils.decode_polyline(ENCODED + " ")

    @pytest.mark.parametrize("cut", [4, 5, 8])
    def test_truncated(self, cut):
        """A polyline must not end in the middle of a value or a point."""
        with pytest.raises(ValueError, match="middle of a point"):
            utils.decode_polyline(ENCODED[:cut])
