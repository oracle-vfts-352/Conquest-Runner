"""Types and interfaces between the worker logic and its storage. No AWS here.

The worker logic (service.py) only talks to the WorldStore interface, so tests
use an in-memory store and the real DynamoDB code lives in storage.py only.
Statuses are the six values from docs/API_CONTRACT.md section 5.2.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from shapely.geometry.base import BaseGeometry

RECEIVED = "RECEIVED"
PENDING = "PENDING"
PROCESSING = "PROCESSING"
SUCCEEDED = "SUCCEEDED"
REJECTED = "REJECTED"
FAILED = "FAILED"

FINAL_STATUSES = frozenset({SUCCEEDED, REJECTED, FAILED})
NON_FINAL_STATUSES = frozenset({RECEIVED, PENDING, PROCESSING})


class StorageUnavailableError(Exception):
    """The database could not be used. The error is temporary: retry later."""


class OwnershipLostError(Exception):
    """The capture is final or another worker owns it now. Write nothing more."""


class TransactionTooLargeError(Exception):
    """The writes do not fit in one DynamoDB transaction (100 actions, 4 MB)."""


class TerritoryConflictError(Exception):
    """A territory changed since it was read. Retry the whole capture."""


@dataclass(frozen=True)
class CaptureState:
    """What the worker needs to know about a capture record."""

    capture_id: str
    player_id: str
    status: str
    attempt_count: int = 0
    lease_expires_at: float | None = None  # epoch seconds
    # The token of the latest claim. None: the capture was never claimed.
    attempt_token: str | None = None


@dataclass(frozen=True)
class ClaimResult:
    claimed: bool
    token: str | None  # set only when claimed
    state: CaptureState  # the record after the attempt


@dataclass(frozen=True)
class StoredTerritory:
    """One owner's land as stored. The geometry is WGS84 (longitude, latitude)."""

    owner_id: str
    public_id: str
    color_index: int
    geometry: BaseGeometry  # an empty polygon when the owner has no land left
    area_m2: float
    version: int


@dataclass(frozen=True)
class TerritoryWrite:
    """The new state of one owner's land. geometry is None when nothing is left."""

    owner_id: str
    public_id: str
    color_index: int
    geometry: BaseGeometry | None  # WGS84
    area_m2: float
    expected_version: int | None  # None: the territory must not exist yet


class WorldStore(Protocol):
    def get_capture(self, capture_id: str) -> CaptureState | None:
        """Read a capture record (consistent read)."""

    def claim_capture(
        self, capture_id: str, now: datetime, lease_seconds: int
    ) -> ClaimResult:
        """Claim or reclaim a capture (conditional). claimed=False if not allowed."""

    def finish_capture(
        self,
        capture_id: str,
        token: str,
        status: str,
        now: datetime,
        payload: dict,
    ) -> None:
        """Write a final status with its result (SUCCEEDED) or error (REJECTED, FAILED).

        The claim must still be ours: the capture is PROCESSING and `token` is its
        current attempt token. There is no way to finish without a token. Raises
        OwnershipLostError if the condition fails.
        """

    def fail_unclaimed(
        self,
        capture_id: str,
        observed: CaptureState,
        now: datetime,
        payload: dict,
    ) -> None:
        """Write FAILED for a capture this worker does NOT own (attempt limit, or a
        message that cannot be read).

        Allowed only if all of this is still true: the capture is not final, no
        worker holds a live lease (none was ever set, or it has run out), and the
        attempt token is still the one in `observed` (nobody claimed it since it was
        read). Otherwise raises OwnershipLostError and writes nothing.
        """

    def load_territories(self) -> dict[str, StoredTerritory]:
        """Return every owner's territory, keyed by owner id."""

    def commit_capture(
        self,
        capture_id: str,
        token: str,
        now: datetime,
        writes: list[TerritoryWrite],
        result: dict,
    ) -> None:
        """Write all territory changes and the SUCCEEDED result in ONE atomic step.

        Raises OwnershipLostError if the claim is not ours any more, and
        TerritoryConflictError if a territory changed since it was read.
        Nothing is written in either case.
        """
