"""Reads one SQS message from the capture API (docs/WORKER_CONTRACT.md section 2).

Body: {"schemaVersion": 1, "captureId", "playerId", "route": {"encoding":
"gzip+base64", "data": ...}}. The route is decoded strictly and limited in size.
Error messages never contain coordinates or the message body.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import zlib
from dataclasses import dataclass
from datetime import datetime

from validation import Sample

SUPPORTED_SCHEMA_VERSION = 1
ROUTE_ENCODING = "gzip+base64"
CAPTURE_ID_PATTERN = re.compile(r"^capture_[0-9a-f]{32}$")
SAMPLE_FIELDS = frozenset({"latitude", "longitude", "timestamp", "accuracyMeters"})

# A route of 10,000 samples is about 1.04 MB of JSON. Refuse anything far larger
# (protection against a compressed message that expands to a huge size).
MAX_ROUTE_JSON_BYTES = 8_000_000


class UnreadableMessage(Exception):
    """The message cannot be used. The ids are set only if they could be read."""

    def __init__(
        self, reason: str, capture_id: str | None = None, player_id: str | None = None
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.capture_id = capture_id
        self.player_id = player_id


@dataclass(frozen=True)
class CaptureJob:
    capture_id: str
    player_id: str
    samples: list[Sample]


def _gunzip_limited(data: bytes) -> bytes:
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        raw = decoder.decompress(data, MAX_ROUTE_JSON_BYTES + 1)
    except zlib.error as error:
        raise ValueError("invalid gzip data") from error
    if len(raw) > MAX_ROUTE_JSON_BYTES or decoder.unconsumed_tail:
        raise ValueError("route is too large")
    if not decoder.eof:
        raise ValueError("incomplete gzip data")
    return raw


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise TypeError("timestamp is not text")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("timestamp has no time zone")
    return parsed


def _parse_samples(route: object) -> list[Sample]:
    if not isinstance(route, list):
        raise TypeError("route is not a list")
    samples = []
    for raw in route:
        if not isinstance(raw, dict) or set(raw) != SAMPLE_FIELDS:
            raise ValueError("a sample has the wrong fields")
        samples.append(
            Sample(
                latitude=raw["latitude"],
                longitude=raw["longitude"],
                timestamp=_parse_timestamp(raw["timestamp"]),
                accuracy_meters=raw["accuracyMeters"],
            )
        )
    return samples


def parse_message(body: object) -> CaptureJob:
    """Return the job, or raise UnreadableMessage."""
    try:
        document = json.loads(body)  # type: ignore[arg-type]
    except (TypeError, ValueError) as error:
        raise UnreadableMessage("body is not JSON") from error
    if not isinstance(document, dict):
        raise UnreadableMessage("body is not an object")

    capture_id = document.get("captureId")
    player_id = document.get("playerId")
    if not (isinstance(capture_id, str) and CAPTURE_ID_PATTERN.match(capture_id)):
        raise UnreadableMessage("captureId is missing or invalid")
    if not (isinstance(player_id, str) and player_id.strip()):
        raise UnreadableMessage("playerId is missing or invalid", capture_id)

    def unreadable(reason: str) -> UnreadableMessage:
        return UnreadableMessage(reason, capture_id, player_id)

    if document.get("schemaVersion") != SUPPORTED_SCHEMA_VERSION:
        raise unreadable("unsupported schemaVersion")
    route = document.get("route")
    if not isinstance(route, dict) or route.get("encoding") != ROUTE_ENCODING:
        raise unreadable("unsupported route encoding")
    data = route.get("data")
    if not isinstance(data, str):
        raise unreadable("route data is missing")

    try:
        compressed = base64.b64decode(data.encode("ascii"), validate=True)
        raw = _gunzip_limited(compressed)
        route_document = json.loads(raw.decode("utf-8"))
        if not isinstance(route_document, dict) or set(route_document) != {"route"}:
            raise ValueError("route document has the wrong shape")
        samples = _parse_samples(route_document["route"])
    except (binascii.Error, UnicodeError, TypeError, ValueError) as error:
        raise unreadable("route could not be decoded") from error

    return CaptureJob(capture_id, player_id, samples)
