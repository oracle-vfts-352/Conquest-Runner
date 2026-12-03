"""AWS Lambda entry point of the capture worker (SQS event source).

For every SQS record the service decides: delete the message, or keep it so SQS
delivers it again. A message is kept by failing the invocation (an exception), so
the code is safe with or without "report batch item failures"; the expected batch
size is 1 (coordinator decision). The other records of a batch are still
processed, and every step is idempotent, so a retried batch is harmless.

Only fixed words and the capture id are logged. Never the message, the route or
coordinates.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping

from config import TABLE_NAME_ENV
from service import WorkerService
from storage import DynamoDbWorldStore

logger = logging.getLogger(__name__)

_service: WorkerService | None = None


class ConfigurationError(Exception):
    """A required environment variable is missing. Only the NAME is kept."""


class RetryLater(Exception):
    """At least one message must be delivered again."""


def build_service(
    environ: Mapping[str, str], client_factory: Callable[[str], object]
) -> WorkerService:
    table_name = environ.get(TABLE_NAME_ENV, "").strip()
    if not table_name:
        raise ConfigurationError(f"Missing environment variable: {TABLE_NAME_ENV}")
    return WorkerService(DynamoDbWorldStore(client_factory("dynamodb"), table_name))


def _default_client_factory(name: str) -> object:
    import boto3  # imported here so tests never need AWS credentials

    return boto3.client(name)


def get_service() -> WorkerService:
    global _service
    if _service is None:
        _service = build_service(os.environ, _default_client_factory)
    return _service


def reset_service() -> None:
    global _service
    _service = None


def lambda_handler(event: object, context: object) -> dict:
    records = event.get("Records") if isinstance(event, dict) else None
    if not isinstance(records, list):
        raise TypeError("The event has no Records list.")

    service = get_service()
    retry = 0
    for record in records:
        body = record.get("body") if isinstance(record, dict) else None
        try:
            outcome = service.handle(body)
        except Exception as error:  # noqa: BLE001
            logger.error("message failed: %s", type(error).__name__)
            retry += 1
            continue
        if not outcome.delete:
            retry += 1
    if retry:
        raise RetryLater(f"{retry} message(s) must be delivered again.")
    return {"processed": len(records)}
