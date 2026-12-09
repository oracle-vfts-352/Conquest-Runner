"""The leaderboard and the capture history, end to end on moto.

The API Lambda and the worker Lambda run for real: a player submits a route, the
worker processes it, and the two read endpoints show the result. moto evaluates the
Scan filters and projections, but it is more lenient than DynamoDB (it accepts
reserved words), so the reserved-word rule is also checked in the API unit tests.
"""

import json

import pytest

from support import routes
from support.players import PLAYER_A, PLAYER_B

SQUARE_M2 = 90_000.0  # a 300 m square
SQUARE_M = 300.0
FIELDS = {"rank", "id", "isMine", "colorIndex", "areaM2", "updatedAt"}


def capture(api, poller, route, *, sub=True):
    status, body = api.submit(route, sub=sub)
    assert status == 202, body
    deliveries = poller.drain()
    assert deliveries and all(d.error is None for d in deliveries), deliveries
    return body["captureId"]


# ---- leaderboard ------------------------------------------------------------


def test_the_leaderboard_is_empty_before_the_first_capture(api):
    status, body = api.leaderboard()
    assert status == 200
    assert body["total"] == 0 and body["players"] == [] and body["me"] is None


def test_the_leaderboard_ranks_the_owners_of_land(api, aws, poller, now):
    capture(api, poller, routes.square(now), sub=PLAYER_A)
    # B's square covers the east half of A's square: A keeps 45,000, B owns 90,000.
    capture(api, poller, routes.square(now, east_m=150.0), sub=PLAYER_B)

    status, board = api.leaderboard(sub=PLAYER_A)

    assert status == 200 and board["total"] == 2
    first, second = board["players"]
    assert set(first) == FIELDS and set(second) == FIELDS
    assert (first["rank"], first["isMine"]) == (1, False)  # B
    assert (second["rank"], second["isMine"]) == (2, True)  # A
    assert first["areaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert second["areaM2"] == pytest.approx(SQUARE_M2 / 2, rel=0.02)
    assert first["id"] == aws.territory(PLAYER_B)["publicId"]
    assert second["id"] == aws.territory(PLAYER_A)["publicId"]
    assert first["colorIndex"] == aws.territory(PLAYER_B)["colorIndex"]
    assert board["me"] == {"rank": 2, "areaM2": second["areaM2"]}
    assert board["me"]["areaM2"] == pytest.approx(
        api.me(sub=PLAYER_A)[1]["currentAreaM2"], abs=0.01
    )

    _, from_b = api.leaderboard(sub=PLAYER_B)
    assert [p["isMine"] for p in from_b["players"]] == [True, False]
    assert from_b["me"]["rank"] == 1


def test_the_leaderboard_id_is_the_id_of_the_territory_on_the_map(api, poller, now):
    capture(api, poller, routes.square(now))
    _, board = api.leaderboard()
    _, collection = api.territories()
    (feature,) = collection["features"]
    assert board["players"][0]["id"] == feature["id"]


def test_the_leaderboard_never_shows_who_a_player_is(api, aws, poller, now):
    capture(api, poller, routes.square(now), sub=PLAYER_A)
    capture(api, poller, routes.square(now, east_m=150.0), sub=PLAYER_B)
    _, board = api.leaderboard(sub=PLAYER_A)
    text = json.dumps(board)
    for secret in (PLAYER_A, PLAYER_B, "ownerId", "playerId", "email", "displayName"):
        assert secret not in text
    owner_ids = {aws.territory(p)["ownerId"] for p in (PLAYER_A, PLAYER_B)}
    assert not any(owner in text for owner in owner_ids)


def test_a_player_who_lost_all_land_leaves_the_leaderboard(api, aws, poller, now):
    capture(
        api,
        poller,
        routes.square(now, east_m=100, north_m=100, side_m=100.0),
        sub=PLAYER_A,
    )
    capture(api, poller, routes.square(now), sub=PLAYER_B)  # covers all of A's land
    assert aws.territory(PLAYER_A)["areaM2"] == 0  # the empty item stays

    _, board = api.leaderboard(sub=PLAYER_A)

    assert board["total"] == 1 and board["me"] is None
    assert [p["isMine"] for p in board["players"]] == [False]


def test_the_leaderboard_pages_after_sorting(api, poller, now):
    # Two other players with land that does not overlap: 300 m and 100 m squares.
    capture(
        api,
        poller,
        routes.square(now, east_m=3000, side_m=100.0),
        sub="small-0000000000001",
    )
    capture(
        api,
        poller,
        routes.square(now, east_m=1000, side_m=300.0),
        sub="large-0000000000002",
    )

    _, everyone = api.leaderboard()  # the caller (PLAYER_A) owns nothing
    assert [p["rank"] for p in everyone["players"]] == [1, 2]
    assert everyone["players"][0]["areaM2"] > everyone["players"][1]["areaM2"]

    _, second_page = api.leaderboard(limit=1, offset=1)
    assert second_page["total"] == 2
    assert [p["rank"] for p in second_page["players"]] == [2]
    assert second_page["players"][0]["id"] == everyone["players"][1]["id"]
    assert second_page["me"] is None


@pytest.mark.parametrize(
    "query",
    [{"limit": "0"}, {"limit": "51"}, {"limit": "x"}, {"offset": "-1"}],
)
def test_the_leaderboard_rejects_bad_paging(api, query):
    status, body = api.request("GET", "/api/v1/leaderboard", query=query)
    assert (status, body["error"]["code"]) == (400, "INVALID_REQUEST")


def test_the_leaderboard_needs_a_signed_in_player(api):
    status, body = api.leaderboard(sub=None)
    assert (status, body["error"]["code"]) == (401, "UNAUTHORIZED")


# ---- history ----------------------------------------------------------------


def test_the_history_is_empty_before_the_first_capture(api):
    assert api.history() == (200, {"captures": [], "nextCursor": None})


def test_the_history_lists_every_visible_status_newest_first(
    api, api_faults, aws, poller, now
):
    from support.faults import throttled

    done = capture(api, poller, routes.square(now))  # SUCCEEDED
    rejected = capture(api, poller, routes.too_short(now))  # REJECTED
    status, body = api.submit(routes.square(now))  # accepted, not yet processed
    assert status == 202
    waiting = body["captureId"]  # PENDING
    api_faults.fail("send_message", lambda op: throttled(op), times=1)
    failed_status, _ = api.submit(routes.square(now, east_m=900))  # RECEIVED: hidden
    assert failed_status == 503

    code, history = api.history()

    assert code == 200 and history["nextCursor"] is None
    assert [c["captureId"] for c in history["captures"]] == [waiting, rejected, done]
    assert [c["status"] for c in history["captures"]] == [
        "PENDING",
        "REJECTED",
        "SUCCEEDED",
    ]
    assert "result" not in history["captures"][0]
    assert history["captures"][1]["error"]["code"] == "ROUTE_TOO_SHORT"
    assert "result" not in history["captures"][1]
    # a PROCESSING capture is listed too
    aws.dynamodb.update_item(
        TableName=aws.table_name,
        Key={"PK": {"S": f"CAPTURE#{waiting}"}, "SK": {"S": "META"}},
        UpdateExpression="SET #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": {"S": "PROCESSING"}},
    )
    assert api.history()[1]["captures"][0]["status"] == "PROCESSING"


def test_an_entry_of_the_history_is_what_the_status_endpoint_returns(api, poller, now):
    done = capture(api, poller, routes.square(now))
    _, history = api.history()
    assert history["captures"] == [api.status(done)[1]]


def test_a_successful_capture_in_the_history_has_distance_and_duration(
    api, aws, poller, now
):
    capture(api, poller, routes.square(now))
    _, history = api.history()
    (entry,) = history["captures"]
    result = entry["result"]
    assert set(result) == {
        "capturedAreaM2",
        "totalOwnedAreaM2",
        "distanceM",
        "durationS",
    }
    assert result["capturedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert result["distanceM"] == pytest.approx(4 * SQUARE_M, rel=0.02)
    # 300 m squares walked at 2.5 m/s: 4 * 300 / 2.5 = 480 s
    assert result["durationS"] == pytest.approx(480, rel=0.02)


def test_a_capture_that_gains_no_land_also_has_distance_and_duration(api, poller, now):
    capture(api, poller, routes.square(now))
    second = capture(api, poller, routes.square(now))  # same square, new key
    _, history = api.history()
    entry = next(c for c in history["captures"] if c["captureId"] == second)
    assert entry["status"] == "SUCCEEDED" and entry["result"]["capturedAreaM2"] == 0
    assert entry["result"]["distanceM"] == pytest.approx(4 * SQUARE_M, rel=0.02)
    assert entry["result"]["durationS"] == pytest.approx(480, rel=0.02)


def test_a_player_sees_only_their_own_history(api, poller, now):
    mine = capture(api, poller, routes.square(now), sub=PLAYER_A)
    theirs = capture(api, poller, routes.square(now, east_m=900), sub=PLAYER_B)
    _, a = api.history(sub=PLAYER_A)
    _, b = api.history(sub=PLAYER_B)
    assert [c["captureId"] for c in a["captures"]] == [mine]
    assert [c["captureId"] for c in b["captures"]] == [theirs]


def test_the_history_pages_with_the_cursor(api, poller, now):
    made = [
        capture(api, poller, routes.square(now, east_m=900 * n)) for n in range(1, 4)
    ]
    expected = list(reversed(made))

    _, first = api.history(limit=2)
    assert [c["captureId"] for c in first["captures"]] == expected[:2]
    assert first["nextCursor"] is not None
    _, second = api.history(limit=2, cursor=first["nextCursor"])
    assert [c["captureId"] for c in second["captures"]] == expected[2:]
    assert second["nextCursor"] is None


def test_captures_with_the_same_created_at_are_not_lost_at_a_page_boundary(
    api, aws, poller, now
):
    """The reason for the cursor holding the capture id. Two captures get exactly
    the same createdAt; a page ends between them."""
    made = [
        capture(api, poller, routes.square(now, east_m=900 * n)) for n in range(1, 4)
    ]
    for capture_id in made:
        aws.dynamodb.update_item(
            TableName=aws.table_name,
            Key={"PK": {"S": f"CAPTURE#{capture_id}"}, "SK": {"S": "META"}},
            UpdateExpression="SET createdAt = :t",
            ExpressionAttributeValues={":t": {"S": "2026-12-06T10:00:00Z"}},
        )

    seen, cursor = [], None
    for _ in range(5):
        _, page = api.history(limit=1, cursor=cursor)
        seen += [c["captureId"] for c in page["captures"]]
        cursor = page["nextCursor"]
        if cursor is None:
            break

    assert sorted(seen) == sorted(made) and len(seen) == 3  # none lost, none twice


@pytest.mark.parametrize(
    "query",
    [
        {"limit": "0"},
        {"limit": "51"},
        {"cursor": "garbage"},
        {"cursor": "2026-12-06T10:00:00Z"},
    ],
)
def test_the_history_rejects_bad_parameters(api, query):
    status, body = api.request("GET", "/api/v1/captures", query=query)
    assert (status, body["error"]["code"]) == (400, "INVALID_REQUEST")


def test_the_history_needs_a_signed_in_player(api):
    status, body = api.history(sub=None)
    assert (status, body["error"]["code"]) == (401, "UNAUTHORIZED")


def test_the_history_hides_the_internal_fields(api, aws, poller, now):
    capture_id = capture(api, poller, routes.square(now))
    record = aws.capture(capture_id)
    _, history = api.history()
    text = json.dumps(history)
    for secret in (PLAYER_A, record["requestHash"], record["attemptToken"]):
        assert secret not in text
    for name in ("playerId", "requestHash", "attemptToken", "attemptCount"):
        assert name not in text


def test_the_scan_itself_leaves_out_received_and_other_players(
    api, api_side, api_faults, aws, poller, now
):
    """The service filters again, so the end-to-end tests cannot tell whether the
    DynamoDB filter works. This one reads straight from the repository on moto."""
    from support.faults import throttled

    done = capture(api, poller, routes.square(now), sub=PLAYER_A)
    capture(api, poller, routes.square(now, east_m=900), sub=PLAYER_B)
    api_faults.fail("send_message", lambda op: throttled(op), times=1)
    assert api.submit(routes.square(now, east_m=1800), sub=PLAYER_A)[0] == 503
    stored = [
        item
        for item in aws.dynamodb.scan(TableName=aws.table_name)["Items"]
        if item["PK"]["S"].startswith("CAPTURE#") and item["playerId"]["S"] == PLAYER_A
    ]
    assert sorted(item["status"]["S"] for item in stored) == ["RECEIVED", "SUCCEEDED"]

    repository = api_side.capture_lambda.DynamoDbCaptureRepository(
        aws.dynamodb, aws.table_name
    )
    found = repository.list_for_player(PLAYER_A)

    assert [(r.capture_id, r.status) for r in found] == [(done, "SUCCEEDED")]
