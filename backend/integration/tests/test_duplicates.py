"""Scenario 4: a capture is never processed twice.

SQS delivers a message at least once. The same message can come again after it was
handled, while another worker still holds it, or after a worker died half-way.
"""

import uuid

import pytest
from shapely.geometry import box

from support import routes
from support.players import PLAYER_A, PLAYER_B

LEASE_S = 120


def send_again(aws, body):
    """What SQS does when it delivers the same message a second time: the same body
    in the queue again. (A new deduplication id gets past FIFO deduplication.)"""
    aws.sqs.send_message(
        QueueUrl=aws.queue_url,
        MessageBody=body,
        MessageGroupId="world",
        MessageDeduplicationId=f"again-{uuid.uuid4().hex}",
    )


def test_a_message_delivered_twice_is_processed_once(api, aws, poller, now):
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    (message,) = aws.peek(aws.queue_url)
    poller.drain()
    capture_before = aws.capture(capture_id)
    territory_before = aws.territory(PLAYER_A)
    assert territory_before["version"] == 1

    send_again(aws, message["Body"])
    (second,) = poller.drain()

    assert second.error is None and second.deleted  # answered and removed
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.capture(capture_id) == capture_before  # not claimed again
    assert aws.territory(PLAYER_A) == territory_before  # not written again
    assert aws.capture(capture_id)["attemptCount"] == 1


def test_a_rejected_capture_is_not_processed_again(api, aws, poller, now):
    _, body = api.submit(routes.too_short(now))
    (message,) = aws.peek(aws.queue_url)
    poller.drain()
    before = aws.capture(body["captureId"])
    assert before["status"] == "REJECTED"

    send_again(aws, message["Body"])
    (second,) = poller.drain()

    assert second.deleted
    assert aws.capture(body["captureId"]) == before


def test_a_duplicate_does_not_take_land_a_second_time(api, aws, poller, now):
    """A captures, B takes half of it, then A's old message comes again."""
    _, first = api.submit(routes.square(now), sub=PLAYER_A)
    (message,) = aws.peek(aws.queue_url)
    poller.drain()
    api.submit(routes.square(now, east_m=150.0), sub=PLAYER_B)
    poller.drain()
    a_after_b = aws.territory(PLAYER_A)
    b_after = aws.territory(PLAYER_B)

    send_again(aws, message["Body"])
    poller.drain()

    # A's capture is final. Replaying it must not win the land back from B.
    assert aws.territory(PLAYER_A) == a_after_b
    assert aws.territory(PLAYER_B) == b_after
    assert aws.capture(first["captureId"])["attemptCount"] == 1


def test_a_message_that_arrives_while_another_worker_holds_it_is_kept(
    api, aws, worker, poller, clock, now
):
    """A first worker claimed the capture and has not finished (or died). The second
    delivery must not process it. It is kept, and comes back after the visibility
    timeout, when the lease is over."""
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    claim = worker.store.claim_capture(capture_id, clock.now(), LEASE_S)
    assert claim.claimed

    assert api.status(capture_id)[1]["status"] == "PROCESSING"

    first = poller.poll()  # the lease is still valid
    assert first.error == "RetryLater" and not first.deleted
    assert aws.counts(aws.queue_url) == (1, 0)  # still in the queue
    held = aws.capture(capture_id)
    assert held["status"] == "PROCESSING"
    assert held["attemptCount"] == 1  # the refused delivery did not count as a try
    assert held["attemptToken"] == claim.token
    assert aws.territory(PLAYER_A) is None

    second = poller.poll()  # the test clock moved by the visibility timeout (360 s)
    assert second.error is None and second.deleted
    done = aws.capture(capture_id)
    assert done["status"] == "SUCCEEDED"
    assert done["attemptCount"] == 2
    assert done["attemptToken"] != claim.token
    assert aws.territory(PLAYER_A)["version"] == 1


def test_only_one_worker_can_claim_a_capture(api, aws, worker, clock, now):
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]

    first = worker.store.claim_capture(capture_id, clock.now(), LEASE_S)
    second = worker.store.claim_capture(capture_id, clock.now(), LEASE_S)

    assert first.claimed and first.token
    assert not second.claimed
    assert second.state.status == "PROCESSING"
    assert aws.capture(capture_id)["attemptToken"] == first.token


def test_a_slow_worker_cannot_overwrite_the_second_workers_result(
    api, aws, worker, worker_side, clock, now
):
    """Worker 1 claims, is too slow, and its lease runs out. Worker 2 claims and
    finishes. When worker 1 finally tries to write, nothing may change."""
    _, body = api.submit(routes.square(now))
    capture_id = body["captureId"]
    store = worker.store
    ports = worker_side.ports

    slow = store.claim_capture(capture_id, clock.now(), LEASE_S)
    clock.advance(LEASE_S + 1)
    fast = store.claim_capture(capture_id, clock.now(), LEASE_S)
    assert fast.claimed and fast.token != slow.token

    def write(area):
        return [
            ports.TerritoryWrite(
                owner_id=PLAYER_A,
                public_id="public-id-1",
                color_index=3,
                geometry=box(135.19, 34.69, 135.20, 34.70),
                area_m2=area,
                expected_version=None,
            )
        ]

    result = {"capturedAreaM2": 1.0, "totalOwnedAreaM2": 1.0}
    store.commit_capture(capture_id, fast.token, clock.now(), write(1.0), result)
    after_fast = (aws.capture(capture_id), aws.territory(PLAYER_A))

    with pytest.raises(ports.OwnershipLostError):
        store.commit_capture(
            capture_id,
            slow.token,
            clock.now(),
            write(999.0),
            {"capturedAreaM2": 999.0, "totalOwnedAreaM2": 999.0},
        )
    with pytest.raises(ports.OwnershipLostError):
        store.finish_capture(
            capture_id, slow.token, "FAILED", clock.now(), {"code": "X"}
        )

    assert (aws.capture(capture_id), aws.territory(PLAYER_A)) == after_fast
    assert aws.territory(PLAYER_A)["areaM2"] == 1.0


def test_the_worker_may_finish_before_the_api_marks_pending(
    api, api_faults, aws, poller, now
):
    """The API sends the message first and marks PENDING second. If the worker is
    quick, the capture is already SUCCEEDED when the API's update runs. The update
    must not move it back to PENDING."""
    api_faults.before("update_item", poller.drain)  # the API's mark-PENDING call

    status, body = api.submit(routes.square(now))

    assert status == 202
    capture_id = body["captureId"]
    assert aws.capture(capture_id)["status"] == "SUCCEEDED"
    assert api.status(capture_id)[1]["status"] == "SUCCEEDED"
