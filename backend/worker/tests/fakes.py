"""An in-memory WorldStore for tests. It never contacts AWS.

It follows the same conditions as the real DynamoDB code (WORKER_CONTRACT.md
section 4.2) so tests of the worker logic mean something. Hooks let a test
change the world at an exact moment (a stale worker, a temporary failure).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from shapely.geometry import Polygon

import ports
from ports import (
    FINAL_STATUSES,
    CaptureState,
    ClaimResult,
    OwnershipLostError,
    StoredTerritory,
    TerritoryConflictError,
    TerritoryWrite,
    TransactionTooLargeError,
)


@dataclass
class StoredCapture:
    player_id: str
    status: str = ports.PENDING
    attempt_count: int = 0
    lease_expires_at: float | None = None
    token: str | None = None
    result: dict | None = None
    error: dict | None = None
    updated_at: datetime | None = None


@dataclass
class InMemoryWorld:
    captures: dict[str, StoredCapture] = field(default_factory=dict)
    territories: dict[str, StoredTerritory] = field(default_factory=dict)
    # Test hooks
    before_commit: Callable[[], None] | None = None
    before_fail_unclaimed: Callable[[], None] | None = None
    fail_load: Exception | None = None
    fail_get: Exception | None = None
    writes_made: int = 0  # counts successful write operations

    def add_capture(self, capture_id: str, player_id: str, **fields) -> None:
        self.captures[capture_id] = StoredCapture(player_id, **fields)

    def _state(self, capture_id: str) -> CaptureState:
        c = self.captures[capture_id]
        return CaptureState(
            capture_id,
            c.player_id,
            c.status,
            c.attempt_count,
            c.lease_expires_at,
            c.token,
        )

    def get_capture(self, capture_id: str) -> CaptureState | None:
        if self.fail_get is not None:
            raise self.fail_get
        return self._state(capture_id) if capture_id in self.captures else None

    def claim_capture(
        self, capture_id: str, now: datetime, lease_seconds: int
    ) -> ClaimResult:
        c = self.captures[capture_id]
        now_epoch = now.timestamp()
        allowed = c.status in (ports.RECEIVED, ports.PENDING) or (
            c.status == ports.PROCESSING
            and (c.lease_expires_at is None or c.lease_expires_at < now_epoch)
        )
        if not allowed:
            return ClaimResult(False, None, self._state(capture_id))
        c.status = ports.PROCESSING
        c.lease_expires_at = now_epoch + lease_seconds
        c.token = uuid.uuid4().hex
        c.attempt_count += 1
        c.updated_at = now
        self.writes_made += 1
        return ClaimResult(True, c.token, self._state(capture_id))

    def _check_owner(self, c: StoredCapture, token: str) -> None:
        if not (c.status == ports.PROCESSING and c.token == token):
            raise OwnershipLostError

    def finish_capture(
        self,
        capture_id: str,
        token: str,
        status: str,
        now: datetime,
        payload: dict,
    ) -> None:
        c = self.captures[capture_id]
        self._check_owner(c, token)
        self._write_final(c, status, now, payload)

    def fail_unclaimed(
        self,
        capture_id: str,
        observed: CaptureState,
        now: datetime,
        payload: dict,
    ) -> None:
        """The same conditions as DynamoDbWorldStore.fail_unclaimed."""
        if self.before_fail_unclaimed is not None:
            hook, self.before_fail_unclaimed = self.before_fail_unclaimed, None
            hook()
        c = self.captures[capture_id]
        lease_is_live = (
            c.lease_expires_at is not None and c.lease_expires_at >= now.timestamp()
        )
        if (
            c.status in FINAL_STATUSES
            or lease_is_live
            or c.token != observed.attempt_token
        ):
            raise OwnershipLostError
        self._write_final(c, ports.FAILED, now, payload)

    def _write_final(
        self, c: StoredCapture, status: str, now: datetime, payload: dict
    ) -> None:
        c.status = status
        c.updated_at = now
        c.lease_expires_at = None
        if status == ports.SUCCEEDED:
            c.result = payload
        else:
            c.error = payload
        self.writes_made += 1

    def load_territories(self) -> dict[str, StoredTerritory]:
        if self.fail_load is not None:
            raise self.fail_load
        return dict(self.territories)

    def commit_capture(
        self,
        capture_id: str,
        token: str,
        now: datetime,
        writes: list[TerritoryWrite],
        result: dict,
    ) -> None:
        if len(writes) + 1 > 100:  # the real DynamoDB limit of one transaction
            raise TransactionTooLargeError
        if self.before_commit is not None:
            self.before_commit()
        c = self.captures[capture_id]
        self._check_owner(c, token)
        # Check everything first, then change everything (atomic).
        for write in writes:
            current = self.territories.get(write.owner_id)
            expected = write.expected_version
            if (current is None) != (expected is None) or (
                current is not None and current.version != expected
            ):
                raise TerritoryConflictError
        for write in writes:
            current = self.territories.get(write.owner_id)
            self.territories[write.owner_id] = StoredTerritory(
                owner_id=write.owner_id,
                public_id=write.public_id,
                color_index=write.color_index,
                geometry=write.geometry if write.geometry is not None else Polygon(),
                area_m2=write.area_m2,
                version=(current.version + 1) if current else 1,
            )
        c.status = ports.SUCCEEDED
        c.result = result
        c.updated_at = now
        c.lease_expires_at = None
        self.writes_made += 1
