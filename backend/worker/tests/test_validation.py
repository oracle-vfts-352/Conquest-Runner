"""Tests for route validation. They need no AWS and no network."""

import itertools
import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
import shapely

import territory
import validation
from validation import (
    RouteRejected,
    Sample,
    ValidationConfig,
    validate_route,
)

CONFIG = ValidationConfig()
START = datetime(2026, 12, 2, 9, 0, 0, tzinfo=UTC)
KOBE = (135.19, 34.69)
PROJECTOR = validation.Projector(CONFIG.crs)
CENTER_X, CENTER_Y = PROJECTOR.to_metres(shapely.Point(*KOBE)).coords[0]
SQUARE = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]


def make_route(
    waypoints_m=SQUARE,
    step_m: float = 20.0,
    speed_mps: float = 4.0,
    accuracy: float = 10.0,
    origin=(CENTER_X, CENTER_Y),
):
    """Samples along a path of waypoints (metres), one sample every step_m."""
    path = []
    for (x1, y1), (x2, y2) in itertools.pairwise(waypoints_m):
        length = math.dist((x1, y1), (x2, y2))
        count = max(1, round(length / step_m))
        for i in range(count):
            path.append((x1 + (x2 - x1) * i / count, y1 + (y2 - y1) * i / count))
    path.append(waypoints_m[-1])
    samples = []
    for index, (x, y) in enumerate(path):
        lon, lat = PROJECTOR.to_wgs84(
            shapely.Point(origin[0] + x, origin[1] + y)
        ).coords[0]
        seconds = index * step_m / speed_mps
        samples.append(Sample(lat, lon, START + timedelta(seconds=seconds), accuracy))
    return samples


def code_of(samples, config=CONFIG) -> str:
    with pytest.raises(RouteRejected) as caught:
        validate_route(samples, config)
    return caught.value.code


# --- a good route ---------------------------------------------------------------


def test_valid_square_route_passes():
    result = validate_route(make_route())
    assert result.distance_m == pytest.approx(400, rel=0.01)
    assert result.elapsed_s == pytest.approx(100)
    assert result.polygon.area == pytest.approx(10_000, rel=0.01)
    assert result.ignored_samples == 0
    assert len(result.samples) == 21


def test_route_ending_within_50_m_of_start_is_closed_automatically():
    waypoints = [
        (0, 0),
        (100, 0),
        (100, 100),
        (0, 100),
        (0, 40),
    ]  # ends 40 m from start
    assert validate_route(make_route(waypoints)).polygon.is_valid


def test_route_ending_more_than_50_m_from_start_is_rejected():
    waypoints = [
        (0, 0),
        (100, 0),
        (100, 100),
        (0, 100),
        (0, 40 - 20 + 80),
    ]  # 100 m away
    waypoints = [(0, 0), (100, 0), (100, 100), (0, 100)]
    assert code_of(make_route(waypoints)) == validation.ROUTE_NOT_CLOSED


# --- accuracy ---------------------------------------------------------------------


@pytest.mark.parametrize("bad", [None, 0, 0.0, -1.0, float("nan"), float("inf"), "5"])
def test_missing_or_invalid_accuracy_rejects_the_submission(bad):
    samples = make_route()
    samples[5] = replace(samples[5], accuracy_meters=bad)
    assert code_of(samples) == validation.INVALID_ACCURACY


def test_sample_worse_than_50_m_is_ignored_not_rejected():
    samples = make_route()
    samples[3] = replace(samples[3], accuracy_meters=80.0)
    result = validate_route(samples)
    assert result.ignored_samples == 1
    assert len(result.samples) == 20


def test_accuracy_of_exactly_50_m_is_kept():
    samples = make_route()
    samples[3] = replace(samples[3], accuracy_meters=50.0)
    assert validate_route(samples).ignored_samples == 0


def test_ignoring_samples_can_make_the_route_fail_afterwards():
    samples = make_route()
    for index in range(6, 16):  # ten bad samples in a row: a gap of 55 s remains
        samples[index] = replace(samples[index], accuracy_meters=80.0)
    assert code_of(samples) == validation.GPS_GAP_TOO_LONG


def test_too_few_good_samples_left():
    samples = [replace(s, accuracy_meters=80.0) for s in make_route()]
    samples[0] = replace(samples[0], accuracy_meters=10.0)
    assert code_of(samples) == validation.TOO_FEW_VALID_SAMPLES


def test_distance_is_recalculated_after_filtering():
    # Remove the whole second side with bad accuracy: the rest is too short.
    samples = make_route()
    for index in range(5, 11):
        samples[index] = replace(samples[index], accuracy_meters=80.0)
    assert code_of(samples) in {validation.GPS_GAP_TOO_LONG, validation.ROUTE_TOO_SHORT}


# --- sample checks ----------------------------------------------------------------


def test_latitude_out_of_range_is_rejected():
    samples = make_route()
    samples[2] = replace(samples[2], latitude=91.0)
    assert code_of(samples) == validation.INVALID_SAMPLE


def test_non_finite_longitude_is_rejected():
    samples = make_route()
    samples[2] = replace(samples[2], longitude=float("nan"))
    assert code_of(samples) == validation.INVALID_SAMPLE


def test_timestamp_without_timezone_is_rejected():
    samples = make_route()
    samples[2] = replace(
        samples[2], timestamp=samples[2].timestamp.replace(tzinfo=None)
    )
    assert code_of(samples) == validation.INVALID_SAMPLE


@pytest.mark.parametrize("delta", [0, -5])
def test_equal_or_decreasing_timestamps_are_rejected(delta):
    samples = make_route()
    samples[4] = replace(
        samples[4], timestamp=samples[3].timestamp + timedelta(seconds=delta)
    )
    assert code_of(samples) == validation.INVALID_TIMESTAMPS


# --- area, distance, time, speed ---------------------------------------------------


def test_route_outside_kobe_is_rejected():
    tokyo = make_route()
    shifted = [replace(s, longitude=s.longitude + 4.5) for s in tokyo]  # about Tokyo
    assert code_of(shifted) == validation.OUTSIDE_SUPPORTED_AREA


def test_route_that_takes_less_than_60_seconds_is_rejected():
    assert code_of(make_route(speed_mps=7.4)) == validation.ROUTE_TOO_BRIEF


def test_route_shorter_than_200_m_is_rejected():
    short = [(0, 0), (37, 0), (37, 37), (0, 37), (0, 0)]  # 148 m, area 1369 m2
    assert code_of(make_route(short, speed_mps=2.0)) == validation.ROUTE_TOO_SHORT


def test_gap_longer_than_30_seconds_is_rejected():
    samples = make_route()
    for index in range(len(samples) - 1, 10, -1):
        samples[index] = replace(
            samples[index], timestamp=samples[index].timestamp + timedelta(seconds=40)
        )
    assert code_of(samples) == validation.GPS_GAP_TOO_LONG


def test_average_speed_above_8_mps_is_rejected():
    fast = [(0, 0), (140, 0), (140, 140), (0, 140), (0, 0)]  # 560 m
    assert code_of(make_route(fast, speed_mps=8.6)) == validation.SPEED_NOT_PLAUSIBLE


def test_one_gps_spike_does_not_reject_a_good_route():
    samples = make_route()
    # One segment of 1 s for 20 m (20 m/s); the rest of the route is shifted
    # later by 4 s to keep the total elapsed time sensible.
    for index in range(5, len(samples)):
        samples[index] = replace(
            samples[index], timestamp=samples[index].timestamp - timedelta(seconds=4)
        )
    assert validate_route(samples).polygon.is_valid


def test_sustained_speed_above_the_limit_is_rejected():
    samples = make_route()
    # Samples 0..10 (200 m) are squeezed into 10 s: a run of 20 m/s for 10 s.
    for index in range(1, 11):
        samples[index] = replace(
            samples[index], timestamp=START + timedelta(seconds=index)
        )
    for index in range(11, len(samples)):
        samples[index] = replace(
            samples[index], timestamp=START + timedelta(seconds=10 + (index - 10) * 5)
        )
    assert code_of(samples) == validation.SPEED_NOT_PLAUSIBLE


# --- polygon -----------------------------------------------------------------------


def test_route_crossing_itself_is_rejected():
    bow_tie = [(0, 0), (100, 100), (100, 0), (0, 100), (0, 0)]
    assert code_of(make_route(bow_tie)) == territory.POLYGON_INVALID


def test_polygon_smaller_than_1000_m2_is_rejected():
    thin = [(0, 0), (95, 0), (95, 5), (0, 5), (0, 0)]  # 200 m route, 475 m2
    assert code_of(make_route(thin, speed_mps=2.5)) == validation.POLYGON_TOO_SMALL


def test_samples_are_not_changed_by_validation():
    samples = make_route()
    copy = list(samples)
    validate_route(samples)
    assert samples == copy


def test_every_rejection_code_maps_to_a_contract_code():
    internal = [
        value
        for name, value in vars(validation).items()
        if name.isupper() and isinstance(value, str) and value == name
    ]
    internal += [
        territory.POLYGON_INVALID,
        territory.POLYGON_TOO_FEW_POINTS,
        territory.POLYGON_NO_AREA,
        territory.TOO_MANY_AFFECTED_TERRITORIES,
    ]
    for code in internal:
        assert code in validation.CONTRACT_CODE, code


def test_unknown_or_internal_failures_map_to_processing_failed():
    assert (
        validation.contract_code(territory.RESULT_INVALID)
        == "CAPTURE_PROCESSING_FAILED"
    )
    assert validation.contract_code("SOMETHING_ELSE") == "CAPTURE_PROCESSING_FAILED"
