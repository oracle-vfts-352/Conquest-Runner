"""Scenario 1: the API accepts a capture and puts one message in the queue.

Also pins the contract the worker depends on: the message format, the queue
attributes, and the capture item the API writes.
"""

import json

import pytest
from botocore.exceptions import ClientError

from support import routes
from support.aws import MAX_MESSAGE_BYTES
from support.faults import throttled
from support.players import PLAYER_A, PLAYER_B
from support.schema import CAPTURE_AFTER_API

KEY = "integration-key-0001"


def unavailable(operation):
    return ClientError(
        {"Error": {"Code": "ServiceUnavailable", "Message": "injected"}}, operation
    )


def stored_capture_ids(aws):
    items = aws.dynamodb.scan(TableName=aws.table_name)["Items"]
    return [item["captureId"]["S"] for item in items]


def test_submit_puts_one_message_in_the_queue(api, aws, worker_side, now):
    route = routes.square(now)
    status, body = api.submit(route, key=KEY)

    assert status == 202
    assert body["status"] == "PENDING"
    capture_id = body["captureId"]
    assert body["statusUrl"] == f"/api/v1/captures/{capture_id}"

    waiting, in_flight = aws.counts(aws.queue_url)
    assert (waiting, in_flight) == (1, 0)

    (message,) = aws.peek(aws.queue_url)
    attributes = message["Attributes"]
    assert attributes["MessageGroupId"] == "world"
    assert attributes["MessageDeduplicationId"] == capture_id

    envelope = json.loads(message["Body"])
    assert set(envelope) == {"schemaVersion", "captureId", "playerId", "route"}
    assert envelope["schemaVersion"] == 1
    assert envelope["captureId"] == capture_id
    assert envelope["playerId"] == PLAYER_A
    assert envelope["route"]["encoding"] == "gzip+base64"
    assert len(message["Body"].encode()) <= MAX_MESSAGE_BYTES

    # The worker's own parser accepts the message the API wrote.
    job = worker_side.messages.parse_message(message["Body"])
    assert job.capture_id == capture_id
    assert job.player_id == PLAYER_A
    assert len(job.samples) == len(route)
    assert job.samples[0].latitude == pytest.approx(route[0]["latitude"])
    assert job.samples[0].accuracy_meters == route[0]["accuracyMeters"]


def test_submit_writes_a_pending_capture_record(api, aws, now):
    _, body = api.submit(routes.square(now), key=KEY)

    record = aws.capture(body["captureId"])
    assert set(record) == CAPTURE_AFTER_API
    assert record["PK"] == f"CAPTURE#{body['captureId']}"
    assert record["SK"] == "META"
    assert record["status"] == "PENDING"
    assert record["playerId"] == PLAYER_A
    assert record["captureId"] == body["captureId"]
    # createdAt and updatedAt use the same text format the worker writes.
    assert record["createdAt"].endswith("Z") and record["updatedAt"].endswith("Z")

    status, shown = api.status(body["captureId"])
    assert status == 200
    assert shown["status"] == "PENDING"
    assert "result" not in shown and "error" not in shown


def test_the_same_key_is_not_sent_twice(api, aws, now):
    route = routes.square(now)
    first_status, first = api.submit(route, key=KEY)
    second_status, second = api.submit(route, key=KEY)

    assert (first_status, second_status) == (202, 200)
    assert second["captureId"] == first["captureId"]
    assert aws.counts(aws.queue_url) == (1, 0)
    assert aws.item_count() == 1


def test_the_same_key_with_another_route_is_a_conflict(api, aws, now):
    api.submit(routes.square(now), key=KEY)
    status, body = api.submit(routes.square(now, east_m=500.0), key=KEY)

    assert status == 409
    assert body["error"]["code"]
    assert aws.counts(aws.queue_url) == (1, 0)


def test_two_players_may_use_the_same_key(api, aws, now):
    route = routes.square(now)
    _, first = api.submit(route, key=KEY, sub=PLAYER_A)
    _, second = api.submit(route, key=KEY, sub=PLAYER_B)

    assert first["captureId"] != second["captureId"]
    assert aws.counts(aws.queue_url) == (2, 0)


def test_an_invalid_request_creates_nothing(api, aws, now):
    status, _ = api.submit(routes.square(now)[:3], key=KEY)  # fewer than 4 samples

    assert status == 400
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.item_count() == 0


def test_a_request_without_verified_claims_creates_nothing(api, aws, now):
    status, _ = api.submit(routes.square(now), key=KEY, sub=None)

    assert status == 401
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.item_count() == 0


def test_a_missing_idempotency_key_creates_nothing(api, aws, now):
    status, _ = api.request(
        "POST", "/api/v1/captures", body={"route": routes.square(now)}
    )

    assert status == 400
    assert aws.counts(aws.queue_url) == (0, 0)


def test_a_queue_failure_is_retried_with_the_same_key(api, api_faults, aws, now):
    """The record is written first. If the queue is down the API answers 503 and the
    capture stays invisible (404). The same request later finishes the job."""
    api_faults.fail("send_message", unavailable, times=1)
    route = routes.square(now)

    status, _ = api.submit(route, key=KEY)
    assert status == 503
    assert aws.counts(aws.queue_url) == (0, 0)
    (capture_id,) = stored_capture_ids(aws)
    assert aws.capture(capture_id)["status"] == "RECEIVED"
    assert api.status(capture_id)[0] == 404  # RECEIVED is not shown to the player

    status, body = api.submit(route, key=KEY)
    assert status == 202
    assert body["captureId"] == capture_id
    assert aws.counts(aws.queue_url) == (1, 0)
    assert aws.capture(capture_id)["status"] == "PENDING"


def test_a_lost_pending_update_does_not_queue_a_second_message(
    api, api_faults, aws, now
):
    """The message was sent but the update to PENDING failed. The retry sends the
    same message again. The FIFO deduplication id (the capture id) drops it."""
    api_faults.fail("update_item", throttled, times=1)
    route = routes.square(now)

    status, _ = api.submit(route, key=KEY)
    assert status == 503
    assert aws.counts(aws.queue_url) == (1, 0)
    (capture_id,) = stored_capture_ids(aws)
    assert aws.capture(capture_id)["status"] == "RECEIVED"

    status, body = api.submit(route, key=KEY)
    assert status == 202 and body["captureId"] == capture_id
    assert aws.counts(aws.queue_url) == (1, 0)  # still one message
    assert aws.capture(capture_id)["status"] == "PENDING"


def test_another_player_cannot_see_the_capture(api, now):
    _, body = api.submit(routes.square(now), key=KEY, sub=PLAYER_A)

    status, _ = api.status(body["captureId"], sub=PLAYER_B)
    assert status == 404
