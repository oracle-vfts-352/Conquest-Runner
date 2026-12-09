"""The worker's decision logic for one capture message. No AWS here.

It follows docs/WORKER_CONTRACT.md sections 4 to 7 and the coordinator's
decisions of 2026-12-02. The result for every message is an Outcome: delete the
message, or keep it so SQS delivers it again. A temporary storage failure is not
caught here: it propagates, so the message is kept.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from config import (
    BYTES_PER_ACTION_OVERHEAD,
    COLOR_COUNT,
    MAX_TRANSACTION_ACTIONS,
    MAX_TRANSACTION_BYTES,
    WorkerConfig,
)
from geometry_codec import MAX_GEOMETRY_BYTES, encode_geometry
from messages import CaptureJob, UnreadableMessage, parse_message
from ports import (
    FAILED,
    FINAL_STATUSES,
    REJECTED,
    SUCCEEDED,
    CaptureState,
    OwnershipLostError,
    StoredTerritory,
    TerritoryWrite,
    TransactionTooLargeError,
    WorldStore,
)
from territory import (
    GeometryConfig,
    GeometryError,
    Projector,
    apply_capture,
)
from validation import CONTRACT_CODE, RouteRejected, contract_code, validate_route

logger = logging.getLogger(__name__)

PROCESSING_FAILED = "CAPTURE_PROCESSING_FAILED"


@dataclass(frozen=True)
class Outcome:
    """What to do with the SQS message. `reason` is a short fixed word for logs."""

    delete: bool
    reason: str


def color_index_for(public_id: str) -> int:
    """A stable colour index from the public id (not unique, not a user id)."""
    digest = hashlib.sha256(public_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % COLOR_COUNT


def _round_area(value: float) -> float:
    return round(value, 2)


def _round_metric(value: float) -> float:
    """Distance (metres) and duration (seconds) of the run, to 2 decimals."""
    return round(value, 2)


def _error_payload(code: str, message: str) -> dict:
    return {"code": code, "message": message}


class WorkerService:
    def __init__(
        self,
        store: WorldStore,
        config: WorkerConfig | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
    ) -> None:
        self._store = store
        self._config = config or WorkerConfig()
        self._clock = clock
        self._new_id = new_id

    # -- one message ---------------------------------------------------------------

    def handle(self, body: object) -> Outcome:
        try:
            job = parse_message(body)
        except UnreadableMessage as problem:
            return self._handle_unreadable(problem)

        state = self._store.get_capture(job.capture_id)
        if state is None:
            return self._log(job, Outcome(False, "record_missing"))
        if state.player_id != job.player_id:
            return self._log(job, Outcome(False, "player_mismatch"))
        if state.status in FINAL_STATUSES:
            return self._log(job, Outcome(True, "already_final"))

        if state.attempt_count >= self._config.max_attempts:
            # Not a claim, so only the store may decide: it refuses while another worker
            # holds a live lease (the message then stays and comes back later).
            return self._log(
                job,
                self._fail_unclaimed(
                    job,
                    state,
                    _error_payload(
                        PROCESSING_FAILED, "Capture processing could not be completed."
                    ),
                    "attempt_limit",
                ),
            )

        claim = self._store.claim_capture(
            job.capture_id, self._clock(), self._config.lease_seconds
        )
        if not claim.claimed or claim.token is None:
            if claim.state.status in FINAL_STATUSES:
                return self._log(job, Outcome(True, "already_final"))
            return self._log(job, Outcome(False, "lease_held"))

        return self._log(job, self._process(job, claim.token))

    # -- steps ---------------------------------------------------------------------

    def _handle_unreadable(self, problem: UnreadableMessage) -> Outcome:
        """Defensive: the API never sends such a message (contract section 7.2)."""
        if problem.capture_id is None or problem.player_id is None:
            logger.error("unreadable message: %s", problem.reason)
            return Outcome(False, "unreadable_keep")
        state = self._store.get_capture(problem.capture_id)
        if state is None or state.player_id != problem.player_id:
            logger.error("unreadable message without a matching record")
            return Outcome(False, "unreadable_keep")
        if state.status in FINAL_STATUSES:
            return Outcome(True, "already_final")
        job = CaptureJob(problem.capture_id, problem.player_id, [])
        return self._fail_unclaimed(
            job,
            state,
            _error_payload(PROCESSING_FAILED, "The capture message could not be read."),
            "unreadable_failed",
        )

    def _process(self, job: CaptureJob, token: str) -> Outcome:
        validation_config = self._config.validation
        try:
            route = validate_route(job.samples, validation_config)
        except RouteRejected as rejected:
            return self._finish(
                job,
                token,
                REJECTED,
                _error_payload(contract_code(rejected.code), rejected.message),
                "rejected",
            )

        projector = Projector(validation_config.crs)
        stored = self._store.load_territories()
        world = {
            owner: projector.to_metres(territory.geometry)
            for owner, territory in stored.items()
            if not territory.geometry.is_empty
        }

        try:
            outcome = apply_capture(
                route.polygon,
                job.player_id,
                world,
                GeometryConfig(
                    crs=validation_config.crs, max_victims=self._config.max_victims
                ),
            )
        except GeometryError as problem:
            if problem.code in CONTRACT_CODE:
                status, label = REJECTED, "rejected"
            else:
                status, label = FAILED, "failed"
            return self._finish(
                job,
                token,
                status,
                _error_payload(contract_code(problem.code), problem.message),
                label,
            )

        # Taken from the validated route, so a run that gains no land still has them.
        run_metrics = {
            "distanceM": _round_metric(route.distance_m),
            "durationS": _round_metric(route.elapsed_s),
        }
        own_before = stored.get(job.player_id)
        if outcome.status == "NO_CHANGE":
            result = {
                "capturedAreaM2": 0,
                "totalOwnedAreaM2": _round_area(
                    own_before.area_m2 if own_before else 0.0
                ),
                **run_metrics,
            }
            return self._finish(job, token, SUCCEEDED, result, "no_change")

        writes: list[TerritoryWrite] = []
        captor_total = 0.0
        geometry_bytes = 0
        for change in outcome.changes:
            previous = stored.get(change.owner_id)
            public_id = previous.public_id if previous else self._new_id()
            geometry = None
            if not change.geometry.is_empty:
                geometry = projector.to_wgs84(change.geometry)
                size = len(encode_geometry(geometry))
                geometry_bytes += size
                if size > MAX_GEOMETRY_BYTES:
                    return self._finish(
                        job,
                        token,
                        FAILED,
                        _error_payload(
                            PROCESSING_FAILED, "The territory is too complex."
                        ),
                        "territory_too_large",
                    )
            writes.append(
                TerritoryWrite(
                    owner_id=change.owner_id,
                    public_id=public_id,
                    color_index=previous.color_index
                    if previous
                    else color_index_for(public_id),
                    geometry=geometry,
                    area_m2=change.area_m2,
                    expected_version=previous.version if previous else None,
                )
            )
            if change.owner_id == job.player_id:
                captor_total = change.area_m2

        # One DynamoDB transaction holds every territory change plus the capture
        # record. If it cannot hold them, nothing is written at all (all or nothing).
        actions = len(writes) + 1
        total_bytes = geometry_bytes + actions * BYTES_PER_ACTION_OVERHEAD
        if actions > MAX_TRANSACTION_ACTIONS or total_bytes > MAX_TRANSACTION_BYTES:
            return self._finish(
                job,
                token,
                REJECTED,
                _error_payload(
                    "TOO_MANY_AFFECTED_TERRITORIES",
                    "The capture would change too much territory at once. "
                    "Nothing was changed.",
                ),
                "transaction_too_large",
            )

        result = {
            "capturedAreaM2": _round_area(outcome.gained_area_m2),
            "totalOwnedAreaM2": _round_area(captor_total),
            **run_metrics,
        }
        try:
            self._store.commit_capture(
                job.capture_id, token, self._clock(), writes, result
            )
        except OwnershipLostError:
            return Outcome(False, "ownership_lost")
        except TransactionTooLargeError:
            # Defensive: the check above should make this impossible.
            return self._finish(
                job,
                token,
                FAILED,
                _error_payload(PROCESSING_FAILED, "The capture could not be stored."),
                "transaction_too_large_in_store",
            )
        return Outcome(True, "succeeded")

    def _finish(
        self,
        job: CaptureJob,
        token: str,
        status: str,
        payload: dict,
        reason: str,
    ) -> Outcome:
        try:
            self._store.finish_capture(
                job.capture_id, token, status, self._clock(), payload
            )
        except OwnershipLostError:
            return Outcome(False, "ownership_lost")
        return Outcome(True, reason)

    def _fail_unclaimed(
        self, job: CaptureJob, observed: CaptureState, payload: dict, reason: str
    ) -> Outcome:
        """FAILED for a capture we do not own. Refused while someone holds a live lease."""
        try:
            self._store.fail_unclaimed(job.capture_id, observed, self._clock(), payload)
        except OwnershipLostError:
            # A live lease, a new claim, or a final status since we read the record.
            # The message stays; its next delivery sees the new state.
            return Outcome(False, "lease_held")
        return Outcome(True, reason)

    def _log(self, job: CaptureJob, outcome: Outcome) -> Outcome:
        # Only the capture id and a fixed word are logged. Never the route.
        logger.info("capture=%s outcome=%s", job.capture_id, outcome.reason)
        return outcome


def territory_area(stored: dict[str, StoredTerritory]) -> float:
    """Total area of all territories (used by tests and checks)."""
    return sum(territory.area_m2 for territory in stored.values())
