"""The territory and player endpoints (docs/API_CONTRACT.md section 5A).

GET /api/v1/players/me  -> the caller's net owned area
GET /api/v1/territories -> GeoJSON, one feature per owner, optional ?bbox=

It knows nothing about HTTP or DynamoDB. It only uses the TerritoryReader port.

Privacy (owner identity option B): the response never contains a Cognito `sub`
or any internal user ID. Other owners are only a random `publicId`, a colour
index and their area. `isMine` is computed from the verified token.
No private route samples are ever read here.

Not finished: geometry is returned as stored (no simplification yet) and the
whole table is scanned (MVP size only).
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from config import MAX_TERRITORY_RESPONSE_BYTES
from errors import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    TERRITORY_LIMIT_EXCEEDED,
    ApiError,
)
from ports import StorageUnavailableError

BBox = tuple[float, float, float, float]  # min_lon, min_lat, max_lon, max_lat


@dataclass(frozen=True)
class TerritoryRecord:
    owner_id: str  # internal only, never returned
    public_id: str
    color_index: int
    area_m2: float
    updated_at: str  # ISO 8601 UTC, e.g. 2026-12-02T05:00:00Z
    geometry: dict | None  # GeoJSON Polygon/MultiPolygon, None when nothing is owned
    bbox: BBox | None


class TerritoryReader(Protocol):
    def get_territory(self, owner_id: str) -> TerritoryRecord | None:
        """Return the owner's territory, or None. Raise StorageUnavailableError."""

    def list_territories(self, bbox: BBox | None) -> list[TerritoryRecord]:
        """Return territories that own land (and intersect bbox when given)."""


def parse_bbox(value: object) -> BBox | None:
    """Read ?bbox=minLon,minLat,maxLon,maxLat. None means 'not given'."""
    if value is None:
        return None
    bad = ApiError(400, INVALID_REQUEST, "The bbox parameter is invalid.")
    if not isinstance(value, str):
        raise bad
    parts = value.split(",")
    if len(parts) != 4:
        raise bad
    numbers = []
    for part in parts:
        text = part.strip()
        try:
            number = float(text)
        except ValueError as error:
            raise bad from error
        if not math.isfinite(number):
            raise bad
        numbers.append(number)
    min_lon, min_lat, max_lon, max_lat = numbers
    if not (-180 <= min_lon <= max_lon <= 180 and -90 <= min_lat <= max_lat <= 90):
        raise bad
    return min_lon, min_lat, max_lon, max_lat


def intersects(record_bbox: BBox | None, bbox: BBox) -> bool:
    if record_bbox is None:
        return False
    return not (
        record_bbox[2] < bbox[0]
        or record_bbox[0] > bbox[2]
        or record_bbox[3] < bbox[1]
        or record_bbox[1] > bbox[3]
    )


def _format(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _unavailable() -> ApiError:
    return ApiError(503, INTERNAL_ERROR, "The service is temporarily unavailable.")


class TerritoryService:
    def __init__(
        self,
        reader: TerritoryReader,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_response_bytes: int = MAX_TERRITORY_RESPONSE_BYTES,
    ) -> None:
        self._reader = reader
        self._clock = clock
        self._max_bytes = max_response_bytes

    def get_player(self, player_id: str) -> dict:
        try:
            record = self._reader.get_territory(player_id)
        except StorageUnavailableError as error:
            raise _unavailable() from error
        if record is None or record.geometry is None:
            return {"currentAreaM2": 0, "territoryUpdatedAt": None}
        return {
            "currentAreaM2": round(record.area_m2, 2),
            "territoryUpdatedAt": record.updated_at,
        }

    def get_territories(self, player_id: str, bbox: BBox | None) -> dict:
        try:
            records = self._reader.list_territories(bbox)
        except StorageUnavailableError as error:
            raise _unavailable() from error

        features = []
        for record in sorted(records, key=lambda item: item.public_id):
            if record.geometry is None:
                continue
            if bbox is not None and not intersects(record.bbox, bbox):
                continue
            features.append(
                {
                    "type": "Feature",
                    "id": record.public_id,
                    "geometry": record.geometry,
                    "properties": {
                        # Same value as the top-level id: GeoJSON puts the id on
                        # the Feature, but map libraries use a property as the key
                        # of string ids ("promoteId"), so both are sent.
                        "id": record.public_id,
                        "isMine": record.owner_id == player_id,
                        "colorIndex": record.color_index,
                        "areaM2": round(record.area_m2, 2),
                        "updatedAt": record.updated_at,
                    },
                }
            )
        body = {
            "type": "FeatureCollection",
            "generatedAt": _format(self._clock()),
            "features": features,
        }
        size = len(json.dumps(body, separators=(",", ":")).encode("utf-8"))
        if size > self._max_bytes:
            raise ApiError(
                400,
                TERRITORY_LIMIT_EXCEEDED,
                "The result is too large. Request a smaller bbox.",
            )
        return body
