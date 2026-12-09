"""GET /api/v1/captures (the caller's capture history). No AWS."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fakes import FakeCaptureQueue, FakeCaptureRepository, FakeRouteStore

from capture_service import CaptureService, capture_body
from dynamodb_repository import DynamoDbCaptureRepository
from http_api import CAPTURES_PATH, handle_request
from list_query import decode_cursor, encode_cursor
from ports import (
    FAILED,
    PENDING,
    PROCESSING,
    RECEIVED,
    REJECTED,
    SUCCEEDED,
    CaptureRecord,
    StorageUnavailableError,
)

BASE = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
RESULT = {
    "capturedAreaM2": 1200.5,
    "totalOwnedAreaM2": 3400.0,
    "distanceM": 812.4,
    "durationS": 640.0,
}
ERROR = {"code": "ROUTE_TOO_SHORT", "message": "The route is too short."}


def cid(number):
    return f"capture_{number:032x}"


def record(number, player="sub-a", status=SUCCEEDED, created=None, **fields):
    created = created or BASE + timedelta(minutes=number)
    values = {
        "capture_id": cid(number),
        "player_id": player,
        "request_hash": "hash",
        "status": status,
        "created_at": created,
        "updated_at": created + timedelta(seconds=7),
    }
    if status == SUCCEEDED:
        values["result"] = RESULT
    if status in (REJECTED, FAILED):
        values["error"] = ERROR
    values.update(fields)
    return CaptureRecord(**values)


def make_service(*records):
    repository = FakeCaptureRepository()
    for item in records:
        repository.set_record(item)
    return (
        CaptureService(repository, FakeRouteStore(), FakeCaptureQueue()),
        repository,
    )


def event(query=None, sub="sub-a", method="GET"):
    claims = {"sub": sub} if sub else {}
    return {
        "version": "2.0",
        "rawPath": CAPTURES_PATH,
        "queryStringParameters": query,
        "requestContext": {
            "requestId": "r1",
            "http": {"method": method},
            "authorizer": {"jwt": {"claims": claims}},
        },
    }


def call(service, query=None, sub="sub-a"):
    response = handle_request(event(query, sub), service)
    return response["statusCode"], json.loads(response["body"]), response


def ids(body):
    return [item["captureId"] for item in body["captures"]]


# ---- what is listed ---------------------------------------------------------


def test_history_is_newest_first_and_has_the_fields_of_the_status_endpoint():
    service, _ = make_service(record(1), record(3), record(2))
    status, body, _ = call(service)
    assert status == 200
    assert ids(body) == [cid(3), cid(2), cid(1)]
    assert body["nextCursor"] is None
    # the same fields as GET /captures/{captureId}, for every status
    for item in body["captures"]:
        assert item == service.get_status("sub-a", item["captureId"])


def test_a_successful_capture_lists_its_result_with_distance_and_duration():
    service, _ = make_service(record(1))
    _, body, _ = call(service)
    assert body["captures"] == [
        {
            "captureId": cid(1),
            "status": "SUCCEEDED",
            "createdAt": "2026-12-06T10:01:00Z",
            "updatedAt": "2026-12-06T10:01:07Z",
            "result": RESULT,
        }
    ]


def test_a_rejected_capture_may_have_no_distance_or_duration():
    service, _ = make_service(record(1, status=REJECTED))
    _, body, _ = call(service)
    (only,) = body["captures"]
    assert only["status"] == "REJECTED" and only["error"] == ERROR
    assert "result" not in only


def test_every_visible_status_is_listed_and_received_is_hidden():
    statuses = [SUCCEEDED, REJECTED, FAILED, PENDING, PROCESSING, RECEIVED]
    service, _ = make_service(
        *[record(number, status=status) for number, status in enumerate(statuses, 1)]
    )
    _, body, _ = call(service)
    assert {item["status"] for item in body["captures"]} == {
        "SUCCEEDED",
        "REJECTED",
        "FAILED",
        "PENDING",
        "PROCESSING",
    }
    assert cid(6) not in ids(body)  # the RECEIVED one


def test_the_service_hides_received_even_if_the_repository_returns_it():
    service, repository = make_service(record(1), record(2, status=RECEIVED))
    repository.list_for_player = lambda player_id: [
        record(1),
        record(2, status=RECEIVED),
    ]
    _, body, _ = call(service)
    assert ids(body) == [cid(1)]


def test_pending_and_processing_entries_have_neither_result_nor_error():
    service, _ = make_service(record(1, status=PENDING), record(2, status=PROCESSING))
    _, body, _ = call(service)
    for item in body["captures"]:
        assert set(item) == {"captureId", "status", "createdAt", "updatedAt"}


def test_only_the_callers_captures_are_listed():
    service, _ = make_service(
        record(1, player="sub-a"), record(2, player="sub-b"), record(3, player="sub-a")
    )
    _, body, _ = call(service, sub="sub-a")
    assert ids(body) == [cid(3), cid(1)]
    _, other, _ = call(service, sub="sub-b")
    assert ids(other) == [cid(2)]


def test_a_service_that_returns_foreign_records_still_shows_only_the_callers():
    """Defence in depth: the repository is asked for the caller's captures, and the
    service checks the owner again."""
    service, repository = make_service(record(1, player="sub-b"))
    repository.list_for_player = lambda player_id: [record(1, player="sub-b")]
    _, body, _ = call(service, sub="sub-a")
    assert body["captures"] == []


def test_a_player_without_captures_gets_an_empty_list():
    service, _ = make_service()
    status, body, _ = call(service)
    assert (status, body) == (200, {"captures": [], "nextCursor": None})


def test_no_player_identifier_or_request_hash_is_returned():
    service, _ = make_service(record(1, player="cognito-sub-secret"))
    _, _, response = call(service, sub="cognito-sub-secret")
    assert "cognito-sub-secret" not in response["body"]
    assert "playerId" not in response["body"] and "requestHash" not in response["body"]
    assert "hash" not in response["body"]


def test_capture_body_is_what_the_status_endpoint_returns():
    service, _ = make_service(record(1))
    assert capture_body(record(1)) == service.get_status("sub-a", cid(1))


# ---- paging with the opaque cursor ------------------------------------------


def pages(service, limit):
    """Follow nextCursor to the end. Returns the list of page bodies."""
    result, query = [], {"limit": str(limit)}
    while True:
        status, body, _ = call(service, dict(query))
        assert status == 200
        result.append(body)
        if body["nextCursor"] is None:
            return result
        query["cursor"] = body["nextCursor"]
        assert len(result) < 50


def test_pages_cover_every_capture_once_in_order():
    service, _ = make_service(*[record(number) for number in range(1, 8)])
    result = pages(service, 3)
    assert [len(page["captures"]) for page in result] == [3, 3, 1]
    flat = [capture for page in result for capture in ids(page)]
    assert flat == [cid(number) for number in range(7, 0, -1)]
    assert result[-1]["nextCursor"] is None


def test_a_page_that_ends_exactly_at_the_last_capture_has_no_next_cursor():
    service, _ = make_service(*[record(number) for number in range(1, 7)])
    result = pages(service, 3)
    assert [len(page["captures"]) for page in result] == [3, 3]
    assert result[0]["nextCursor"] is not None and result[1]["nextCursor"] is None


def test_captures_with_the_same_created_at_are_neither_skipped_nor_repeated():
    """The reason for the cursor: createdAt alone cannot tell these apart. The page
    boundary falls between two captures created at the same moment."""
    same = BASE
    service, _ = make_service(
        *[record(number, created=same) for number in range(1, 6)],
        record(6, created=BASE - timedelta(hours=1)),
    )
    result = pages(service, 2)
    flat = [capture for page in result for capture in ids(page)]
    assert flat == [cid(5), cid(4), cid(3), cid(2), cid(1), cid(6)]  # id descending
    assert len(flat) == len(set(flat)) == 6


def test_the_cursor_holds_created_at_and_capture_id_of_the_last_entry():
    service, _ = make_service(*[record(number) for number in range(1, 5)])
    _, body, _ = call(service, {"limit": "2"})
    cursor = decode_cursor(body["nextCursor"])
    assert cursor.capture_id == cid(3)
    assert cursor.created_at == BASE + timedelta(minutes=3)


def test_the_order_compares_times_not_text():
    """'…:00Z' has no fraction, '…:00.5Z' has one. As text 'Z' sorts after '.', so the
    order of the two would flip. As times, :00.5 is the later one."""
    whole = record(1, created=BASE)
    fraction = record(2, created=BASE + timedelta(milliseconds=500))
    service, _ = make_service(whole, fraction)
    _, body, _ = call(service)
    assert ids(body) == [cid(2), cid(1)]  # newest first: the one with .5
    # and a cursor taken after the newer one still returns the older one
    _, first, _ = call(service, {"limit": "1"})
    _, second, _ = call(service, {"limit": "1", "cursor": first["nextCursor"]})
    assert ids(second) == [cid(1)]
    assert first["captures"][0]["createdAt"] == "2026-12-06T10:00:00.500000Z"


def test_a_cursor_for_a_capture_that_no_longer_exists_still_works():
    service, repository = make_service(*[record(number) for number in range(1, 6)])
    _, first, _ = call(service, {"limit": "2"})  # 5, 4
    del repository.records[("sub-a", cid(4))]
    _, second, _ = call(service, {"limit": "5", "cursor": first["nextCursor"]})
    assert ids(second) == [cid(3), cid(2), cid(1)]


def test_a_capture_created_after_the_first_page_does_not_disturb_the_next_page():
    service, repository = make_service(*[record(number) for number in range(1, 6)])
    _, first, _ = call(service, {"limit": "2"})  # 5, 4
    repository.set_record(record(9))  # newer than everything: before page 1
    _, second, _ = call(service, {"limit": "2", "cursor": first["nextCursor"]})
    assert ids(second) == [cid(3), cid(2)]


def test_limit_defaults_to_20_and_the_maximum_is_50():
    service, _ = make_service(*[record(number) for number in range(1, 61)])
    _, body, _ = call(service)
    assert len(body["captures"]) == 20 and body["nextCursor"] is not None
    _, body, _ = call(service, {"limit": "50"})
    assert len(body["captures"]) == 50 and body["nextCursor"] is not None


# ---- bad requests, errors ---------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        {"limit": "0"},
        {"limit": "51"},
        {"limit": "abc"},
        {"limit": ""},
        {"cursor": ""},
        {"cursor": "garbage"},
        {"cursor": "2026-12-06T10:00:00Z"},  # the old 'before' style is not a cursor
        {"cursor": "A" * 500},
    ],
)
def test_bad_parameters_are_invalid_request(query):
    service, repository = make_service(record(1))
    repository.fail_list = True  # must be refused before the storage is read
    status, body, _ = call(service, query)
    assert (status, body["error"]["code"]) == (400, "INVALID_REQUEST")


def test_a_cursor_from_one_player_cannot_show_another_players_captures():
    """Cursors only say where to continue; the player always comes from the token."""
    service, _ = make_service(
        record(1, player="sub-a"), record(2, player="sub-b"), record(3, player="sub-b")
    )
    _, first, _ = call(service, {"limit": "1"}, sub="sub-b")
    _, body, _ = call(service, {"cursor": first["nextCursor"]}, sub="sub-a")
    assert ids(body) == [cid(1)]  # only sub-a's own capture older than the cursor


def test_missing_identity_is_401():
    service, repository = make_service(record(1))
    repository.fail_list = True
    status, body, _ = call(service, sub=None)
    assert (status, body["error"]["code"]) == (401, "UNAUTHORIZED")


def test_storage_failure_is_503_without_details():
    service, repository = make_service(record(1))
    repository.fail_list = True
    status, body, response = call(service)
    assert (status, body["error"]["code"]) == (503, "INTERNAL_ERROR")
    assert "fake" not in response["body"]


def test_the_history_is_not_cached():
    service, _ = make_service(record(1))
    _, _, response = call(service)
    assert response["headers"]["Cache-Control"] == "no-store"


def test_posting_and_reading_one_capture_still_work_next_to_the_list():
    service, _ = make_service(record(1))
    one = handle_request({**event(), "rawPath": f"{CAPTURES_PATH}/{cid(1)}"}, service)
    assert one["statusCode"] == 200
    assert json.loads(one["body"])["captureId"] == cid(1)


# ---- the DynamoDB repository ------------------------------------------------


def stored(number, player="sub-a", status="SUCCEEDED", **extra):
    created = (BASE + timedelta(minutes=number)).isoformat().replace("+00:00", "Z")
    item = {
        "PK": {"S": f"CAPTURE#{cid(number)}"},
        "SK": {"S": "META"},
        "captureId": {"S": cid(number)},
        "playerId": {"S": player},
        "requestHash": {"S": "hash"},
        "status": {"S": status},
        "createdAt": {"S": created},
        "updatedAt": {"S": created},
    }
    item.update(extra)
    return item


class FakeDynamo:
    def __init__(self, pages=()):
        self.pages, self.calls, self.error = list(pages), [], None

    def scan(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.pages.pop(0)


def test_repository_scans_the_players_captures_without_received_ones():
    client = FakeDynamo(pages=[{"Items": [stored(1)]}])
    found = DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")
    assert [record_.capture_id for record_ in found] == [cid(1)]
    (arguments,) = client.calls
    assert arguments["TableName"] == "T" and arguments["ConsistentRead"] is True
    assert arguments["FilterExpression"] == (
        "begins_with(PK, :prefix) AND SK = :meta"
        " AND playerId = :player AND #status <> :received"
    )
    assert arguments["ExpressionAttributeValues"] == {
        ":prefix": {"S": "CAPTURE#"},
        ":meta": {"S": "META"},
        ":player": {"S": "sub-a"},
        ":received": {"S": RECEIVED},
    }


def test_repository_uses_aliases_for_every_reserved_word():
    """status, result and error are DynamoDB reserved words. moto accepts them bare,
    real DynamoDB does not."""
    client = FakeDynamo(pages=[{"Items": []}])
    DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")
    (arguments,) = client.calls
    assert arguments["ExpressionAttributeNames"] == {
        "#status": "status",
        "#result": "result",
        "#error": "error",
    }
    projection = arguments["ProjectionExpression"]
    for word in ("status", "result", "error"):
        names = [part.strip() for part in projection.split(",")]
        assert word not in names and f"#{word}" in names
    assert "attemptToken" not in projection and "leaseExpiresAt" not in projection


def test_repository_reads_the_result_with_distance_and_duration():
    item = stored(
        1,
        result={
            "M": {
                "capturedAreaM2": {"N": "1200.5"},
                "totalOwnedAreaM2": {"N": "3400"},
                "distanceM": {"N": "812.4"},
                "durationS": {"N": "640"},
            }
        },
    )
    client = FakeDynamo(pages=[{"Items": [item]}])
    (found,) = DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")
    assert found.result == RESULT


def test_repository_follows_every_page():
    client = FakeDynamo(
        pages=[
            {"Items": [stored(1)], "LastEvaluatedKey": {"PK": {"S": "x"}}},
            {"Items": [], "LastEvaluatedKey": {"PK": {"S": "y"}}},
            {"Items": [stored(2)]},
        ]
    )
    found = DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")
    assert [record_.capture_id for record_ in found] == [cid(1), cid(2)]
    assert "ExclusiveStartKey" not in client.calls[0]
    assert client.calls[2]["ExclusiveStartKey"] == {"PK": {"S": "y"}}


@pytest.mark.parametrize(
    "error",
    [
        ClientError({"Error": {"Code": "ThrottlingException"}}, "Scan"),
        EndpointConnectionError(endpoint_url="x"),
    ],
)
def test_repository_database_errors_become_storage_unavailable(error):
    client = FakeDynamo()
    client.error = error
    with pytest.raises(StorageUnavailableError):
        DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")


def test_repository_refuses_a_corrupt_item():
    bad = stored(1, createdAt={"S": "yesterday"})
    client = FakeDynamo(pages=[{"Items": [bad]}])
    with pytest.raises(StorageUnavailableError):
        DynamoDbCaptureRepository(client, "T").list_for_player("sub-a")


def test_cursor_helpers_agree_with_the_service():
    last = replace(record(1), created_at=BASE)
    assert decode_cursor(
        encode_cursor(last.created_at, last.capture_id)
    ).capture_id == cid(1)
