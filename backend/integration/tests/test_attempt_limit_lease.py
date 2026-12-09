"""The attempt limit must not end a capture that another worker still holds.

The unit tests of the worker use a fake store. These tests run the real handler and
the real DynamoDB condition (on moto, which evaluates condition expressions) against
a capture that already used its attempts. The state is written straight into the
table, so the test does not depend on how the earlier attempts failed.
"""

import json

from support import routes
from support.emulator import SqsToLambda
from support.players import PLAYER_A

MAX_ATTEMPTS = 3
LEASE_S = 120


def put_state(aws, capture_id, *, status="PROCESSING", lease_at=None, token="tok-3"):
    """Make the capture look as it does after the last allowed attempt."""
    names = {"#s": "status"}
    values = {
        ":status": {"S": status},
        ":count": {"N": str(MAX_ATTEMPTS)},
        ":token": {"S": token},
    }
    expression = "SET #s = :status, attemptCount = :count, attemptToken = :token"
    if lease_at is not None:
        expression += ", leaseExpiresAt = :lease"
        values[":lease"] = {"N": str(lease_at)}
    aws.dynamodb.update_item(
        TableName=aws.table_name,
        Key={"PK": {"S": f"CAPTURE#{capture_id}"}, "SK": {"S": "META"}},
        UpdateExpression=expression,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def test_an_active_lease_is_not_overridden_by_the_attempt_limit(
    api, aws, worker, poller, clock, now
):
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    lease_end = clock.now().timestamp() + 60  # another worker, still running
    put_state(aws, capture_id, lease_at=lease_end)
    before = aws.capture(capture_id)

    delivery = poller.poll()

    assert delivery.error == "RetryLater"  # the message stays for a later delivery
    assert not delivery.deleted
    assert aws.capture(capture_id) == before  # nothing was written
    assert aws.capture(capture_id)["status"] == "PROCESSING"
    assert api.status(capture_id)[1]["status"] == "PROCESSING"
    assert aws.territory(PLAYER_A) is None
    assert aws.counts(aws.dlq_url) == (0, 0)


def test_an_expired_lease_lets_the_attempt_limit_fail_the_capture(
    api, aws, worker, poller, clock, now
):
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    put_state(aws, capture_id, lease_at=clock.now().timestamp() - 1)

    delivery = poller.poll()

    assert delivery.error is None and delivery.deleted
    shown = api.status(capture_id)[1]
    assert shown["status"] == "FAILED"
    assert shown["error"]["code"] == "CAPTURE_PROCESSING_FAILED"
    record = aws.capture(capture_id)
    assert "leaseExpiresAt" not in record and "result" not in record
    assert record["attemptCount"] == MAX_ATTEMPTS  # the limit does not claim again
    assert aws.territory(PLAYER_A) is None


def test_the_message_that_was_kept_fails_the_capture_once_the_lease_is_over(
    api, aws, worker, clock, now
):
    """The same capture, delivered twice: refused while the lease is valid, then
    failed when the message comes back after the lease has run out."""
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    put_state(aws, capture_id, lease_at=clock.now().timestamp() + LEASE_S)
    short_wait = SqsToLambda(aws, worker.invoke, clock, visibility_timeout_s=30)

    first = short_wait.poll()  # 30 s later the lease still has 90 s
    assert first.error == "RetryLater"
    assert aws.capture(capture_id)["status"] == "PROCESSING"

    clock.advance(LEASE_S)
    second = short_wait.poll()
    assert second.error is None and second.deleted
    assert aws.capture(capture_id)["status"] == "FAILED"


def test_an_unreadable_route_does_not_fail_a_capture_with_an_active_lease(
    api, aws, worker, poller, clock, now
):
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    (message,) = aws.peek(aws.queue_url)
    aws.sqs.purge_queue(QueueUrl=aws.queue_url)
    damaged = json.loads(message["Body"])
    damaged["route"]["data"] = "not-base64-or-gzip"
    aws.sqs.send_message(
        QueueUrl=aws.queue_url,
        MessageBody=json.dumps(damaged),
        MessageGroupId="world",
        MessageDeduplicationId="damaged-1",
    )
    aws.dynamodb.update_item(
        TableName=aws.table_name,
        Key={"PK": {"S": f"CAPTURE#{capture_id}"}, "SK": {"S": "META"}},
        UpdateExpression="SET #s = :s, attemptCount = :c, attemptToken = :t,"
        " leaseExpiresAt = :l",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":s": {"S": "PROCESSING"},
            ":c": {"N": "1"},
            ":t": {"S": "tok-1"},
            ":l": {"N": str(clock.now().timestamp() + 60)},
        },
    )

    delivery = poller.poll()

    assert delivery.error == "RetryLater"
    assert aws.capture(capture_id)["status"] == "PROCESSING"
