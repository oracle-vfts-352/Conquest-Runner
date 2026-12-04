"""GPS routes for the tests, as the app sends them (a list of sample dictionaries).

All the numbers are FAKE test data around the centre of Kobe. The limits they meet
or break come from docs/GAME_RULES.md and backend/worker/validation.py.
"""

from __future__ import annotations

import itertools
import math
from datetime import datetime, timedelta

KOBE_LON = 135.19
KOBE_LAT = 34.69


def _degrees(east_m: float, north_m: float) -> tuple[float, float]:
    dlat = north_m / 111_320.0
    dlon = east_m / (111_320.0 * math.cos(math.radians(KOBE_LAT)))
    return dlon, dlat


def walk(
    points_m: list[tuple[float, float]],
    now: datetime,
    *,
    step_seconds: float,
    east_m: float = 0.0,
    north_m: float = 0.0,
) -> list[dict]:
    """Samples for points given in metres from the Kobe centre.

    The walk ends one minute before `now`, so the timestamps are in the past.
    """
    start = now - timedelta(seconds=len(points_m) * step_seconds + 60)
    samples = []
    for index, (x, y) in enumerate(points_m):
        dlon, dlat = _degrees(x + east_m, y + north_m)
        when = start + timedelta(seconds=index * step_seconds)
        samples.append(
            {
                "latitude": round(KOBE_LAT + dlat, 7),
                "longitude": round(KOBE_LON + dlon, 7),
                "timestamp": when.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "accuracyMeters": 10.0,
            }
        )
    return samples


def _path(corners: list[tuple[float, float]], step_m: float):
    points: list[tuple[float, float]] = []
    for (x1, y1), (x2, y2) in itertools.pairwise(corners):
        count = max(1, round(math.dist((x1, y1), (x2, y2)) / step_m))
        for i in range(count):
            points.append((x1 + (x2 - x1) * i / count, y1 + (y2 - y1) * i / count))
    points.append(corners[-1])
    return points


def square(
    now: datetime,
    *,
    east_m: float = 0.0,
    north_m: float = 0.0,
    side_m: float = 300.0,
    step_m: float = 5.0,
    speed_mps: float = 2.5,
) -> list[dict]:
    """A closed square walk. The default is 90,000 m2 at 2.5 m/s, which passes
    every worker rule with a wide margin."""
    corners = [(0, 0), (side_m, 0), (side_m, side_m), (0, side_m), (0, 0)]
    return walk(
        _path(corners, step_m),
        now,
        step_seconds=step_m / speed_mps,
        east_m=east_m,
        north_m=north_m,
    )


def too_fast(now: datetime) -> list[dict]:
    """The same square at 12 m/s (the limit is 8 m/s) for the whole walk."""
    return square(now, step_m=12.0, speed_mps=12.0)


def not_closed(now: datetime) -> list[dict]:
    """Two sides of a square: 600 m long, but the start and the end are 424 m apart."""
    corners = [(0, 0), (300, 0), (300, 300)]
    return walk(_path(corners, 5.0), now, step_seconds=2.0)


def too_short(now: datetime) -> list[dict]:
    """Four samples within a few metres."""
    return walk([(0, 0), (2, 0), (2, 2), (0, 2)], now, step_seconds=1.0)


def outside_area(now: datetime) -> list[dict]:
    """A good square, 60 km north of the Kobe centre (outside the Kobe rectangle)."""
    return square(now, north_m=60_000.0)
