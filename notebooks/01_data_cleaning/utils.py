"""Helpers used by several of the data cleaning notebooks."""

import hashlib

import pandas as pd


def checksum(data: pd.DataFrame) -> str:
    """Calculate the SHA256 checksum of all values in the `data`.

    Two `pd.DataFrame`s have the same checksum only if they have the same
    index, columns, and values. So, a notebook can verify that it still
    comes to the exact same result when it is run again.
    """
    return hashlib.sha256(data.to_json(date_format="iso").encode()).hexdigest()
