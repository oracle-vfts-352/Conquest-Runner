"""Builders for worker tests: routes around Kobe and SQS message bodies."""

from __future__ import annotations

import base64
import gzip
import itertools
import json
import math
from datetime import UTC, datetime, timedelta

import shapely

from validation import KOBE_CRS, Projector, Sample

START = datetime(2026, 12, 2, 9, 0, 0, tzinfo=UTC)
KOBE = (135.19, 34.69)
PROJECTOR = Projector(KOBE_CRS)
ORIGIN_X, ORIGIN_Y = PROJECTOR.to_metres(shapely.Point(*KOBE)).coords[0]


def rectangle(x: float, y: float, width: float, height: float):
    """Waypoints (metres from the Kobe centre) of a closed rectangle."""
    return [(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)]


def make_samples(waypoints, step_m: float = 20.0, speed_mps: float = 4.0):
    path = []
    for (x1, y1), (x2, y2) in itertools.pairwise(waypoints):
        count = max(1, round(math.dist((x1, y1), (x2, y2)) / step_m))
        for i in range(count):
            path.append((x1 + (x2 - x1) * i / count, y1 + (y2 - y1) * i / count))
    path.append(waypoints[-1])
    samples = []
    for index, (x, y) in enumerate(path):
        lon, lat = PROJECTOR.to_wgs84(shapely.Point(ORIGIN_X + x, ORIGIN_Y + y)).coords[
            0
        ]
        when = START + timedelta(seconds=index * step_m / speed_mps)
        samples.append(Sample(lat, lon, when, 10.0))
    return samples


def message_body(capture_id: str, player_id: str, samples) -> str:
    route = [
        {
            "latitude": s.latitude,
            "longitude": s.longitude,
            "timestamp": s.timestamp.isoformat().replace("+00:00", "Z"),
            "accuracyMeters": s.accuracy_meters,
        }
        for s in samples
    ]
    raw = json.dumps({"route": route}, separators=(",", ":")).encode("utf-8")
    packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode("ascii")
    return json.dumps(
        {
            "schemaVersion": 1,
            "captureId": capture_id,
            "playerId": player_id,
            "route": {"encoding": "gzip+base64", "data": packed},
        },
        separators=(",", ":"),
    )


def capture_id(number: int) -> str:
    return f"capture_{number:032x}"
