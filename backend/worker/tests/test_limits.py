"""Limits of one capture: DynamoDB transaction size, configuration, retries."""

from datetime import timedelta

import pytest
from shapely.geometry import box

import config as config_module
import ports
import service as service_module
from config import MAX_TRANSACTION_ACTIONS, WorkerConfig
from ports import PENDING, REJECTED, SUCCEEDED, StorageUnavailableError
from tests.fakes import InMemoryWorld
from tests.helpers import capture_id, make_samples, message_body, rectangle
from tests.test_service import ALICE, BOB, make_service, submit


def owner(number: int) -> str:
    return f"owner-{number:03d}-sub"


def seed_grid(world, svc, count: int, first: int = 0, base: int = 100):
    """`count` owners, each with a 60 m square, on a grid with 100 m steps."""
    for i in range(count):
        x, y = (i % 10) * 100, (i // 10) * 100
        outcome, cid = submit(
            world, svc, base + first + i, owner(first + i), rectangle(x, y, 60, 60)
        )
        assert outcome.delete and world.captures[cid].status == SUCCEEDED


def big_capture(world, svc, number: int, rows: int):
    return submit(world, svc, number, ALICE, rectangle(-50, -50, 1100, rows * 100 + 50))


# --- the whole capture fits in one transaction ----------------------------------------


def test_the_default_limits_fit_one_dynamodb_transaction():
    victims = WorkerConfig().max_victims
    # victims + the captor's territory + the capture record
    assert victims + 2 <= MAX_TRANSACTION_ACTIONS


def test_capture_that_takes_land_from_exactly_the_maximum_owners_succeeds():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    victims = WorkerConfig().max_victims
    seed_grid(world, svc, victims)
    before = world.writes_made

    outcome, cid = big_capture(world, svc, 1, rows=victims // 10)

    assert outcome.delete and world.captures[cid].status == SUCCEEDED
    assert all(world.territories[owner(i)].geometry.is_empty for i in range(victims))
    assert all(world.territories[owner(i)].area_m2 == 0 for i in range(victims))
    assert world.territories[ALICE].area_m2 > 1_000_000
    # one claim + one transaction; the transaction held victims + captor + record
    assert world.writes_made - before == 2


def test_capture_over_the_owner_limit_is_rejected_and_changes_nothing():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    victims = WorkerConfig().max_victims + 1
    seed_grid(world, svc, victims)
    snapshot = dict(world.territories)

    outcome, cid = big_capture(world, svc, 1, rows=(victims + 9) // 10)

    assert outcome.delete and world.captures[cid].status == REJECTED
    assert world.captures[cid].error["code"] == "TOO_MANY_AFFECTED_TERRITORIES"
    assert world.territories == snapshot  # all or nothing


def test_capture_too_large_for_one_transaction_in_bytes_is_rejected(monkeypatch):
    world = InMemoryWorld()
    svc, _ = make_service(world)
    submit(world, svc, 1, BOB, rectangle(0, 0, 100, 100))
    snapshot = dict(world.territories)
    monkeypatch.setattr(service_module, "MAX_TRANSACTION_BYTES", 2_000)

    outcome, cid = submit(world, svc, 2, ALICE, rectangle(50, 0, 100, 100))

    assert outcome.delete and world.captures[cid].status == REJECTED
    assert world.captures[cid].error["code"] == "TOO_MANY_AFFECTED_TERRITORIES"
    assert world.territories == snapshot


def test_store_refusing_a_too_large_transaction_fails_the_capture():
    world = InMemoryWorld()
    svc, _ = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)

    def too_large():
        raise ports.TransactionTooLargeError

    world.before_commit = too_large
    outcome = svc.handle(
        message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))
    )

    assert outcome.delete and world.captures[cid].status == ports.FAILED
    assert world.captures[cid].error["code"] == "CAPTURE_PROCESSING_FAILED"
    assert world.territories == {}


def test_the_fake_store_has_the_same_action_limit_as_dynamodb():
    world = InMemoryWorld()
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    claim = world.claim_capture(
        cid, service_module.datetime.now(service_module.UTC), 60
    )
    writes = [
        ports.TerritoryWrite(owner(i), f"pub-{i}", 0, box(0, 0, 1, 1), 1.0, None)
        for i in range(100)
    ]
    with pytest.raises(ports.TransactionTooLargeError):
        world.commit_capture(
            cid,
            claim.token,
            service_module.datetime.now(service_module.UTC),
            writes,
            {},
        )


# --- configuration is checked when the worker starts --------------------------------


@pytest.mark.parametrize("victims", [0, 1, 90, MAX_TRANSACTION_ACTIONS - 2])
def test_valid_victim_limits_are_accepted(victims):
    assert WorkerConfig(max_victims=victims).max_victims == victims


@pytest.mark.parametrize("victims", [-1, MAX_TRANSACTION_ACTIONS - 1, 100, 1000])
def test_victim_limit_that_cannot_fit_one_transaction_is_refused(victims):
    with pytest.raises(ValueError, match="max_victims"):
        WorkerConfig(max_victims=victims)


@pytest.mark.parametrize("changes", [{"max_attempts": 0}, {"lease_seconds": 0}])
def test_attempts_and_lease_must_be_positive(changes):
    with pytest.raises(ValueError):
        WorkerConfig(**changes)


def test_transaction_constants_stay_below_the_dynamodb_limits():
    assert config_module.MAX_TRANSACTION_ACTIONS == 100  # DynamoDB limit
    assert config_module.MAX_TRANSACTION_BYTES < 4 * 1024 * 1024  # DynamoDB limit


# --- retries ---------------------------------------------------------------------


def test_a_message_retried_after_a_failed_commit_is_written_exactly_once():
    world = InMemoryWorld()
    svc, clock = make_service(world)
    cid = capture_id(1)
    world.add_capture(cid, ALICE, status=PENDING)
    body = message_body(cid, ALICE, make_samples(rectangle(0, 0, 100, 100)))

    def database_goes_down():
        world.before_commit = None
        raise StorageUnavailableError("down")

    world.before_commit = database_goes_down
    with pytest.raises(StorageUnavailableError):
        svc.handle(body)
    assert world.territories == {}

    clock.now += timedelta(seconds=500)  # the lease has expired
    assert svc.handle(body).delete
    assert world.captures[cid].attempt_count == 2
    assert world.captures[cid].status == SUCCEEDED
    assert world.territories[ALICE].version == 1
    assert svc.handle(body).delete  # a third delivery changes nothing
    assert world.territories[ALICE].version == 1
