"""Scenario 6: failed processing is retried, and the message ends in the DLQ or the
capture ends FAILED.

Settings under test (docs/TEMPLATE_PROPOSAL.md and backend/worker/config.py):
visibility timeout 360 s, maxReceiveCount 5 (then the DLQ), worker max_attempts 3.

Two different endings exist, and the tests pin both:

1. The worker CLAIMED the capture and failed (for example while reading the
   territories). Every claim counts as an attempt. On the 4th delivery the worker
   sees 3 attempts, marks the capture FAILED and deletes the message. The DLQ stays
   empty. The player sees FAILED.
2. The worker could not even read or claim the capture (DynamoDB down), or the
   message cannot be understood. Nothing counts as an attempt. After 5 deliveries
   SQS moves the message to the DLQ. The capture is NOT changed: it stays PENDING.
   Someone has to deal with the DLQ (see docs/WORKER_DESIGN_PROPOSAL.md).
"""

import json

import pytest

from support import routes
from support.aws import MAX_RECEIVE_COUNT
from support.emulator import SqsToLambda
from support.faults import throttled
from support.players import PLAYER_A

MAX_ATTEMPTS = 3


def crash(operation):
    """Not a DynamoDB error: a bug. It must be retried like any other failure."""
    return RuntimeError("injected bug")


def put_raw_message(aws, body, group="world"):
    aws.sqs.send_message(
        QueueUrl=aws.queue_url,
        MessageBody=body,
        MessageGroupId=group,
        MessageDeduplicationId=f"raw-{abs(hash(body))}",
    )


# -- ending 1: claimed, failed, then FAILED --------------------------------------


@pytest.mark.parametrize("error", [throttled, crash], ids=["dynamodb-error", "bug"])
def test_a_capture_that_keeps_failing_ends_as_failed(
    api, aws, worker, poller, now, error
):
    worker.faults.fail("scan", error)  # the world cannot be read, every time
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]

    deliveries = poller.drain()

    # 3 attempts fail (each one is kept for a retry), the 4th delivery gives up.
    assert [d.error is not None for d in deliveries] == [True] * MAX_ATTEMPTS + [False]
    assert [d.receive_count for d in deliveries] == [1, 2, 3, 4]
    assert deliveries[-1].deleted
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.counts(aws.dlq_url) == (0, 0)  # SQS never had to give up

    status, shown = api.status(capture_id)
    assert status == 200
    assert shown["status"] == "FAILED"
    assert shown["error"]["code"] == "CAPTURE_PROCESSING_FAILED"
    assert "result" not in shown
    record = aws.capture(capture_id)
    assert record["attemptCount"] == MAX_ATTEMPTS
    assert "leaseExpiresAt" not in record
    assert aws.territory(PLAYER_A) is None


def test_a_temporary_failure_is_retried_and_then_succeeds(
    api, aws, worker, poller, now
):
    worker.faults.fail("scan", times=2)
    _, body = api.submit(routes.square(now))

    deliveries = poller.drain()

    assert [d.error is not None for d in deliveries] == [True, True, False]
    assert deliveries[-1].deleted
    record = aws.capture(body["captureId"])
    assert record["status"] == "SUCCEEDED"
    assert record["attemptCount"] == 3
    assert aws.territory(PLAYER_A)["version"] == 1  # written once
    assert aws.counts(aws.dlq_url) == (0, 0)


def test_a_failure_during_the_commit_changes_nothing(api, aws, worker, poller, now):
    """The territory writes and the capture result are one transaction. If it fails,
    neither is written, and the retry starts from a clean state."""
    worker.faults.fail("transact_write_items", times=1)
    _, body = api.submit(routes.square(now))

    first = poller.poll()
    assert first.error is not None
    assert aws.territory(PLAYER_A) is None
    assert aws.capture(body["captureId"])["status"] == "PROCESSING"

    second = poller.poll()
    assert second.error is None
    assert aws.capture(body["captureId"])["status"] == "SUCCEEDED"
    assert aws.territory(PLAYER_A)["version"] == 1


def test_the_lease_must_be_over_when_the_message_comes_back(
    api, aws, worker, clock, now
):
    """Why the lease (120 s) must not be longer than the visibility timeout (360 s):
    a message that comes back while the lease is still valid cannot be processed,
    but it still counts as a delivery towards the DLQ."""
    worker.faults.fail("scan", times=1)
    _, body = api.submit(routes.square(now))
    short_wait = SqsToLambda(aws, worker.invoke, clock, visibility_timeout_s=30)

    failed = short_wait.poll()  # claims, then fails; only 30 s pass before the next
    again = short_wait.poll()  # the lease (120 s) is still valid

    assert failed.error is not None
    assert again.error == "RetryLater"
    assert aws.capture(body["captureId"])["attemptCount"] == 1
    assert again.receive_count == 2  # SQS counted it


# -- ending 2: never claimed, so the DLQ ------------------------------------------


def test_when_dynamodb_is_down_the_message_ends_in_the_dlq(
    api, aws, worker, poller, now
):
    worker.faults.fail("get_item")  # the worker cannot even read the capture
    _, body = api.submit(routes.square(now))
    (original,) = aws.peek(aws.queue_url)  # (counts as one delivery)

    deliveries = poller.drain()

    # SQS delivers at most maxReceiveCount times in total, then moves the message.
    assert len(deliveries) == MAX_RECEIVE_COUNT - 1
    assert all(d.error == "RetryLater" for d in deliveries)
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.counts(aws.dlq_url) == (1, 0)

    (dead,) = aws.peek(aws.dlq_url)
    assert dead["Body"] == original["Body"]  # the whole message, ready to re-drive
    assert dead["Attributes"]["MessageGroupId"] == "world"

    # Nobody told the capture. It still looks PENDING to the player.
    worker.faults.clear()
    assert api.status(body["captureId"])[1]["status"] == "PENDING"
    record = aws.capture(body["captureId"])
    assert "attemptCount" not in record


def test_a_message_that_cannot_be_read_ends_in_the_dlq(aws, poller):
    put_raw_message(aws, "this is not json")

    deliveries = poller.drain()

    assert len(deliveries) == MAX_RECEIVE_COUNT
    assert all(d.error == "RetryLater" for d in deliveries)
    assert aws.counts(aws.dlq_url) == (1, 0)
    assert aws.item_count() == 0


def test_a_message_without_a_capture_record_ends_in_the_dlq(aws, poller):
    """Valid message, but the API never wrote the record (or it is gone)."""
    body = json.dumps(
        {
            "schemaVersion": 1,
            "captureId": "capture_" + "0" * 32,
            "playerId": PLAYER_A,
            "route": {
                "encoding": "gzip+base64",
                "data": "H4sIAAAAAAAC/wMAAAAAAAAAAAA=",
            },
        }
    )
    put_raw_message(aws, body)

    deliveries = poller.drain()

    assert len(deliveries) == MAX_RECEIVE_COUNT
    assert aws.counts(aws.dlq_url) == (1, 0)
    assert aws.item_count() == 0  # the worker created nothing


def test_a_message_for_another_player_is_never_processed(api, aws, poller, now):
    """The capture belongs to PLAYER_A. A message that names another player id is
    refused until it reaches the DLQ."""
    _, body = api.submit(routes.square(now))
    (message,) = aws.peek(aws.queue_url)
    aws.sqs.purge_queue(QueueUrl=aws.queue_url)
    forged = json.loads(message["Body"])
    forged["playerId"] = "someone-else-0000000000"
    put_raw_message(aws, json.dumps(forged))

    poller.drain()

    assert aws.counts(aws.dlq_url) == (1, 0)
    assert aws.capture(body["captureId"])["status"] == "PENDING"
    assert aws.territory("someone-else-0000000000") is None
    assert aws.territory(PLAYER_A) is None


def test_a_readable_message_with_a_broken_route_is_failed_not_retried(
    api, aws, poller, now
):
    """The ids are valid but the route data is damaged. Retrying cannot help, so the
    worker marks the capture FAILED and deletes the message."""
    _, body = api.submit(routes.square(now))
    (message,) = aws.peek(aws.queue_url)
    aws.sqs.purge_queue(QueueUrl=aws.queue_url)
    damaged = json.loads(message["Body"])
    damaged["route"]["data"] = "not-base64-or-gzip"
    put_raw_message(aws, json.dumps(damaged))

    (delivery,) = poller.drain()

    assert delivery.error is None and delivery.deleted
    _, shown = api.status(body["captureId"])
    assert shown["status"] == "FAILED"
    assert shown["error"]["code"] == "CAPTURE_PROCESSING_FAILED"
    assert aws.counts(aws.dlq_url) == (0, 0)
