"""limit, offset and the history cursor (list_query.py). No AWS."""

import base64
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from errors import ApiError
from list_query import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    HistoryCursor,
    decode_cursor,
    encode_cursor,
    parse_limit,
    parse_offset,
)

CREATED = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
CAPTURE = "capture_0123456789abcdef0123456789abcdef"


def raw_cursor(data) -> str:
    text = data if isinstance(data, str) else json.dumps(data, separators=(",", ":"))
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def assert_invalid(call, *args):
    with pytest.raises(ApiError) as caught:
        call(*args)
    assert (caught.value.status_code, caught.value.code) == (400, "INVALID_REQUEST")


# ---- limit and offset -------------------------------------------------------


def test_limit_defaults_and_accepts_the_range():
    assert parse_limit(None) == DEFAULT_LIMIT == 20
    assert parse_limit("1") == 1
    assert parse_limit("50") == MAX_LIMIT == 50
    assert parse_limit("007") == 7


@pytest.mark.parametrize(
    "value",
    ["0", "51", "-1", "", " 5", "5 ", "1.5", "1e1", "abc", "٣", "²", "1,2", "9" * 10]
    + [["5"], 5],
)
def test_bad_limit_is_invalid_request(value):
    assert_invalid(parse_limit, value)


def test_offset_defaults_and_accepts_zero_and_more():
    assert parse_offset(None) == 0
    assert parse_offset("0") == 0
    assert parse_offset("1000") == 1000


@pytest.mark.parametrize("value", ["-1", "", "1.0", "x", "٣", "9" * 10, ["1"], 1])
def test_bad_offset_is_invalid_request(value):
    assert_invalid(parse_offset, value)


# ---- cursor -----------------------------------------------------------------


def test_cursor_round_trip_keeps_the_time_and_the_capture_id():
    cursor = decode_cursor(encode_cursor(CREATED, CAPTURE))
    assert cursor == HistoryCursor(CREATED, CAPTURE)


def test_cursor_keeps_fractional_seconds():
    when = CREATED.replace(microsecond=250_000)
    assert decode_cursor(encode_cursor(when, CAPTURE)).created_at == when


def test_cursor_is_url_safe_and_has_no_padding():
    text = encode_cursor(CREATED, CAPTURE)
    assert text and set(text) <= set(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    )


def test_cursor_does_not_show_a_player_id():
    """The cursor holds a time and a capture id only. The capture id is derived from
    the player and the key with SHA-256, so it does not reveal the Cognito sub."""
    text = base64.urlsafe_b64decode(encode_cursor(CREATED, CAPTURE) + "==").decode()
    assert json.loads(text) == {"v": 1, "t": "2026-12-06T10:00:00Z", "c": CAPTURE}


def test_a_cursor_with_another_utc_offset_means_the_same_moment():
    tokyo = datetime(2026, 12, 6, 19, 0, 0, tzinfo=timezone(timedelta(hours=9)))
    assert decode_cursor(encode_cursor(tokyo, CAPTURE)).created_at == CREATED


def test_missing_cursor_means_from_the_newest():
    assert decode_cursor(None) is None


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not a cursor",
        "!!!!",
        "A" * 401,
        "e30",  # {} : wrong keys
        raw_cursor("[]"),
        raw_cursor("null"),
        raw_cursor("not json"),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z"}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z", "c": CAPTURE, "x": 1}),
        raw_cursor({"v": 2, "t": "2026-12-06T10:00:00Z", "c": CAPTURE}),
        raw_cursor({"v": True, "t": "2026-12-06T10:00:00Z", "c": CAPTURE}),
        raw_cursor({"v": "1", "t": "2026-12-06T10:00:00Z", "c": CAPTURE}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00", "c": CAPTURE}),  # no zone
        raw_cursor({"v": 1, "t": "2026-12-06", "c": CAPTURE}),
        raw_cursor({"v": 1, "t": "yesterday", "c": CAPTURE}),
        raw_cursor({"v": 1, "t": 5, "c": CAPTURE}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z", "c": 5}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z", "c": ""}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z", "c": "has space"}),
        raw_cursor({"v": 1, "t": "2026-12-06T10:00:00Z", "c": "x" * 101}),
        raw_cursor("[" * 300),
        ["x"],
        5,
    ],
)
def test_a_cursor_that_this_api_did_not_make_is_invalid_request(value):
    assert_invalid(decode_cursor, value)
