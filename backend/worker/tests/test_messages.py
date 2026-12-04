"""Tests for reading SQS messages. No AWS, no network."""

import base64
import gzip
import json

import pytest

import messages
from messages import UnreadableMessage, parse_message
from tests.helpers import capture_id, make_samples, message_body, rectangle

CID = capture_id(1)
PLAYER = "alice-sub"


def pack(document) -> str:
    raw = json.dumps(document).encode("utf-8")
    return base64.b64encode(gzip.compress(raw)).decode("ascii")


def body(**overrides):
    sample = {
        "latitude": 34.7,
        "longitude": 135.2,
        "timestamp": "2026-12-02T09:00:00.123Z",
        "accuracyMeters": 10,
    }
    document = {
        "schemaVersion": 1,
        "captureId": CID,
        "playerId": PLAYER,
        "route": {"encoding": "gzip+base64", "data": pack({"route": [sample]})},
    }
    document.update(overrides)
    return json.dumps(document)


def reason_of(value) -> UnreadableMessage:
    with pytest.raises(UnreadableMessage) as caught:
        parse_message(value)
    return caught.value


def test_a_valid_message_is_parsed():
    job = parse_message(
        message_body(CID, PLAYER, make_samples(rectangle(0, 0, 100, 100)))
    )
    assert (job.capture_id, job.player_id) == (CID, PLAYER)
    assert len(job.samples) == 21 and job.samples[0].timestamp.tzinfo is not None


def test_timestamps_with_any_number_of_fraction_digits_are_accepted():
    for text in (
        "2026-12-02T09:00:00Z",
        "2026-12-02T09:00:00.1Z",
        "2026-12-02T09:00:00.123456Z",
    ):
        sample = {"latitude": 1, "longitude": 2, "timestamp": text, "accuracyMeters": 3}
        route = {"encoding": "gzip+base64", "data": pack({"route": [sample]})}
        assert parse_message(body(route=route)).samples[0].timestamp.tzinfo is not None


@pytest.mark.parametrize("value", [None, "", "not json", "[]", "5", b"\xff"])
def test_body_that_is_not_a_json_object(value):
    problem = reason_of(value)
    assert problem.capture_id is None and problem.player_id is None


@pytest.mark.parametrize("bad_id", [None, 5, "capture_xyz", "capture_" + "A" * 32, ""])
def test_invalid_capture_id(bad_id):
    assert reason_of(body(captureId=bad_id)).capture_id is None


@pytest.mark.parametrize("bad_player", [None, 5, "", "   "])
def test_invalid_player_keeps_the_capture_id(bad_player):
    problem = reason_of(body(playerId=bad_player))
    assert problem.capture_id == CID and problem.player_id is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"schemaVersion": 2},
        {"schemaVersion": None},
        {"route": None},
        {"route": {"encoding": "zip", "data": "x"}},
        {"route": {"encoding": "gzip+base64"}},
        {"route": {"encoding": "gzip+base64", "data": 5}},
    ],
)
def test_structure_problems_keep_both_ids(overrides):
    problem = reason_of(body(**overrides))
    assert (problem.capture_id, problem.player_id) == (CID, PLAYER)


def with_data(data) -> str:
    return body(route={"encoding": "gzip+base64", "data": data})


@pytest.mark.parametrize(
    "data",
    [
        "!!!!",
        "café",
        base64.b64encode(b"not gzip").decode(),
        base64.b64encode(gzip.compress(b"{}")[:-6]).decode(),  # cut off
        base64.b64encode(gzip.compress(b"\xff\xfe")).decode(),  # not UTF-8
        base64.b64encode(gzip.compress(b"not json")).decode(),
        pack([]),
        pack({}),
        pack({"route": [], "extra": 1}),
        pack({"route": "x"}),
        pack({"route": [5]}),
        pack({"route": [{"latitude": 1}]}),
        pack(
            {
                "route": [
                    {
                        "latitude": 1,
                        "longitude": 2,
                        "timestamp": "2026-12-02T09:00:00Z",
                        "accuracyMeters": 3,
                        "x": 1,
                    }
                ]
            }
        ),
        pack(
            {
                "route": [
                    {"latitude": 1, "longitude": 2, "timestamp": 5, "accuracyMeters": 3}
                ]
            }
        ),
        pack(
            {
                "route": [
                    {
                        "latitude": 1,
                        "longitude": 2,
                        "timestamp": "2026-12-02T09:00:00",
                        "accuracyMeters": 3,
                    }
                ]
            }
        ),
        pack(
            {
                "route": [
                    {
                        "latitude": 1,
                        "longitude": 2,
                        "timestamp": "yesterday",
                        "accuracyMeters": 3,
                    }
                ]
            }
        ),
    ],
)
def test_route_that_cannot_be_decoded(data):
    problem = reason_of(with_data(data))
    assert (problem.capture_id, problem.player_id) == (CID, PLAYER)
    assert "route could not be decoded" in problem.reason


def test_gzip_that_expands_too_much_is_refused(monkeypatch):
    monkeypatch.setattr(messages, "MAX_ROUTE_JSON_BYTES", 100)
    big = pack({"route": [{"latitude": 1}] * 50})
    assert "route could not be decoded" in reason_of(with_data(big)).reason


def test_error_text_never_contains_coordinates():
    problem = reason_of(
        with_data(pack({"route": [{"latitude": 34.123456, "longitude": 135.654321}]}))
    )
    assert "34.123456" not in str(problem) and "135.654321" not in str(problem)
