"""GET /api/v1/leaderboard: ranking, privacy, paging, the DynamoDB reader. No AWS."""

import json
from datetime import UTC, datetime

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fakes import FakeCaptureQueue, FakeCaptureRepository, FakeRouteStore

import capture_lambda
from capture_service import CaptureService
from http_api import LEADERBOARD_PATH, handle_request
from leaderboard_api import LeaderboardService, RankedTerritory
from leaderboard_repository import (
    PROJECTION,
    DynamoDbLeaderboardReader,
    ranked_from_item,
)
from ports import StorageUnavailableError

NOW = datetime(2026, 12, 7, 5, 0, 0, tzinfo=UTC)


def when(text):
    return datetime.fromisoformat(text)


def entry(owner, area, updated="2026-12-06T10:00:00Z", color=3, public=None):
    return RankedTerritory(
        owner_id=owner,
        public_id=public or f"pub-{owner}",
        color_index=color,
        area_m2=area,
        updated_at=when(updated),
    )


class FakeReader:
    def __init__(self, records=()):
        self.records = list(records)
        self.fail = False
        self.reads = 0

    def list_ranked_territories(self):
        self.reads += 1
        if self.fail:
            raise StorageUnavailableError("fake")
        return list(self.records)


def board(*records):
    return LeaderboardService(FakeReader(records), clock=lambda: NOW)


def event(query=None, sub="sub-a", method="GET", path=LEADERBOARD_PATH):
    claims = {"sub": sub} if sub else {}
    return {
        "version": "2.0",
        "rawPath": path,
        "queryStringParameters": query,
        "requestContext": {
            "requestId": "r1",
            "http": {"method": method},
            "authorizer": {"jwt": {"claims": claims}},
        },
    }


def call(leaderboard, query=None, sub="sub-a"):
    capture = CaptureService(
        FakeCaptureRepository(), FakeRouteStore(), FakeCaptureQueue()
    )
    response = handle_request(event(query, sub), capture, leaderboard=leaderboard)
    return response["statusCode"], json.loads(response["body"]), response


# ---- ranking ----------------------------------------------------------------


def test_players_are_ranked_by_area_largest_first_with_consecutive_ranks():
    status, body, _ = call(
        board(entry("b", 500), entry("a", 1200.5), entry("c", 800)), sub="b"
    )
    assert status == 200
    assert body["generatedAt"] == "2026-12-07T05:00:00Z"
    assert body["total"] == 3
    assert [(p["rank"], p["id"]) for p in body["players"]] == [
        (1, "pub-a"),
        (2, "pub-c"),
        (3, "pub-b"),
    ]
    assert body["me"] == {"rank": 3, "areaM2": 500}


def test_each_player_has_exactly_the_documented_fields():
    _, body, _ = call(board(entry("a", 1234.567, color=7)), sub="a")
    assert body["players"] == [
        {
            "rank": 1,
            "id": "pub-a",
            "isMine": True,
            "colorIndex": 7,
            "areaM2": 1234.57,
            "updatedAt": "2026-12-06T10:00:00Z",
        }
    ]


def test_is_mine_marks_only_the_caller():
    _, body, _ = call(board(entry("a", 900), entry("b", 800)), sub="b")
    assert [(p["id"], p["isMine"]) for p in body["players"]] == [
        ("pub-a", False),
        ("pub-b", True),
    ]


def test_equal_areas_go_to_the_player_who_reached_it_first():
    _, body, _ = call(
        board(
            entry("late", 1000, updated="2026-12-06T12:00:00Z"),
            entry("early", 1000, updated="2026-12-06T09:00:00Z"),
        )
    )
    assert [p["id"] for p in body["players"]] == ["pub-early", "pub-late"]
    assert [p["rank"] for p in body["players"]] == [1, 2]  # consecutive, no shared rank


def test_the_tie_break_compares_times_not_text():
    """'…:00Z' (no fraction) is the same second as '…:00.000001Z' plus nothing. As
    text, 'Z' sorts after '.', so '…:00Z' would wrongly come after '…:00.5Z'."""
    whole = entry("whole", 1000, updated="2026-12-06T10:00:00Z", public="p2")
    fraction = entry(
        "fraction", 1000, updated="2026-12-06T10:00:00.500000Z", public="p1"
    )
    _, body, _ = call(board(fraction, whole))
    assert [p["id"] for p in body["players"]] == ["p2", "p1"]  # 10:00:00 is earlier


def test_a_full_tie_is_decided_by_the_public_id():
    _, body, _ = call(
        board(entry("x", 1000, public="pub-b"), entry("y", 1000, public="pub-a"))
    )
    assert [p["id"] for p in body["players"]] == ["pub-a", "pub-b"]


def test_the_order_does_not_depend_on_the_order_the_reader_returns():
    records = [entry(name, area) for name, area in (("a", 5), ("b", 9), ("c", 7))]
    forward = call(board(*records))[1]["players"]
    backward = call(board(*reversed(records)))[1]["players"]
    assert forward == backward


def test_areas_that_look_equal_are_a_tie():
    """The player sees 2 decimals, so 10.001 and 10.004 are equal on screen and the
    older updatedAt decides, not the invisible third decimal."""
    _, body, _ = call(
        board(
            entry("a", 10.004, updated="2026-12-06T12:00:00Z"),
            entry("b", 10.001, updated="2026-12-06T09:00:00Z"),
        )
    )
    assert [p["id"] for p in body["players"]] == ["pub-b", "pub-a"]


def test_players_who_own_nothing_are_not_ranked():
    status, body, _ = call(board(entry("a", 0), entry("b", 0.004), entry("c", 5)))
    assert status == 200 and body["total"] == 1
    assert [p["id"] for p in body["players"]] == ["pub-c"]


def test_me_is_null_for_a_caller_who_owns_nothing():
    _, body, _ = call(board(entry("a", 100)), sub="stranger")
    assert body["me"] is None and body["total"] == 1


def test_an_empty_leaderboard():
    status, body, _ = call(board())
    assert status == 200
    assert body == {
        "generatedAt": "2026-12-07T05:00:00Z",
        "total": 0,
        "players": [],
        "me": None,
    }


# ---- paging -----------------------------------------------------------------


def many(count):
    return [entry(f"o{n:03d}", 1000 + n) for n in range(count)]


def test_the_default_page_is_20_players():
    _, body, _ = call(board(*many(30)))
    assert body["total"] == 30 and len(body["players"]) == 20
    assert [p["rank"] for p in body["players"]] == list(range(1, 21))


def test_limit_and_offset_cut_the_page_after_sorting():
    _, body, _ = call(board(*many(30)), {"limit": "5", "offset": "10"})
    assert [p["rank"] for p in body["players"]] == [11, 12, 13, 14, 15]
    assert body["total"] == 30
    assert body["players"][0]["id"] == "pub-o019"  # the 11th largest of 30


def test_me_shows_the_rank_even_when_the_caller_is_outside_the_page():
    _, body, _ = call(board(*many(30)), {"limit": "3"}, sub="o000")  # the smallest
    assert [p["isMine"] for p in body["players"]] == [False, False, False]
    assert body["me"] == {"rank": 30, "areaM2": 1000}


def test_an_offset_past_the_end_is_an_empty_page_not_an_error():
    status, body, _ = call(board(*many(3)), {"offset": "100"})
    assert status == 200 and body["players"] == [] and body["total"] == 3


@pytest.mark.parametrize(
    "query",
    [
        {"limit": "0"},
        {"limit": "51"},
        {"limit": "-1"},
        {"limit": "abc"},
        {"limit": ""},
        {"offset": "-1"},
        {"offset": "x"},
        {"limit": "5", "offset": "1.5"},
        {"limit": "1,2"},  # a repeated parameter arrives comma-joined
    ],
)
def test_bad_paging_is_invalid_request(query):
    status, body, _ = call(board(entry("a", 1)), query)
    assert (status, body["error"]["code"]) == (400, "INVALID_REQUEST")


def test_unknown_parameters_are_ignored():
    status, body, _ = call(board(entry("a", 1)), {"bbox": "1,2,3,4", "foo": "bar"})
    assert status == 200 and body["total"] == 1


# ---- privacy ----------------------------------------------------------------


def test_no_identifier_of_any_player_is_returned():
    """Option A (2026-12-09): rank, colour, public id, area, isMine. Nothing that
    identifies an account: not the Cognito sub, not the owner id, no name, no email."""
    records = [
        entry("cognito-sub-alice", 900, public="3f9c2a"),
        entry("cognito-sub-bob", 800, public="b81d07"),
        entry("cognito-sub-carol", 700, public="0e55aa"),
    ]
    _, body, response = call(board(*records), sub="cognito-sub-bob")
    text = response["body"]
    for secret in ("cognito-sub", "alice", "bob", "carol", "ownerId", "playerId"):
        assert secret not in text
    forbidden = {"sub", "email", "ownerId", "playerId", "displayName", "name"}
    for player in body["players"]:
        assert not forbidden & set(player)
    assert not forbidden & set(body) and not forbidden & set(body["me"])
    assert set(body["me"]) == {"rank", "areaM2"}


# ---- errors and routing -----------------------------------------------------


def test_missing_identity_is_401_before_anything_is_read():
    reader = FakeReader([entry("a", 1)])
    service = LeaderboardService(reader, clock=lambda: NOW)
    status, body, _ = call(service, sub=None)
    assert (status, body["error"]["code"]) == (401, "UNAUTHORIZED")
    assert reader.reads == 0


def test_a_bad_parameter_is_refused_before_anything_is_read():
    reader = FakeReader([entry("a", 1)])
    call(LeaderboardService(reader, clock=lambda: NOW), {"limit": "99"})
    assert reader.reads == 0


def test_storage_failure_is_503_without_details():
    reader = FakeReader([entry("a", 1)])
    reader.fail = True
    status, body, response = call(LeaderboardService(reader, clock=lambda: NOW))
    assert (status, body["error"]["code"]) == (503, "INTERNAL_ERROR")
    assert "fake" not in response["body"]


def test_without_a_leaderboard_service_the_path_is_not_found():
    status, body, _ = call(None)
    assert (status, body["error"]["code"]) == (404, "NOT_FOUND")


def test_only_get_is_served_on_the_leaderboard_path():
    capture = CaptureService(
        FakeCaptureRepository(), FakeRouteStore(), FakeCaptureQueue()
    )
    for method in ("POST", "PUT", "DELETE"):
        response = handle_request(
            event(method=method), capture, leaderboard=board(entry("a", 1))
        )
        assert response["statusCode"] == 404


def test_the_response_is_not_cached():
    _, _, response = call(board(entry("a", 1)))
    assert response["headers"]["Cache-Control"] == "no-store"
    assert response["headers"]["Content-Type"] == "application/json"


# ---- the DynamoDB reader ----------------------------------------------------


def item(owner="sub-a", **overrides):
    data = {
        "ownerId": {"S": owner},
        "publicId": {"S": "pub-" + owner},
        "colorIndex": {"N": "3"},
        "areaM2": {"N": "1234.5"},
        "updatedAt": {"S": "2026-12-02T05:00:00Z"},
    }
    data.update(overrides)
    return data


class FakeDynamo:
    def __init__(self, pages=()):
        self.pages, self.calls, self.error = list(pages), [], None

    def scan(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.pages.pop(0)


def test_reader_scans_territory_items_with_land_and_leaves_out_the_geometry():
    client = FakeDynamo(pages=[{"Items": [item()]}])
    found = DynamoDbLeaderboardReader(client, "T").list_ranked_territories()
    assert [(r.owner_id, r.public_id, r.area_m2) for r in found] == [
        ("sub-a", "pub-sub-a", 1234.5)
    ]
    assert found[0].updated_at == when("2026-12-02T05:00:00Z")
    (call_arguments,) = client.calls
    assert call_arguments["TableName"] == "T"
    assert call_arguments["ConsistentRead"] is True
    assert call_arguments["FilterExpression"] == (
        "begins_with(PK, :prefix) AND SK = :sk AND areaM2 > :zero"
    )
    values = call_arguments["ExpressionAttributeValues"]
    assert values == {
        ":prefix": {"S": "TERRITORY#"},
        ":sk": {"S": "STATE"},
        ":zero": {"N": "0"},
    }
    assert "geometry" not in call_arguments["ProjectionExpression"]
    assert call_arguments["ProjectionExpression"] == PROJECTION


def test_reader_follows_every_page():
    client = FakeDynamo(
        pages=[
            {"Items": [item("a")], "LastEvaluatedKey": {"PK": {"S": "x"}}},
            {"Items": [], "LastEvaluatedKey": {"PK": {"S": "y"}}},
            {"Items": [item("b")]},
        ]
    )
    found = DynamoDbLeaderboardReader(client, "T").list_ranked_territories()
    assert [r.owner_id for r in found] == ["a", "b"]
    assert "ExclusiveStartKey" not in client.calls[0]
    assert client.calls[1]["ExclusiveStartKey"] == {"PK": {"S": "x"}}
    assert client.calls[2]["ExclusiveStartKey"] == {"PK": {"S": "y"}}


def test_the_projection_uses_no_reserved_word():
    """A reserved word in an expression is an error on real DynamoDB (moto accepts
    it). These are the attribute names of the projection and the filter."""
    reserved = {"STATUS", "ERROR", "RESULT", "NAME", "DATA", "TIMESTAMP", "KEY", "SIZE"}
    names = {name.strip() for name in PROJECTION.split(",")}
    names |= {"PK", "SK", "areaM2"}
    assert not {name.upper() for name in names} & reserved


@pytest.mark.parametrize(
    "error",
    [
        ClientError({"Error": {"Code": "ThrottlingException"}}, "Scan"),
        EndpointConnectionError(endpoint_url="x"),
    ],
)
def test_database_errors_become_storage_unavailable(error):
    client = FakeDynamo()
    client.error = error
    with pytest.raises(StorageUnavailableError):
        DynamoDbLeaderboardReader(client, "T").list_ranked_territories()


@pytest.mark.parametrize(
    "bad",
    [
        item(colorIndex={"N": "12"}),
        item(colorIndex={"N": "-1"}),
        item(colorIndex={"S": "3"}),
        item(areaM2={"S": "1"}),
        item(publicId={"S": ""}),
        item(updatedAt={"S": "yesterday"}),
        item(updatedAt={"S": "2026-12-02T05:00:00"}),  # no time zone
        item(updatedAt={"N": "1"}),
        {k: v for k, v in item().items() if k != "ownerId"},
        {k: v for k, v in item().items() if k != "areaM2"},
    ],
)
def test_corrupt_items_are_refused(bad):
    with pytest.raises(StorageUnavailableError):
        ranked_from_item(bad)


# ---- Lambda wiring ----------------------------------------------------------


def test_lambda_builds_the_leaderboard_service_only_for_the_leaderboard_path(
    monkeypatch,
):
    capture_lambda.reset_service()
    monkeypatch.setenv("CAPTURE_QUEUE_URL", "https://example.invalid/q")
    monkeypatch.setenv("CAPTURES_TABLE_NAME", "tbl")
    scans = []

    class Client:
        def scan(self, **kwargs):
            scans.append(kwargs)
            return {"Items": [item("sub-a")]}

        def get_item(self, **kwargs):
            return {}

    monkeypatch.setattr(capture_lambda, "_client_factory", lambda name: Client())
    try:
        response = capture_lambda.lambda_handler(event(sub="sub-a"), None)
        assert response["statusCode"] == 200
        body = json.loads(response["body"])
        assert body["total"] == 1 and body["me"] == {"rank": 1, "areaM2": 1234.5}
        assert len(scans) == 1
        # another path does not build it and does not scan
        capture_lambda.lambda_handler(event(path="/api/v1/players/me"), None)
        assert len(scans) == 1
        assert "leaderboard" in capture_lambda._cache
    finally:
        capture_lambda.reset_service()


def test_lambda_missing_table_name_gives_generic_500(monkeypatch):
    capture_lambda.reset_service()
    monkeypatch.delenv("CAPTURES_TABLE_NAME", raising=False)
    monkeypatch.delenv("CAPTURE_QUEUE_URL", raising=False)
    response = capture_lambda.lambda_handler(event(), None)
    assert response["statusCode"] == 500
    assert "CAPTURES_TABLE_NAME" not in response["body"]
