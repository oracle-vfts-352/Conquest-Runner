"""The worker Lambda, built on the same moto table, with a test clock and faults."""

from __future__ import annotations

from .aws import Aws
from .clock import FakeClock
from .faults import Faults, FaultyClient
from .sides import Side


class WorkerHarness:
    """Wires the worker's own classes together, as handler.build_service does.

    handler.build_service takes only the real clock. These tests need to move time
    (leases) and make DynamoDB fail, so the same classes are built here with the
    public constructors and put in the handler's module variable. The Lambda entry
    point that runs is the real handler.lambda_handler.
    """

    def __init__(self, side: Side, aws: Aws, clock: FakeClock) -> None:
        self.side = side
        self.faults = Faults()
        client = FaultyClient(aws.dynamodb, self.faults)
        self.store = side.storage.DynamoDbWorldStore(client, aws.table_name)
        side.handler._service = side.service.WorkerService(self.store, clock=clock.now)

    def invoke(self, event: dict) -> dict:
        return self.side.handler.lambda_handler(event, None)
