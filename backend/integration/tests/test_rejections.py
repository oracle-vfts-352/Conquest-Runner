"""Scenario 5: an invalid capture is rejected correctly.

A rejection is a final answer, not a failure: the message is deleted (never retried,
never in the DLQ), the capture ends REJECTED with a stable error code, and no land
changes hands.
"""

import json

import pytest

from support import routes
from support.players import PLAYER_A, PLAYER_B
from support.schema import CAPTURE_AFTER_REJECTION

# route builder, code the app sees (docs/API_CONTRACT.md section 6.2)
REJECTED_ROUTES = [
    pytest.param(routes.too_short, "ROUTE_TOO_SHORT", id="too-short"),
    pytest.param(routes.not_closed, "LOOP_NOT_CLOSED", id="loop-not-closed"),
    pytest.param(routes.too_fast, "SPEED_NOT_PLAUSIBLE", id="too-fast"),
    pytest.param(routes.outside_area, "OUTSIDE_SUPPORTED_AREA", id="outside-area"),
]


@pytest.mark.parametrize("build_route, code", REJECTED_ROUTES)
def test_a_rejected_capture_is_final(api, aws, poller, now, build_route, code):
    status, body = api.submit(build_route(now))
    assert status == 202  # the API accepts it; the worker decides

    (delivery,) = poller.drain()

    assert delivery.error is None and delivery.deleted  # no retry
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.counts(aws.dlq_url) == (0, 0)

    status, shown = api.status(body["captureId"])
    assert status == 200
    assert shown["status"] == "REJECTED"
    assert shown["error"]["code"] == code
    assert shown["error"]["message"]
    assert "result" not in shown

    record = aws.capture(body["captureId"])
    assert set(record) == CAPTURE_AFTER_REJECTION
    assert record["attemptCount"] == 1
    assert "leaseExpiresAt" not in record
    assert aws.territory(PLAYER_A) is None  # nothing was written


def test_a_rejection_does_not_change_existing_land(api, aws, poller, now):
    api.submit(routes.square(now), sub=PLAYER_A)
    poller.drain()
    before = aws.territory(PLAYER_A)

    api.submit(routes.not_closed(now), sub=PLAYER_A)
    poller.drain()

    assert aws.territory(PLAYER_A) == before


def test_an_error_message_does_not_leak_coordinates_or_ids(api, aws, poller, now):
    route = routes.not_closed(now)
    _, body = api.submit(route)
    poller.drain()

    text = json.dumps(api.status(body["captureId"])[1])
    assert PLAYER_A not in text
    assert str(route[0]["latitude"]) not in text
    assert str(route[0]["longitude"]) not in text


def test_a_capture_that_changes_too_many_territories_is_rejected(api, aws, poller, now):
    """91 players own a small square each. One big capture would change all of them,
    more than the 90 the worker allows (and than one DynamoDB transaction can hold
    with the capture record). It is rejected as a whole: nobody loses any land."""
    players = [f"owner-{number:03d}-0000000000" for number in range(91)]
    for index, player in enumerate(players):
        column, row = index % 10, index // 10
        route = routes.square(
            now,
            east_m=column * 100.0 + 20.0,
            north_m=row * 100.0 + 20.0,
            side_m=60.0,
            step_m=3.0,
            speed_mps=1.5,
        )
        api.submit(route, sub=player)
    deliveries = poller.drain(limit=200)
    assert len(deliveries) == 91 and all(d.error is None for d in deliveries)
    before = {player: aws.territory(player) for player in players}
    assert all(item["version"] == 1 for item in before.values())

    # One 1.1 km square over all of them.
    status, body = api.submit(routes.square(now, side_m=1100.0), sub=PLAYER_B)
    assert status == 202
    poller.drain()

    status, shown = api.status(body["captureId"], sub=PLAYER_B)
    assert shown["status"] == "REJECTED"
    assert shown["error"]["code"] == "TOO_MANY_AFFECTED_TERRITORIES"
    assert aws.territory(PLAYER_B) is None
    assert {player: aws.territory(player) for player in players} == before
