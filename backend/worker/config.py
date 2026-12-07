"""Settings for the worker. All values are PROVISIONAL (WORKER_CONTRACT.md section 10)."""

from __future__ import annotations

from dataclasses import dataclass, field

from validation import ValidationConfig

TABLE_NAME_ENV = "CAPTURES_TABLE_NAME"  # the same table as the API

# The number of colours the frontend palette has (docs/API_CONTRACT.md section 5A.2).
COLOR_COUNT = 12

# DynamoDB limits of one TransactWriteItems: 100 actions and 4 MB in total.
# One capture needs: one action per changed territory + one for the capture itself.
MAX_TRANSACTION_ACTIONS = 100
# Kept below the 4 MB limit: geometry bytes plus room for the other attributes.
MAX_TRANSACTION_BYTES = 3_500_000
BYTES_PER_ACTION_OVERHEAD = 1_000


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

    def __post_init__(self) -> None:
        # victims + the captor + the capture record must fit in one transaction.
        if not 0 <= self.max_victims <= MAX_TRANSACTION_ACTIONS - 2:
            raise ValueError(
                f"max_victims must be between 0 and {MAX_TRANSACTION_ACTIONS - 2}."
            )
        if self.max_attempts < 1 or self.lease_seconds < 1:
            raise ValueError("max_attempts and lease_seconds must be at least 1.")
