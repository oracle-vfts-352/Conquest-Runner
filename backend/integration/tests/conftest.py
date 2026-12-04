"""Shared set-up: moto (fake AWS), the two Lambdas, a clock, and the queue poller."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from moto import mock_aws

from support.api import ApiClient
from support.aws import REGION, Aws
from support.clock import FakeClock
from support.emulator import SqsToLambda
from support.faults import Faults, FaultyClient
from support.players import PLAYER_A
from support.sides import load_side
from support.worker import WorkerHarness


@pytest.fixture(scope="session")
def api_side():
    return load_side("api", ("capture_lambda", "handler"))


@pytest.fixture(scope="session")
def worker_side():
    return load_side("worker", ("handler",))


@pytest.fixture
def aws(monkeypatch):
    """A fresh fake AWS for each test: one table, one FIFO queue, one FIFO DLQ."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    with mock_aws():
        yield Aws.create()


@pytest.fixture
def api(api_side, aws, monkeypatch):
    """The API Lambda (capture_lambda.lambda_handler) configured like the template."""
    monkeypatch.setenv("CAPTURE_QUEUE_URL", aws.queue_url)
    monkeypatch.setenv("CAPTURES_TABLE_NAME", aws.table_name)
    api_side.capture_lambda.reset_service()
    yield ApiClient(api_side.capture_lambda.lambda_handler, PLAYER_A)
    api_side.capture_lambda.reset_service()


@pytest.fixture
def api_faults(api_side, api, monkeypatch):
    """Lets a test make calls of the API Lambda to DynamoDB or SQS fail."""
    faults = Faults()
    real_factory = api_side.capture_lambda._client_factory
    monkeypatch.setattr(
        api_side.capture_lambda,
        "_client_factory",
        lambda name: FaultyClient(real_factory(name), faults),
    )
    api_side.capture_lambda.reset_service()
    return faults


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def worker(worker_side, aws, clock):
    harness = WorkerHarness(worker_side, aws, clock)
    yield harness
    worker_side.handler.reset_service()


@pytest.fixture
def poller(aws, worker, clock):
    return SqsToLambda(aws, worker.invoke, clock)


@pytest.fixture
def now():
    return datetime.now(UTC)
