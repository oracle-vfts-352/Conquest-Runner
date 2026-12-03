"""Settings for the worker. All values are PROVISIONAL (WORKER_CONTRACT.md section 10)."""

from __future__ import annotations

from dataclasses import dataclass, field

from validation import ValidationConfig

TABLE_NAME_ENV = "CAPTURES_TABLE_NAME"  # the same table as the API

# The number of colours the frontend palette has (docs/API_CONTRACT.md section 5A.2).
COLOR_COUNT = 12


@dataclass(frozen=True)
class WorkerConfig:
    # Must stay below the queue's maxReceiveCount, so the worker marks the capture
    # FAILED before SQS moves the message to the dead-letter queue.
    max_attempts: int = 3
    # Lease length L. Rule: worker timeout T < L <= queue visibility timeout V.
    lease_seconds: int = 120
    # Decision 2026-12-02: reject a capture that affects more other owners than this.
    max_victims: int = 90
    validation: ValidationConfig = field(default_factory=ValidationConfig)
