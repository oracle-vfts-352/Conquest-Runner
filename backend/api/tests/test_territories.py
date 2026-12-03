"""Tests for GET /api/v1/territories and GET /api/v1/players/me. No AWS."""

import gzip
import json
from datetime import UTC, datetime

import pytest
from fakes import FakeCaptureQueue, FakeCaptureRepository, FakeRouteStore

import capture_lambda
from capture_service import CaptureService
from config import MAX_TERRITORY_RESPONSE_BYTES
from errors import ApiError
from http_api import PLAYER_ME_PATH, TERRITORIES_PATH, handle_request
from ports import StorageUnavailableError
from territory_api import TerritoryRecord, TerritoryService, parse_bbox
from territory_repository import DynamoDbTerritoryReader, record_from_item

NOW = datetime(2026, 12, 3, 1, 0, 0, tzinfo=UTC)
SQUARE = {
    "type": "Polygon",
    "coordinates": [
        [[135.0, 34.6], [135.1, 34.6], [135.1, 34.7], [135.0, 34.7], [135.0, 34.6]]
    ],
}


def record(
    owner="sub-a",
    public="pub-a",
    color=3,
    area=1234.567,
    geometry=SQUARE,
    bbox=(135.0, 34.6, 135.1, 34.7),
):
    return TerritoryRecord(
        owner, public, color, area, "2026-12-02T05:00:00Z", geometry, bbox
    )


class FakeReader:
    def __init__(self, records=()):
        self.records = {item.owner_id: item for item in records}
        self.fail = False

    def get_territory(self, owner_id):
        if self.fail:
            raise StorageUnavailableError("fake")
        return self.records.get(owner_id)

    def list_territories(self, bbox):
        if self.fail:
            raise StorageUnavailableError("fake")
        return list(self.records.values())


def service(*records, **kwargs):
    return TerritoryService(FakeReader(records), clock=lambda: NOW, **kwargs)


def event(path, sub="sub-a", query=None):
    claims = {"sub": sub} if sub else {}
    return {
        "version": "2.0",
        "rawPath": path,
        "queryStringParameters": query,
        "requestContext": {
            "requestId": "r1",
            "http": {"method": "GET"},
            "authorizer": {"jwt": {"claims": claims}},
        },
    }


def call(path, territories, sub="sub-a", query=None):
    capture = CaptureService(
        FakeCaptureRepository(), FakeRouteStore(), FakeCaptureQueue()
    )
    response = handle_request(event(path, sub, query), capture, territories=territories)
    return response["statusCode"], json.loads(response["body"]), response


# ---- bbox -------------------------------------------------------------------


def test_bbox_absent_or_valid():
    assert parse_bbox(None) is None
    assert parse_bbox("135,34.5, 135.5 ,35") == (135.0, 34.5, 135.5, 35.0)
    assert parse_bbox("1,2,1,2") == (1.0, 2.0, 1.0, 2.0)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "1,2,3",
        "1,2,3,4,5",
        "a,b,c,d",
        "nan,1,2,3",
        "inf,1,2,3",
        "200,0,201,1",
        "0,-91,1,0",
        "5,0,1,1",
        "0,5,1,1",
        "0,0,181,1",
        "1,2,3,",
        ["1,2,3,4"],
    ],
)
def test_bad_bbox_is_invalid_request(value):
    with pytest.raises(ApiError) as caught:
        parse_bbox(value)
    assert (caught.value.status_code, caught.value.code) == (400, "INVALID_REQUEST")


# ---- players/me -------------------------------------------------------------


def test_player_with_land():
    status, body, _ = call(PLAYER_ME_PATH, service(record()))
    assert status == 200
    assert body == {
        "currentAreaM2": 1234.57,
        "territoryUpdatedAt": "2026-12-02T05:00:00Z",
    }


def test_player_without_land():
    status, body, _ = call(PLAYER_ME_PATH, service(record(owner="other")))
    assert (status, body) == (200, {"currentAreaM2": 0, "territoryUpdatedAt": None})


def test_player_whose_land_is_gone():
    _, body, _ = call(PLAYER_ME_PATH, service(record(geometry=None, area=0, bbox=None)))
    assert body == {"currentAreaM2": 0, "territoryUpdatedAt": None}


def test_me_never_returns_identifiers():
    _, body, response = call(PLAYER_ME_PATH, service(record()))
    assert "sub-a" not in response["body"] and "pub-a" not in response["body"]
    assert "playerId" not in body


# ---- territories ------------------------------------------------------------


def test_feature_collection_shape_and_privacy():
    mine = record()
    other = record(owner="sub-b", public="pub-b", color=7, area=50.0)
    status, body, response = call(TERRITORIES_PATH, service(other, mine))
    assert status == 200
    assert body["type"] == "FeatureCollection"
    assert body["generatedAt"] == "2026-12-03T01:00:00Z"
    first, second = body["features"]
    assert (first["id"], second["id"]) == ("pub-a", "pub-b")
    assert first["properties"] == {
        "id": "pub-a",
        "isMine": True,
        "colorIndex": 3,
        "areaM2": 1234.57,
        "updatedAt": "2026-12-02T05:00:00Z",
    }
    assert second["properties"]["isMine"] is False
    assert first["geometry"] == SQUARE
    assert "sub-a" not in response["body"] and "sub-b" not in response["body"]
    assert response["headers"]["Cache-Control"] == "no-store"


def test_property_id_equals_the_feature_id():
    _, body, _ = call(TERRITORIES_PATH, service(record(), record("sub-b", "pub-b")))
    assert [f["id"] for f in body["features"]] == ["pub-a", "pub-b"]
    assert all(f["properties"]["id"] == f["id"] for f in body["features"])


def test_no_territories_is_an_empty_collection():
    status, body, _ = call(TERRITORIES_PATH, service())
    assert (status, body["features"]) == (200, [])


def test_empty_geometry_is_skipped():
    _, body, _ = call(TERRITORIES_PATH, service(record(geometry=None, bbox=None)))
    assert body["features"] == []


def test_bbox_filters_without_clipping():
    near = record()
    far = record(owner="sub-b", public="pub-b", bbox=(140.0, 40.0, 140.1, 40.1))
    _, body, _ = call(
        TERRITORIES_PATH, service(near, far), query={"bbox": "135.05,34.65,135.5,35"}
    )
    assert [feature["id"] for feature in body["features"]] == ["pub-a"]
    assert body["features"][0]["geometry"] == SQUARE  # not clipped


def test_bad_bbox_returns_400():
    status, body, _ = call(TERRITORIES_PATH, service(record()), query={"bbox": "1,2,3"})
    assert (status, body["error"]["code"]) == (400, "INVALID_REQUEST")


def test_too_large_result_is_refused_not_cut():
    status, body, _ = call(TERRITORIES_PATH, service(record(), max_response_bytes=100))
    assert (status, body["error"]["code"]) == (400, "TERRITORY_LIMIT_EXCEEDED")
    assert "features" not in body
    assert MAX_TERRITORY_RESPONSE_BYTES < 6_000_000


@pytest.mark.parametrize("path", [TERRITORIES_PATH, PLAYER_ME_PATH])
def test_missing_identity_is_401(path):
    status, body, _ = call(path, service(record()), sub=None)
    assert (status, body["error"]["code"]) == (401, "UNAUTHORIZED")


@pytest.mark.parametrize("path", [TERRITORIES_PATH, PLAYER_ME_PATH])
def test_storage_failure_is_503_without_details(path):
    reader = FakeReader([record()])
    reader.fail = True
    status, body, response = call(path, TerritoryService(reader, clock=lambda: NOW))
    assert (status, body["error"]["code"]) == (503, "INTERNAL_ERROR")
    assert "fake" not in response["body"]


def test_without_a_territory_service_the_path_is_not_found():
    status, body, _ = call(TERRITORIES_PATH, None)
    assert (status, body["error"]["code"]) == (404, "NOT_FOUND")


# ---- repository -------------------------------------------------------------


def item(owner="sub-a", geometry=SQUARE, **overrides):
    data = {
        "PK": {"S": f"TERRITORY#{owner}"},
        "SK": {"S": "STATE"},
        "ownerId": {"S": owner},
        "publicId": {"S": "pub-" + owner},
        "colorIndex": {"N": "3"},
        "areaM2": {"N": "1234.5"},
        "version": {"N": "2"},
        "updatedAt": {"S": "2026-12-02T05:00:00Z"},
        "minLon": {"N": "135.0"},
        "minLat": {"N": "34.6"},
        "maxLon": {"N": "135.1"},
        "maxLat": {"N": "34.7"},
    }
    if geometry is not None:
        data["geometry"] = {"B": gzip.compress(json.dumps(geometry).encode())}
    data.update(overrides)
    return data


class FakeDynamo:
    def __init__(self, pages=(), single=None):
        self.pages, self.single, self.calls, self.error = list(pages), single, [], None

    def get_item(self, **kwargs):
        self.calls.append(("get_item", kwargs))
        if self.error:
            raise self.error
        return {"Item": self.single} if self.single else {}

    def scan(self, **kwargs):
        self.calls.append(("scan", kwargs))
        if self.error:
            raise self.error
        return self.pages.pop(0)


def test_reader_reads_one_item_with_a_consistent_read():
    client = FakeDynamo(single=item())
    found = DynamoDbTerritoryReader(client, "T").get_territory("sub-a")
    assert found.public_id == "pub-sub-a" and found.geometry == SQUARE
    assert found.bbox == (135.0, 34.6, 135.1, 34.7) and found.area_m2 == 1234.5
    _, kwargs = client.calls[0]
    assert kwargs["Key"] == {"PK": {"S": "TERRITORY#sub-a"}, "SK": {"S": "STATE"}}
    assert kwargs["ConsistentRead"] is True and kwargs["TableName"] == "T"


def test_reader_missing_item_is_none():
    assert DynamoDbTerritoryReader(FakeDynamo(), "T").get_territory("x") is None


def test_reader_scan_follows_pages_and_filters():
    far = item("sub-b", minLon={"N": "140"}, maxLon={"N": "140.1"})
    gone = item("sub-c", geometry=None)
    client = FakeDynamo(
        pages=[
            {"Items": [item()], "LastEvaluatedKey": {"PK": {"S": "x"}}},
            {"Items": [far, gone]},
        ]
    )
    reader = DynamoDbTerritoryReader(client, "T")
    found = reader.list_territories((135.0, 34.0, 135.5, 35.0))
    assert [r.owner_id for r in found] == ["sub-a"]
    assert client.calls[1][1]["ExclusiveStartKey"] == {"PK": {"S": "x"}}
    assert "TERRITORY#" in json.dumps(client.calls[0][1]["ExpressionAttributeValues"])


def test_reader_without_bbox_returns_all_with_land():
    client = FakeDynamo(
        pages=[{"Items": [item(), item("sub-b"), item("sub-c", geometry=None)]}]
    )
    assert len(DynamoDbTerritoryReader(client, "T").list_territories(None)) == 2


def test_database_errors_become_storage_unavailable():
    from botocore.exceptions import ClientError

    client = FakeDynamo()
    client.error = ClientError({"Error": {"Code": "ThrottlingException"}}, "Scan")
    reader = DynamoDbTerritoryReader(client, "T")
    with pytest.raises(StorageUnavailableError):
        reader.list_territories(None)
    with pytest.raises(StorageUnavailableError):
        reader.get_territory("a")


@pytest.mark.parametrize(
    "bad",
    [
        item(colorIndex={"N": "12"}),
        item(colorIndex={"S": "3"}),
        item(areaM2={"S": "1"}),
        item(publicId={"S": ""}),
        item(minLon={"S": "x"}),
        item(geometry={"type": "Point", "coordinates": []}),
        item(geometry=None, publicId={"N": "1"}),
        item(geometry={"type": "Polygon", "coordinates": "x"}),
        {**item(), "geometry": {"B": b"not gzip"}},
        {**item(), "geometry": {"B": gzip.compress(b"not json")}},
        {k: v for k, v in item().items() if k != "ownerId"},
        {k: v for k, v in item().items() if k != "minLat"},
    ],
)
def test_corrupt_items_are_refused(bad):
    with pytest.raises(StorageUnavailableError):
        record_from_item(bad)


def test_oversized_geometry_is_refused(monkeypatch):
    import territory_repository

    monkeypatch.setattr(territory_repository, "MAX_GEOMETRY_JSON_BYTES", 20)
    with pytest.raises(StorageUnavailableError):
        record_from_item(item())


# ---- Lambda wiring ----------------------------------------------------------


def test_lambda_builds_the_territory_service_only_for_territory_paths(monkeypatch):
    capture_lambda.reset_service()
    monkeypatch.setenv("CAPTURE_QUEUE_URL", "https://example.invalid/q")
    monkeypatch.setenv("CAPTURES_TABLE_NAME", "tbl")
    clients = []

    class Client:
        def __init__(self, name):
            self.name = name

        def get_item(self, **kwargs):
            return {"Item": item()}

    def factory(name):
        clients.append(name)
        return Client(name)

    monkeypatch.setattr(capture_lambda, "_client_factory", factory)
    try:
        response = capture_lambda.lambda_handler(event(PLAYER_ME_PATH), None)
        assert response["statusCode"] == 200
        assert json.loads(response["body"])["currentAreaM2"] == 1234.5
        assert clients.count("dynamodb") == 2 and clients.count("sqs") == 1
    finally:
        capture_lambda.reset_service()


def test_lambda_missing_table_name_gives_generic_500(monkeypatch):
    capture_lambda.reset_service()
    monkeypatch.delenv("CAPTURES_TABLE_NAME", raising=False)
    monkeypatch.delenv("CAPTURE_QUEUE_URL", raising=False)
    response = capture_lambda.lambda_handler(event(TERRITORIES_PATH), None)
    assert response["statusCode"] == 500
    assert "CAPTURES_TABLE_NAME" not in response["body"]
