"""Reads territories from DynamoDB for the API (read-only).

Layout written by the worker (backend/worker/storage.py, docs/WORKER_DESIGN_PROPOSAL.md):

    PK "TERRITORY#<ownerId>", SK "STATE"
    ownerId, publicId (S), colorIndex, areaM2 (N), updatedAt (S),
    geometry (B: gzip GeoJSON, absent when nothing is left),
    minLon, minLat, maxLon, maxLat (N)

The geometry is gzip + JSON, so the standard library is enough: this Lambda
needs no Shapely. IAM needed (read only): dynamodb:GetItem and dynamodb:Scan.

list_territories uses a Scan. It reads every item of the table and is only
acceptable while the table is small (MVP). Not finished: needs a better index.
"""

import json
import math
import zlib
from decimal import Decimal

from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import BotoCoreError, ClientError

from ports import StorageUnavailableError
from territory_api import BBox, TerritoryRecord, intersects

_deserializer = TypeDeserializer()
MAX_GEOMETRY_JSON_BYTES = 2_000_000  # protects against a corrupt item (zip bomb)


def _text(item: dict, name: str) -> str:
    value = item[name]
    if not isinstance(value, str) or not value:
        raise TypeError(f"{name} is not text")
    return value


def _number(item: dict, name: str) -> float:
    value = item[name]
    if isinstance(value, bool) or not isinstance(value, Decimal):
        raise TypeError(f"{name} is not a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} is not finite")
    return number


def _unpack_geometry(data: object) -> dict:
    raw = bytes(data)  # type: ignore[arg-type]
    decoder = zlib.decompressobj(wbits=31)
    text = decoder.decompress(raw, MAX_GEOMETRY_JSON_BYTES)
    if decoder.unconsumed_tail:
        raise ValueError("geometry is too large")
    geometry = json.loads(text.decode("utf-8"))
    if (
        not isinstance(geometry, dict)
        or geometry.get("type") not in ("Polygon", "MultiPolygon")
        or not isinstance(geometry.get("coordinates"), list)
    ):
        raise ValueError("geometry is not a polygon")
    return geometry


def record_from_item(raw_item: dict) -> TerritoryRecord:
    try:
        item = {name: _deserializer.deserialize(v) for name, v in raw_item.items()}
        data = item.get("geometry")
        geometry = _unpack_geometry(data) if data else None
        bbox = None
        if geometry is not None:
            bbox = (
                _number(item, "minLon"),
                _number(item, "minLat"),
                _number(item, "maxLon"),
                _number(item, "maxLat"),
            )
        color = int(_number(item, "colorIndex"))
        if not 0 <= color <= 11:
            raise ValueError("colorIndex out of range")
        return TerritoryRecord(
            owner_id=_text(item, "ownerId"),
            public_id=_text(item, "publicId"),
            color_index=color,
            area_m2=_number(item, "areaM2"),
            updated_at=_text(item, "updatedAt"),
            geometry=geometry,
            bbox=bbox,
        )
    except (KeyError, TypeError, ValueError, OSError, zlib.error, EOFError) as error:
        raise StorageUnavailableError(
            "A stored territory could not be read."
        ) from error


class DynamoDbTerritoryReader:
    def __init__(self, client: object, table_name: str) -> None:
        self._client = client
        self._table = table_name

    def get_territory(self, owner_id: str) -> TerritoryRecord | None:
        try:
            response = self._client.get_item(
                TableName=self._table,
                Key={"PK": {"S": f"TERRITORY#{owner_id}"}, "SK": {"S": "STATE"}},
                ConsistentRead=True,
            )
        except (BotoCoreError, ClientError) as error:
            raise StorageUnavailableError("The database is unavailable.") from error
        item = response.get("Item")
        return None if item is None else record_from_item(item)

    def list_territories(self, bbox: BBox | None) -> list[TerritoryRecord]:
        records: list[TerritoryRecord] = []
        start_key = None
        try:
            while True:
                arguments = {
                    "TableName": self._table,
                    "FilterExpression": "begins_with(PK, :prefix) AND SK = :sk",
                    "ExpressionAttributeValues": {
                        ":prefix": {"S": "TERRITORY#"},
                        ":sk": {"S": "STATE"},
                    },
                }
                if start_key:
                    arguments["ExclusiveStartKey"] = start_key
                response = self._client.scan(**arguments)
                for raw in response.get("Items", []):
                    record = record_from_item(raw)
                    if record.geometry is None:
                        continue
                    if bbox is None or intersects(record.bbox, bbox):
                        records.append(record)
                start_key = response.get("LastEvaluatedKey")
                if not start_key:
                    return records
        except (BotoCoreError, ClientError) as error:
            raise StorageUnavailableError("The database is unavailable.") from error
