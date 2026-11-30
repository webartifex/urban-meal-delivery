"""Seasonal-trend decomposition procedure based on LOESS (STL).

This module defines a `stl()` function that wraps R's STL decomposition function
using the `rpy2` library.
"""

import math

import pandas as pd
from rpy2 import robjects
from rpy2.robjects import pandas2ri


def stl(  # noqa:C901,PLR0912,PLR0913,PLR0915
    time_series: pd.Series,
    *,
    frequency: int,
    ns: int,
    nt: int | None = None,
    nl: int | None = None,
    ds: int = 0,
    dt: int = 1,
    dl: int = 1,
    js: int | None = None,
    jt: int | None = None,
    jl: int | None = None,
    ni: int = 2,
    no: int = 0,
) -> pd.DataFrame:
    """Decompose a time series into seasonal, trend, and residual components.

    This is a Python wrapper around the corresponding R function.

    Further info on the STL method:
        https://www.nniiem.ru/file/news/2016/stl-statistical-model.pdf
        https://otexts.com/fpp2/stl.html

    Further info on the R's "stl" function:
        https://www.rdocumentation.org/packages/stats/versions/3.6.2/topics/stl

    Args:
        time_series: time series with a `DateTime` based index;
            must not contain `NaN` values
        frequency: frequency of the observations in the `time_series`
        ns: smoothing parameter for the seasonal component
            (= window size of the seasonal smoother);
            must be odd and `>= 7` so that the seasonal component is smooth;
            the greater `ns`, the smoother the seasonal component;
            so, this is a hyper-parameter optimized in accordance with the application
        nt: smoothing parameter for the trend component
            (= window size of the trend smoother);
            must be odd and `>= (1.5 * frequency) / [1 - (1.5 / ns)]`;
            the latter threshold is the default value;
            the greater `nt`, the smoother the trend component
        nl: smoothing parameter for the low-pass filter;
            must be odd and `>= frequency`;
            the least odd number `>= frequency` is the default
        ds: degree of locally fitted polynomial in seasonal smoothing;
            must be `0` or `1`
        dt: degree of locally fitted polynomial in trend smoothing;
            must be `0` or `1`
        dl: degree of locally fitted polynomial in low-pass smoothing;
            must be `0` or `1`
        js: number of steps by which the seasonal smoother skips ahead
            and then linearly interpolates between observations;
            if set to `1`, the smoother is evaluated at all points;
            to make the STL decomposition faster, increase this value;
            by default, `js` is the smallest integer `>= 0.1 * ns`
        jt: number of steps by which the trend smoother skips ahead
            and then linearly interpolates between observations;
            if set to `1`, the smoother is evaluated at all points;
            to make the STL decomposition faster, increase this value;
            by default, `jt` is the smallest integer `>= 0.1 * nt`
        jl: number of steps by which the low-pass smoother skips ahead
            and then linearly interpolates between observations;
            if set to `1`, the smoother is evaluated at all points;
            to make the STL decomposition faster, increase this value;
            by default, `jl` is the smallest integer `>= 0.1 * nl`
        ni: number of iterations of the inner loop that updates the
            seasonal and trend components;
            usually, a low value (e.g., `2`) suffices
        no: number of iterations of the outer loop that handles outliers;
            also known as the "robustness" loop;
            if no outliers need to be handled, set `no=0`;
            otherwise, `no=5` or `no=10` combined with `ni=1` is a good choice

    Returns:
        result: a DataFrame with three columns ("seasonal", "trend", and "residual")
            providing time series of the individual components

    Raises:
        ValueError: some argument does not adhere to the specifications above
    """
    # Validate all arguments and set default values.

    if time_series.isna().any():
        msg = "`time_series` must not contain `NaN` values"
        raise ValueError(msg)

    if ns % 2 == 0 or ns < 7:
        msg = "`ns` must be odd and `>= 7`"
        raise ValueError(msg)

    default_nt = math.ceil((1.5 * frequency) / (1 - (1.5 / ns)))
    if nt is not None:
        if nt % 2 == 0 or nt < default_nt:
            msg = (
                "`nt` must be odd and `>= (1.5 * frequency) / [1 - (1.5 / ns)]`, "
                f"which is {default_nt}"
            )
            raise ValueError(msg)
    else:
        nt = default_nt
        if nt % 2 == 0:  # pragma: no cover => hard to construct edge case
            nt += 1

    if nl is not None:
        if nl % 2 == 0 or nl < frequency:
            msg = "`nl` must be odd and `>= frequency`"
            raise ValueError(msg)
    elif frequency % 2 == 0:
        nl = frequency + 1
    else:  # pragma: no cover => hard to construct edge case
        nl = frequency

    if ds not in {0, 1}:
        msg = "`ds` must be either `0` or `1`"
        raise ValueError(msg)
    if dt not in {0, 1}:
        msg = "`dt` must be either `0` or `1`"
        raise ValueError(msg)
    if dl not in {0, 1}:
        msg = "`dl` must be either `0` or `1`"
        raise ValueError(msg)

    if js is not None:
        if js <= 0:
            msg = "`js` must be positive"
            raise ValueError(msg)
    else:
        js = math.ceil(ns / 10)

    if jt is not None:
        if jt <= 0:
            msg = "`jt` must be positive"
            raise ValueError(msg)
    else:
        jt = math.ceil(nt / 10)

    if jl is not None:
        if jl <= 0:
            msg = "`jl` must be positive"
            raise ValueError(msg)
    else:
        jl = math.ceil(nl / 10)

    if ni <= 0:
        msg = "`ni` must be positive"
        raise ValueError(msg)

    if no < 0:
        msg = "`no` must be non-negative"
        raise ValueError(msg)
    robust = no > 0

    # Initialize R only if it is actually used.
    # For example, the nox session "ci-tests-fast" does not use it.
    from velofy import init_r  # noqa:F401,PLC0415

    # Re-seed R every time it is used to ensure reproducibility.
    robjects.r("set.seed(42)")

    # Call the STL function in R.
    ts = robjects.r["ts"](pandas2ri.py2rpy(time_series), frequency=frequency)
    result = robjects.r["stl"](
        ts,
        ns,
        ds,
        nt,
        dt,
        nl,
        dl,
        js,
        jt,
        jl,
        robust,
        ni,
        no,
    )

    # Unpack the result to a `pd.DataFrame`.
    result = pandas2ri.rpy2py(result[0])
    result = pd.DataFrame(
        data={
            "seasonal": result[:, 0],
            "trend": result[:, 1],
            "residual": result[:, 2],
        },
        index=time_series.index,
    )

    return result.round(5)
