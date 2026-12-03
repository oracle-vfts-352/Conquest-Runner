"""Authoritative route validation for the capture worker. No AWS, no I/O.

Rules come from the coordinator's decisions of 2026-12-02 and docs/GAME_RULES.md.
Values marked PROVISIONAL are not final and may change after tests with real
GPS recordings. Every limit lives in ValidationConfig so nothing is hardcoded in
two places.

Order of checks:
1. Every sample is checked: coordinates, strictly increasing timestamps, and
   accuracy (present, finite, greater than 0). A bad sample rejects the whole
   submission.
2. Samples with accuracy worse than the cutoff (50 m) are ignored. They do not
   reject the capture by themselves.
3. Everything else is checked again on the samples that are left: area bounds,
   count, distance, elapsed time, gaps, speed, loop closure, and the polygon.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import shapely
from shapely.geometry import Polygon

from territory import GeometryConfig, GeometryError, Projector, route_to_polygon

# Decision (2026-12-02): the MVP is limited to Kobe, Japan. Stored coordinates
# stay WGS84. Geometry runs in a local projected CRS. JGD2011 / Japan Plane
# Rectangular CS V (EPSG:6673) measured an area error of at most 0.014% over
# Kobe, against 0.08% for UTM 53N (checked against a geodesic calculation).
# Accepted for the MVP on 2026-12-03. The CRS definition and the area-error check
# are kept in tests/test_crs.py.
KOBE_CRS = "EPSG:6673"

# An APPROXIMATE rectangle around the city of Kobe as (min_lon, min_lat,
# max_lon, max_lat). It is NOT the municipal boundary and must not be described as
# such. It stays for the MVP; an official boundary polygon is deferred until after
# the AWS integration (coordinator, 2026-12-03). Only `_inside` below would need to
# change.
KOBE_BOUNDS = (134.85, 34.50, 135.45, 35.05)


# Rejection codes (stable strings for the capture `error.code` field).
INVALID_SAMPLE = "INVALID_SAMPLE"
INVALID_TIMESTAMPS = "INVALID_TIMESTAMPS"
INVALID_ACCURACY = "INVALID_ACCURACY"
OUTSIDE_SUPPORTED_AREA = "OUTSIDE_SUPPORTED_AREA"
TOO_FEW_VALID_SAMPLES = "TOO_FEW_VALID_SAMPLES"
ROUTE_TOO_SHORT = "ROUTE_TOO_SHORT"
ROUTE_TOO_BRIEF = "ROUTE_TOO_BRIEF"
GPS_GAP_TOO_LONG = "GPS_GAP_TOO_LONG"
SPEED_NOT_PLAUSIBLE = "SPEED_NOT_PLAUSIBLE"
ROUTE_NOT_CLOSED = "ROUTE_NOT_CLOSED"
POLYGON_TOO_SMALL = "POLYGON_TOO_SMALL"


# docs/API_CONTRACT.md section 6.2 lists the codes a client may see in `error.code`.
# The worker keeps finer internal reasons (for logs and tests) and maps each one
# to a contract code. The codes marked NEW are proposals that need agreement.
CONTRACT_CODE = {
    INVALID_SAMPLE: "GPS_DATA_INSUFFICIENT",
    INVALID_TIMESTAMPS: "GPS_DATA_INSUFFICIENT",
    INVALID_ACCURACY: "GPS_DATA_INSUFFICIENT",
    TOO_FEW_VALID_SAMPLES: "GPS_DATA_INSUFFICIENT",
    GPS_GAP_TOO_LONG: "GPS_DATA_INSUFFICIENT",
    ROUTE_TOO_SHORT: "ROUTE_TOO_SHORT",
    ROUTE_TOO_BRIEF: "ROUTE_TOO_SHORT",  # meaning widened: distance or duration
    ROUTE_NOT_CLOSED: "LOOP_NOT_CLOSED",
    POLYGON_TOO_SMALL: "AREA_TOO_SMALL",
    OUTSIDE_SUPPORTED_AREA: "OUTSIDE_SUPPORTED_AREA",  # NEW
    SPEED_NOT_PLAUSIBLE: "SPEED_NOT_PLAUSIBLE",  # NEW
    "POLYGON_INVALID": "INVALID_ROUTE",
    "POLYGON_TOO_FEW_POINTS": "INVALID_ROUTE",
    "POLYGON_NO_AREA": "INVALID_ROUTE",
    "TOO_MANY_AFFECTED_TERRITORIES": "TOO_MANY_AFFECTED_TERRITORIES",  # NEW
}


def contract_code(code: str) -> str:
    """Return the client-facing error code for an internal reason code."""
    return CONTRACT_CODE.get(code, "CAPTURE_PROCESSING_FAILED")


class RouteRejected(Exception):
    """The route breaks a game or validation rule. Carries a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Sample:
    """One GPS sample as the worker receives it."""

    latitude: float
    longitude: float
    timestamp: datetime  # timezone-aware, UTC
    accuracy_meters: float | None


@dataclass(frozen=True)
class ValidationConfig:
    """Thresholds from docs/GAME_RULES.md section 3 (all configurable)."""

    crs: str = KOBE_CRS
    bounds: tuple[float, float, float, float] = KOBE_BOUNDS
    min_samples: int = 4
    min_distance_m: float = 200.0
    min_elapsed_s: float = 60.0
    max_gap_s: float = 30.0
    max_accuracy_m: float = 50.0
    max_start_end_separation_m: float = (
        50.0  # decision 2026-12-02 (rules doc said 30 m)
    )
    min_polygon_area_m2: float = 1000.0
    max_speed_mps: float = 8.0
    # PROVISIONAL: a run of fast segments counts as "sustained" after this many seconds.
    # One or two fast segments (a GPS spike) do not reject the route by themselves.
    sustained_speed_window_s: float = 10.0


@dataclass(frozen=True)
class ValidatedRoute:
    """A route that passed every check."""

    samples: list[Sample]  # the samples that were kept, in time order
    ignored_samples: int  # samples dropped for poor accuracy
    distance_m: float
    elapsed_s: float
    polygon: Polygon  # in metres, in the CRS of the config


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _check_sample(sample: Sample, index: int) -> None:
    if not (_is_finite_number(sample.latitude) and -90 <= sample.latitude <= 90):
        raise RouteRejected(INVALID_SAMPLE, f"Sample {index} has an invalid latitude.")
    if not (_is_finite_number(sample.longitude) and -180 <= sample.longitude <= 180):
        raise RouteRejected(INVALID_SAMPLE, f"Sample {index} has an invalid longitude.")
    if not isinstance(sample.timestamp, datetime) or sample.timestamp.tzinfo is None:
        raise RouteRejected(INVALID_SAMPLE, f"Sample {index} has an invalid timestamp.")
    accuracy = sample.accuracy_meters
    if not (_is_finite_number(accuracy) and accuracy > 0):  # type: ignore[operator]
        raise RouteRejected(
            INVALID_ACCURACY,
            f"Sample {index} accuracy must be present, finite, and greater than 0.",
        )


def _inside(bounds: tuple[float, float, float, float], sample: Sample) -> bool:
    min_lon, min_lat, max_lon, max_lat = bounds
    return (
        min_lon <= sample.longitude <= max_lon and min_lat <= sample.latitude <= max_lat
    )


def _check_sustained_speed(
    times: list[float], points: list[tuple[float, float]], config: ValidationConfig
) -> None:
    """Reject only a SUSTAINED run of segments faster than the limit.

    A single spike, or a short fast stretch, is tolerated here. The overall
    average speed is checked separately.
    """
    run_seconds = 0.0
    for index in range(1, len(points)):
        seconds = times[index] - times[index - 1]
        metres = math.dist(points[index - 1], points[index])
        if metres / seconds > config.max_speed_mps:
            run_seconds += seconds
            if run_seconds >= config.sustained_speed_window_s:
                raise RouteRejected(
                    SPEED_NOT_PLAUSIBLE,
                    "The route moves faster than a plausible running speed for too long.",
                )
        else:
            run_seconds = 0.0


def validate_route(
    samples: Sequence[Sample], config: ValidationConfig | None = None
) -> ValidatedRoute:
    """Validate a submitted route and return the data the worker needs.

    Raises RouteRejected. Nothing else is changed by this function.
    """
    config = config or ValidationConfig()

    for index, sample in enumerate(samples):
        _check_sample(sample, index)
    for index in range(1, len(samples)):
        if samples[index].timestamp <= samples[index - 1].timestamp:
            raise RouteRejected(
                INVALID_TIMESTAMPS, "Timestamps must be strictly increasing."
            )

    kept = [s for s in samples if s.accuracy_meters <= config.max_accuracy_m]  # type: ignore[operator]
    ignored = len(samples) - len(kept)

    if len(kept) < config.min_samples:
        raise RouteRejected(
            TOO_FEW_VALID_SAMPLES,
            f"Only {len(kept)} samples remain after ignoring poor accuracy; "
            f"at least {config.min_samples} are needed.",
        )
    if not all(_inside(config.bounds, s) for s in kept):
        raise RouteRejected(
            OUTSIDE_SUPPORTED_AREA, "The route is outside the supported area."
        )

    projector = Projector(config.crs)
    points = [
        projector.to_metres(shapely.Point(s.longitude, s.latitude)).coords[0]
        for s in kept
    ]
    first_time = kept[0].timestamp
    times = [(s.timestamp - first_time).total_seconds() for s in kept]

    elapsed = times[-1]
    if elapsed < config.min_elapsed_s:
        raise RouteRejected(ROUTE_TOO_BRIEF, "The route took too little time.")

    for index in range(1, len(kept)):
        if times[index] - times[index - 1] > config.max_gap_s:
            raise RouteRejected(
                GPS_GAP_TOO_LONG, "There is too long a gap between GPS samples."
            )

    distance = sum(math.dist(points[i - 1], points[i]) for i in range(1, len(points)))
    if distance < config.min_distance_m:
        raise RouteRejected(ROUTE_TOO_SHORT, "The route distance is too short.")

    if distance / elapsed > config.max_speed_mps:
        raise RouteRejected(
            SPEED_NOT_PLAUSIBLE, "The average speed is not plausible for running."
        )
    _check_sustained_speed(times, points, config)

    if math.dist(points[0], points[-1]) > config.max_start_end_separation_m:
        raise RouteRejected(
            ROUTE_NOT_CLOSED, "The route does not end close enough to where it started."
        )

    try:
        polygon = route_to_polygon(
            [(s.longitude, s.latitude) for s in kept],
            projector,
            GeometryConfig(crs=config.crs),
        )
    except GeometryError as error:
        raise RouteRejected(error.code, error.message) from error
    if polygon.area < config.min_polygon_area_m2:
        raise RouteRejected(POLYGON_TOO_SMALL, "The captured area is too small.")

    return ValidatedRoute(kept, ignored, distance, elapsed, polygon)
