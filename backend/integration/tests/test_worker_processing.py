"""Scenarios 2 and 3: the worker processes the message, and a successful capture
changes who owns the land."""

import json

import numpy as np
import pytest
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from support import routes
from support.players import PLAYER_A, PLAYER_B
from support.schema import (
    CAPTURE_AFTER_SUCCESS,
    FEATURE_PROPERTIES,
    FORBIDDEN_KEYS,
    TERRITORY,
    TERRITORY_WITHOUT_LAND,
)

SQUARE_M2 = 90_000.0  # a 300 m square


def capture(api, poller, route, *, sub=True):
    """Submit a route, let the worker handle the queue, return the final status."""
    status, body = api.submit(route, sub=sub)
    assert status == 202, body
    deliveries = poller.drain()
    assert deliveries and all(d.error is None for d in deliveries), deliveries
    status, shown = api.status(body["captureId"], sub=sub)
    assert status == 200
    return body["captureId"], shown


_TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:6673", always_xy=True)


def feature_area(feature):
    """Area in m2 of a GeoJSON feature, in the Kobe metre CRS (like the worker)."""

    def project(coordinates):
        x, y = _TO_METRES.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack([x, y])

    return shapely.transform(shape(feature["geometry"]), project).area


# -- scenario 2: the worker receives and processes the message -------------------


def test_the_worker_processes_the_message(api, aws, poller, now):
    _, body = api.submit(routes.square(now))

    (delivery,) = poller.drain()

    assert delivery.error is None and delivery.deleted
    assert delivery.receive_count == 1
    assert aws.counts(aws.queue_url) == (0, 0)
    assert aws.counts(aws.dlq_url) == (0, 0)

    status, shown = api.status(body["captureId"])
    assert status == 200
    assert shown["status"] == "SUCCEEDED"
    assert shown["result"]["capturedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert shown["result"]["totalOwnedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert shown["result"]["distanceM"] > 0 and shown["result"]["durationS"] > 0
    assert "error" not in shown


def test_the_capture_record_after_processing(api, aws, poller, now):
    _, body = api.submit(routes.square(now))
    poller.drain()

    record = aws.capture(body["captureId"])
    assert set(record) == CAPTURE_AFTER_SUCCESS
    assert record["status"] == "SUCCEEDED"
    assert record["attemptCount"] == 1
    assert record["playerId"] == PLAYER_A
    assert set(record["result"]) == {
        "capturedAreaM2",
        "totalOwnedAreaM2",
        "distanceM",
        "durationS",
    }


def test_the_worker_builds_itself_from_the_environment(
    api, aws, worker_side, monkeypatch, now
):
    """No test clock and no fault wrapper: handler.get_service() as Lambda runs it."""
    monkeypatch.setenv("CAPTURES_TABLE_NAME", aws.table_name)
    worker_side.handler.reset_service()
    try:
        _, body = api.submit(routes.square(now))
        (message,) = aws.peek(aws.queue_url)
        worker_side.handler.lambda_handler(
            {"Records": [{"body": message["Body"]}]}, None
        )
    finally:
        worker_side.handler.reset_service()

    assert aws.capture(body["captureId"])["status"] == "SUCCEEDED"


def test_a_missing_table_name_stops_the_worker(worker_side, monkeypatch):
    monkeypatch.delenv("CAPTURES_TABLE_NAME", raising=False)
    worker_side.handler.reset_service()
    try:
        with pytest.raises(worker_side.handler.ConfigurationError) as error:
            worker_side.handler.lambda_handler({"Records": []}, None)
    finally:
        worker_side.handler.reset_service()
    assert "CAPTURES_TABLE_NAME" in str(error.value)


# -- scenario 3: a successful capture updates territory ownership ----------------


def test_a_capture_creates_the_players_territory(api, aws, poller, now):
    capture(api, poller, routes.square(now))

    item = aws.territory(PLAYER_A)
    assert set(item) == TERRITORY
    assert item["PK"] == f"TERRITORY#{PLAYER_A}"
    assert item["SK"] == "STATE"
    assert item["ownerId"] == PLAYER_A
    assert item["version"] == 1
    assert 0 <= item["colorIndex"] <= 11
    assert item["areaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    # The public id is random. It must not reveal the player id.
    assert PLAYER_A not in item["publicId"]
    assert item["minLon"] < item["maxLon"] and item["minLat"] < item["maxLat"]

    status, me = api.me()
    assert status == 200
    assert me["currentAreaM2"] == pytest.approx(item["areaM2"], abs=0.01)
    assert not FORBIDDEN_KEYS & set(me)


def test_the_api_shows_the_territory_the_worker_stored(api, aws, poller, now):
    capture(api, poller, routes.square(now))
    item = aws.territory(PLAYER_A)

    status, collection = api.territories()
    assert status == 200
    assert collection["type"] == "FeatureCollection"
    (feature,) = collection["features"]
    assert feature["id"] == feature["properties"]["id"] == item["publicId"]
    assert set(feature["properties"]) == FEATURE_PROPERTIES
    assert feature["properties"]["isMine"] is True
    assert feature["properties"]["colorIndex"] == item["colorIndex"]
    assert feature["properties"]["areaM2"] == pytest.approx(item["areaM2"], abs=0.01)
    assert feature["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert feature_area(feature) == pytest.approx(SQUARE_M2, rel=0.01)
    assert PLAYER_A not in json.dumps(collection)

    # Another player sees the same land, but it is not theirs.
    _, others = api.territories(sub=PLAYER_B)
    assert [f["properties"]["isMine"] for f in others["features"]] == [False]
    assert PLAYER_A not in json.dumps(others)


def test_the_bbox_filter_uses_the_stored_bounds(api, aws, poller, now):
    capture(api, poller, routes.square(now))
    around = "135.17,34.68,135.22,34.72"
    far_away = "135.30,34.80,135.35,34.85"

    assert len(api.territories(bbox=around)[1]["features"]) == 1
    assert api.territories(bbox=far_away)[1]["features"] == []


def test_a_capture_over_another_players_land_takes_it(api, aws, poller, now):
    capture(api, poller, routes.square(now), sub=PLAYER_A)
    a_before = aws.territory(PLAYER_A)

    # B's square covers the east half of A's square (150 m of 300 m).
    _, shown = capture(api, poller, routes.square(now, east_m=150.0), sub=PLAYER_B)

    assert shown["status"] == "SUCCEEDED"
    assert shown["result"]["capturedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert shown["result"]["totalOwnedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)

    a_after, b_after = aws.territory(PLAYER_A), aws.territory(PLAYER_B)
    assert a_after["areaM2"] == pytest.approx(SQUARE_M2 / 2, rel=0.02)
    assert a_after["version"] == a_before["version"] + 1
    assert a_after["publicId"] == a_before["publicId"]  # the public id never changes
    assert a_after["colorIndex"] == a_before["colorIndex"]
    assert b_after["areaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    assert b_after["version"] == 1

    # Together they own the union of both squares (135,000 m2), with no overlap.
    _, collection = api.territories(sub=PLAYER_B)
    by_owner = {f["properties"]["isMine"]: f for f in collection["features"]}
    assert set(by_owner) == {True, False}
    mine, theirs = shape(by_owner[True]["geometry"]), shape(by_owner[False]["geometry"])
    assert mine.intersection(theirs).area < 1e-9  # in degrees squared: nothing shared
    assert api.me(sub=PLAYER_A)[1]["currentAreaM2"] == pytest.approx(
        a_after["areaM2"], abs=0.01
    )


def test_a_capture_inside_the_players_own_land_gains_nothing(api, aws, poller, now):
    capture(api, poller, routes.square(now))
    before = aws.territory(PLAYER_A)

    _, shown = capture(api, poller, routes.square(now))  # same square, new key

    assert shown["status"] == "SUCCEEDED"  # decision 2026-12-03: not a rejection
    assert shown["result"]["capturedAreaM2"] == 0
    assert shown["result"]["totalOwnedAreaM2"] == pytest.approx(SQUARE_M2, rel=0.01)
    # a run that gains no land still has its distance and duration (a 300 m square)
    assert shown["result"]["distanceM"] == pytest.approx(1200, rel=0.02)
    assert shown["result"]["durationS"] > 0
    assert aws.territory(PLAYER_A) == before  # nothing was written


def test_a_player_who_loses_all_land_keeps_an_empty_item(api, aws, poller, now):
    capture(api, poller, routes.square(now), sub=PLAYER_A)

    # B's 500 m square covers A's 300 m square completely.
    capture(
        api,
        poller,
        routes.square(now, east_m=-100.0, north_m=-100.0, side_m=500.0),
        sub=PLAYER_B,
    )

    a_after = aws.territory(PLAYER_A)
    assert set(a_after) == TERRITORY_WITHOUT_LAND
    assert a_after["areaM2"] == 0
    assert a_after["version"] == 2

    assert api.me(sub=PLAYER_A)[1]["currentAreaM2"] == 0
    _, collection = api.territories(sub=PLAYER_A)
    assert [f["properties"]["isMine"] for f in collection["features"]] == [False]
