"""Tests for the worker's decision logic, using an in-memory store."""

import json
import random
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
import shapely

import ports
import service as service_module
from config import WorkerConfig
from messages import parse_message
from ports import (
    PENDING,
    PROCESSING,
    REJECTED,
    SUCCEEDED,
    StorageUnavailableError,
)
from service import WorkerService
from territory import Projector, find_overlaps
from tests.fakes import InMemoryWorld
from tests.helpers import (
    START,
    capture_id,
    make_samples,
    message_body,
    rectangle,
)
from validation import KOBE_CRS

ALICE = "alice-sub"
BOB = "bob-sub"
CAROL = "carol-sub"


class Clock:
    def __init__(self, now: datetime = START + timedelta(hours=1)) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def make_service(world, clock=None, **config):
    clock = clock or Clock()
    ids = iter(f"public-{n}" for n in range(1000))
    svc = WorkerService(
        world, WorkerConfig(**config), clock=clock, new_id=lambda: next(ids)
    )
    return svc, clock


def submit(world, svc, number, player, waypoints, **fields):
    """Register a PENDING capture and process its message."""
    cid = capture_id(number)
    if cid not in world.captures:
        world.add_capture(cid, player, status=PENDING, **fields)
    return svc.handle(message_body(cid, player, make_samples(waypoints))), cid


def metres(world):
    projector = Projector(KOBE_CRS)
    return {
        owner: projector.to_metres(t.geometry)
        for owner, t in world.territories.items()
        if not t.geometry.is_empty
    }


# --- success ------------------------------------------------------------------------


def test_first_capture_creates_territory_and_succeeds():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    outcome, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    assert outcome.delete and outcome.reason == "succeeded"
    capture = world.captures[cid]
    assert capture.status == SUCCEEDED
    assert capture.result["capturedAreaM2"] == pytest.approx(10_000, rel=0.01)
    assert capture.result["totalOwnedAreaM2"] == capture.result["capturedAreaM2"]
    territory = world.territories[ALICE]
    assert territory.version == 1 and territory.public_id == "public-0"
    assert 0 <= territory.color_index < 12
    assert capture.lease_expires_at is None


def test_successful_result_has_the_distance_and_duration_of_the_run():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    _, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    result = world.captures[cid].result
    assert set(result) == {
        "capturedAreaM2",
        "totalOwnedAreaM2",
        "distanceM",
        "durationS",
    }
    # four sides of 100 m, a sample every 20 m, one sample every 5 s: 20 steps
    assert result["distanceM"] == pytest.approx(400, rel=0.01)
    assert result["durationS"] == 100
    assert result["distanceM"] == round(result["distanceM"], 2)


def test_metrics_come_from_the_validated_route_not_from_the_area():
    """The same square walked slowly and with a detour: distance and duration follow
    the run, the area follows the shape."""
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    waypoints = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]
    samples = make_samples(waypoints, step_m=10.0, speed_mps=2.0)
    svc.handle(message_body(cid, ALICE, samples))
    result = world.captures[cid].result
    assert result["capturedAreaM2"] == pytest.approx(10_000, rel=0.01)
    assert result["distanceM"] == pytest.approx(400, rel=0.01)
    assert result["durationS"] == 200  # 40 steps of 5 s


def test_overlap_moves_land_and_keeps_scores_consistent():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    outcome, cid = submit(world, svc, 2, BOB, rectangle(60, 0, 100, 100))
    assert outcome.delete
    assert world.captures[cid].result["capturedAreaM2"] == pytest.approx(
        10_000, rel=0.01
    )
    assert world.territories[ALICE].area_m2 == pytest.approx(6_000, rel=0.01)
    assert world.territories[BOB].area_m2 == pytest.approx(10_000, rel=0.01)
    assert world.territories[ALICE].version == 2
    assert find_overlaps(metres(world)) == []


def test_victim_with_nothing_left_stays_as_an_empty_territory():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(20, 20, 60, 60))
    submit(world, svc, 2, BOB, rectangle(0, 0, 100, 100))
    assert world.territories[ALICE].area_m2 == 0
    assert world.territories[ALICE].geometry.is_empty
    # a later capture still works with the empty territory in the world
    outcome, _ = submit(world, svc, 3, ALICE, rectangle(200, 200, 60, 60))
    assert outcome.delete and world.territories[ALICE].area_m2 > 0
    assert world.territories[ALICE].public_id == "public-0"  # kept


def test_capture_inside_own_land_changes_no_territory():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    before = world.territories[ALICE]
    outcome, cid = submit(world, svc, 2, ALICE, rectangle(20, 20, 60, 60))
    assert outcome.delete and outcome.reason == "no_change"
    assert world.captures[cid].status == SUCCEEDED
    assert world.captures[cid].result["capturedAreaM2"] == 0
    assert world.territories[ALICE] == before


def test_no_change_result_still_has_the_distance_and_duration_of_the_run():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    outcome, cid = submit(world, svc, 2, ALICE, rectangle(20, 20, 60, 60))
    assert outcome.reason == "no_change"
    result = world.captures[cid].result
    assert set(result) == {
        "capturedAreaM2",
        "totalOwnedAreaM2",
        "distanceM",
        "durationS",
    }
    assert result["capturedAreaM2"] == 0
    assert result["totalOwnedAreaM2"] == pytest.approx(10_000, rel=0.01)
    # four sides of 60 m, a sample every 20 m, one sample every 5 s: 12 steps
    assert result["distanceM"] == pytest.approx(240, rel=0.01)
    assert result["durationS"] == 60


def test_a_rejected_capture_has_no_result_and_so_no_metrics():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    _, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 37, 37))
    assert world.captures[cid].result is None


# --- duplicates, leases, stale workers ------------------------------------------------


def test_redelivered_message_after_success_changes_nothing():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    snapshot = (dict(world.territories), world.writes_made)
    outcome, _ = submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    assert outcome.delete and outcome.reason == "already_final"
    assert (dict(world.territories), world.writes_made) == snapshot


def test_message_is_kept_while_another_worker_holds_a_valid_lease():
    world = InMemoryWorld()
    svc, clock = make_service(world)
    cid = capture_id(1)
    world.add_capture(
        cid,
        ALICE,
        status=PROCESSING,
        attempt_count=1,
        lease_expires_at=(clock.now + timedelta(seconds=30)).timestamp(),
        token="other",
    )
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete and outcome.reason == "lease_held"
    assert world.captures[cid].token == "other" and world.territories == {}


def test_expired_lease_is_reclaimed_and_processed():
    world = InMemoryWorld()
    svc, clock = make_service(world)
    cid = capture_id(1)
    world.add_capture(
        cid,
        ALICE,
        status=PROCESSING,
        attempt_count=1,
        lease_expires_at=(clock.now - timedelta(seconds=1)).timestamp(),
        token="old",
    )
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert outcome.delete and world.captures[cid].status == SUCCEEDED
    assert world.captures[cid].attempt_count == 2


def test_stale_worker_cannot_overwrite_after_another_worker_took_over():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)

    def another_worker_takes_over():
        capture = world.captures[cid]
        capture.token = "worker-b"  # a reclaim happened while we were calculating
        world.before_commit = None

    world.before_commit = another_worker_takes_over
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete and outcome.reason == "ownership_lost"
    assert world.territories == {}
    assert world.captures[cid].status == PROCESSING


def attempt_limit_capture(world, clock, *, lease, token="tok-3", status=PROCESSING):
    """A capture at the attempt limit. `lease` is seconds from now (None: no lease)."""
    cid = capture_id(1)
    world.add_capture(
        cid,
        ALICE,
        status=status,
        attempt_count=3,
        lease_expires_at=None
        if lease is None
        else (clock.now + timedelta(seconds=lease)).timestamp(),
        token=token,
    )
    return cid


def test_attempt_limit_marks_the_capture_failed():
    world = InMemoryWorld()
    svc, _ = make_service(world, max_attempts=3)
    cid = capture_id(1)
    world.add_capture(
        cid, ALICE, status=PROCESSING, attempt_count=3, lease_expires_at=1.0
    )
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert outcome.delete and outcome.reason == "attempt_limit"
    assert world.captures[cid].status == ports.FAILED
    assert world.captures[cid].error["code"] == "CAPTURE_PROCESSING_FAILED"
    assert world.territories == {}


def test_attempt_limit_with_an_expired_lease_marks_the_capture_failed():
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=-1)
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert outcome.delete and outcome.reason == "attempt_limit"
    capture = world.captures[cid]
    assert capture.status == ports.FAILED and capture.lease_expires_at is None
    assert capture.error["code"] == "CAPTURE_PROCESSING_FAILED"
    assert capture.token == "tok-3"  # the claim of the last attempt is left as it was
    assert world.territories == {}


def test_attempt_limit_never_overrides_an_active_lease():
    """Another worker holds a valid lease on the last attempt. The attempt limit must
    not end the capture under it: the message is kept and nothing is written."""
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=30)
    before = replace(world.captures[cid])
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete and outcome.reason == "lease_held"
    assert world.captures[cid] == before  # status, lease, token, error: all untouched
    assert world.captures[cid].status == PROCESSING
    assert world.writes_made == 0 and world.territories == {}


def test_attempt_limit_is_refused_when_the_lease_runs_out_exactly_now():
    """A lease is over only after its expiry, like in claim_capture."""
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=0)
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete and outcome.reason == "lease_held"
    clock.now += timedelta(seconds=1)
    assert svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    ).delete
    assert world.captures[cid].status == ports.FAILED


def test_attempt_limit_loses_to_a_worker_that_claims_after_we_looked():
    """The record was read with an expired lease, but a worker claimed it before our
    write. The condition uses the token we read, so the write must fail."""
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=-1)

    def another_worker_claims():
        capture = world.captures[cid]
        capture.token = "tok-4"
        capture.lease_expires_at = (clock.now + timedelta(seconds=120)).timestamp()

    world.before_fail_unclaimed = another_worker_claims
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete and outcome.reason == "lease_held"
    assert world.captures[cid].status == PROCESSING
    assert world.captures[cid].token == "tok-4" and world.captures[cid].error is None


def test_attempt_limit_never_changes_a_capture_that_finished_meanwhile():
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=-1)

    def the_other_worker_finishes():
        capture = world.captures[cid]
        capture.status = SUCCEEDED
        capture.result = {"capturedAreaM2": 1.0, "totalOwnedAreaM2": 1.0}
        capture.lease_expires_at = None

    world.before_fail_unclaimed = the_other_worker_finishes
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert not outcome.delete
    assert world.captures[cid].status == SUCCEEDED
    assert world.captures[cid].error is None


def test_attempt_limit_on_a_capture_that_was_never_claimed_in_time():
    """attemptCount at the limit but still PENDING (a record reset by hand): there is
    no lease and no token, and the capture can be failed."""
    world = InMemoryWorld()
    svc, clock = make_service(world, max_attempts=3)
    cid = attempt_limit_capture(world, clock, lease=None, token=None, status=PENDING)
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert outcome.delete and outcome.reason == "attempt_limit"
    assert world.captures[cid].status == ports.FAILED


# --- rejections --------------------------------------------------------------------------


def test_short_route_is_rejected_and_nothing_changes():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    outcome, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 37, 37))
    assert outcome.delete and outcome.reason == "rejected"
    capture = world.captures[cid]
    assert capture.status == REJECTED and capture.error["code"] == "ROUTE_TOO_SHORT"
    assert capture.result is None and world.territories == {}


def test_error_payload_contains_only_a_code_and_a_generic_message():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    _, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 37, 37))
    error = world.captures[cid].error
    assert set(error) == {"code", "message"}
    assert all(isinstance(v, str) for v in error.values())


def test_route_outside_kobe_is_rejected():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    samples = [
        replace(s, longitude=s.longitude + 4.5)
        for s in make_samples(rectangle(0, 0, 100, 100))
    ]
    outcome = svc.handle(message_body(cid, ALICE, samples))
    assert outcome.delete
    assert world.captures[cid].error["code"] == "OUTSIDE_SUPPORTED_AREA"


def test_too_many_affected_territories_rejects_the_whole_capture():
    world = InMemoryWorld()
    svc, _ = make_service(world, max_victims=1)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 60, 100))
    submit(world, svc, 2, BOB, rectangle(60, 0, 60, 100))
    snapshot = dict(world.territories)
    outcome, cid = submit(world, svc, 3, CAROL, rectangle(20, 0, 80, 100))
    assert outcome.delete
    assert world.captures[cid].status == REJECTED
    assert world.captures[cid].error["code"] == "TOO_MANY_AFFECTED_TERRITORIES"
    assert world.territories == snapshot


def test_territory_that_is_too_large_to_store_fails_the_capture(monkeypatch):
    monkeypatch.setattr(service_module, "MAX_GEOMETRY_BYTES", 10)
    world = InMemoryWorld()
    svc, _ = make_service(world)
    outcome, cid = submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    assert outcome.delete
    assert world.captures[cid].status == ports.FAILED
    assert world.territories == {}


# --- anomalies and unreadable messages ---------------------------------------------------


def test_message_without_a_record_is_kept():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    body = message_body(capture_id(9), ALICE, make_samples(rectangle(0, 0, 100, 100)))
    outcome = svc.handle(body)
    assert not outcome.delete and outcome.reason == "record_missing"


def test_player_mismatch_is_kept_and_nothing_is_written():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    world.add_capture(capture_id(1), ALICE, status=PENDING)
    body = message_body(capture_id(1), BOB, make_samples(rectangle(0, 0, 100, 100)))
    outcome = svc.handle(body)
    assert not outcome.delete and outcome.reason == "player_mismatch"
    assert world.captures[capture_id(1)].status == PENDING and world.writes_made == 0


def test_unreadable_message_without_ids_is_kept():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    assert not svc.handle("not json").delete
    assert not svc.handle(None).delete


def test_unreadable_route_with_a_matching_record_marks_it_failed():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    body = json.dumps(
        {
            "schemaVersion": 1,
            "captureId": cid,
            "playerId": ALICE,
            "route": {"encoding": "gzip+base64", "data": "!!!"},
        }
    )
    outcome = svc.handle(body)
    assert outcome.delete and outcome.reason == "unreadable_failed"
    assert world.captures[cid].status == ports.FAILED


def test_unreadable_route_never_fails_a_capture_another_worker_holds():
    world = InMemoryWorld()
    svc, clock = make_service(world)
    cid = capture_id(1)
    world.add_capture(
        cid,
        ALICE,
        status=PROCESSING,
        attempt_count=1,
        lease_expires_at=(clock.now + timedelta(seconds=30)).timestamp(),
        token="other",
    )
    body = json.dumps(
        {
            "schemaVersion": 1,
            "captureId": cid,
            "playerId": ALICE,
            "route": {"encoding": "gzip+base64", "data": "!!!"},
        }
    )
    outcome = svc.handle(body)
    assert not outcome.delete and outcome.reason == "lease_held"
    assert world.captures[cid].status == PROCESSING
    assert world.captures[cid].error is None and world.writes_made == 0
    # once the lease is over, the next delivery may fail it
    clock.now += timedelta(seconds=31)
    outcome = svc.handle(body)
    assert outcome.delete and outcome.reason == "unreadable_failed"
    assert world.captures[cid].status == ports.FAILED


def test_unreadable_message_for_a_final_capture_is_deleted():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=SUCCEEDED)
    body = json.dumps(
        {"schemaVersion": 2, "captureId": cid, "playerId": ALICE, "route": {}}
    )
    assert svc.handle(body).delete


# --- temporary failures --------------------------------------------------------------------


def test_database_failure_while_reading_territories_keeps_the_message():
    world = InMemoryWorld()
    svc, clock = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    world.fail_load = StorageUnavailableError("down")
    body = message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    with pytest.raises(StorageUnavailableError):
        svc.handle(body)
    assert world.territories == {} and world.captures[cid].status == PROCESSING
    # later: the lease has expired and the database works again
    world.fail_load = None
    clock.now += timedelta(seconds=500)
    assert svc.handle(body).delete
    assert world.captures[cid].status == SUCCEEDED


def test_territory_conflict_keeps_the_message_and_writes_nothing():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, ALICE, rectangle(0, 0, 100, 100))
    cid = capture_id(2)
    world.add_capture(cid, BOB, status=PENDING)

    def somebody_changes_alice():
        t = world.territories[ALICE]
        world.territories[ALICE] = replace(t, version=t.version + 1)
        world.before_commit = None

    world.before_commit = somebody_changes_alice
    with pytest.raises(ports.TerritoryConflictError):
        svc.handle(message_body(cid, BOB, make_samples(rectangle(60, 0, 100, 100))))
    assert BOB not in world.territories
    assert world.captures[cid].status == PROCESSING


# --- many captures in a row ----------------------------------------------------------------


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_many_captures_keep_ownership_consistent(seed):
    rng = random.Random(seed)
    world = InMemoryWorld()
    svc, _ = make_service(world)
    players = [ALICE, BOB, CAROL, "dave-sub"]
    rectangles = []
    for number in range(1, 41):
        x, y = rng.uniform(0, 200), rng.uniform(0, 200)
        w, h = rng.uniform(50, 130), rng.uniform(50, 130)
        rectangles.append(shapely.box(x, y, x + w, y + h))
        outcome, cid = submit(
            world, svc, number, rng.choice(players), rectangle(x, y, w, h)
        )
        assert outcome.delete
        assert world.captures[cid].status == SUCCEEDED
        assert find_overlaps(metres(world)) == []
    total = sum(t.area_m2 for t in world.territories.values())
    covered = shapely.union_all(rectangles).area
    assert total == pytest.approx(covered, rel=0.02)


def test_parse_message_round_trip_is_used_by_the_service():
    body = message_body(capture_id(1), ALICE, make_samples(rectangle(0, 0, 100, 100)))
    job = parse_message(body)
    assert job.player_id == ALICE and len(job.samples) == 21
