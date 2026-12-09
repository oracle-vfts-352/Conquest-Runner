"""Query parameters shared by the two list endpoints: limit, offset and the history cursor.

GET /api/v1/leaderboard  uses limit and offset.
GET /api/v1/captures     uses limit and cursor.

The cursor is opaque to clients: they must send back the `nextCursor` they received
and nothing else. Inside it is a version, the `createdAt` and the `captureId` of the
last capture of the page, so two captures with the same `createdAt` are never skipped
or repeated. It is base64url of a small JSON object. It is not signed: a forged cursor
can only change where the caller's OWN list starts, because the player always comes
from the verified token.
"""

import base64
import binascii
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from errors import INVALID_REQUEST, ApiError

DEFAULT_LIMIT = 20
MAX_LIMIT = 50

CURSOR_VERSION = 1
MAX_CURSOR_CHARS = 400

# ASCII digits only (str.isdigit also accepts other scripts), at most 9 of them.
_NUMBER = re.compile(r"[0-9]{1,9}")
_CURSOR_ALPHABET = re.compile(r"[A-Za-z0-9_-]+")
_CAPTURE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")


@dataclass(frozen=True)
class HistoryCursor:
    created_at: datetime  # timezone-aware
    capture_id: str


def parse_limit(value: object) -> int:
    """Read ?limit=. Missing means the default. 1 to 50, otherwise 400."""
    if value is None:
        return DEFAULT_LIMIT
    if not isinstance(value, str) or not _NUMBER.fullmatch(value):
        raise ApiError(400, INVALID_REQUEST, "The limit parameter is invalid.")
    number = int(value)
    if not 1 <= number <= MAX_LIMIT:
        raise ApiError(
            400, INVALID_REQUEST, f"The limit must be from 1 to {MAX_LIMIT}."
        )
    return number


def parse_offset(value: object) -> int:
    """Read ?offset=. Missing means 0. A whole number, 0 or more, otherwise 400."""
    if value is None:
        return 0
    if not isinstance(value, str) or not _NUMBER.fullmatch(value):
        raise ApiError(400, INVALID_REQUEST, "The offset parameter is invalid.")
    return int(value)


def _format(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def encode_cursor(created_at: datetime, capture_id: str) -> str:
    raw = json.dumps(
        {"v": CURSOR_VERSION, "t": _format(created_at), "c": capture_id},
        separators=(",", ":"),
    )
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(value: object) -> HistoryCursor | None:
    """Read ?cursor=. Missing means 'from the newest'. Anything else must be a cursor
    this API produced; otherwise 400."""
    if value is None:
        return None
    bad = ApiError(400, INVALID_REQUEST, "The cursor parameter is invalid.")
    if (
        not isinstance(value, str)
        or len(value) > MAX_CURSOR_CHARS
        or not _CURSOR_ALPHABET.fullmatch(value)
    ):
        raise bad
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
    except (binascii.Error, ValueError, RecursionError) as error:
        raise bad from error
    if not isinstance(data, dict) or set(data) != {"v", "t", "c"}:
        raise bad
    version, created, capture_id = data["v"], data["t"], data["c"]
    if type(version) is not int or version != CURSOR_VERSION:
        raise bad
    if not isinstance(created, str) or not isinstance(capture_id, str):
        raise bad
    if not _CAPTURE_ID.fullmatch(capture_id):
        raise bad
    try:
        parsed = datetime.fromisoformat(created)
    except ValueError as error:
        raise bad from error
    if parsed.tzinfo is None:
        raise bad
    return HistoryCursor(parsed, capture_id)
