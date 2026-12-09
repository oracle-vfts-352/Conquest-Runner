"""Reads the ranked territories from DynamoDB for the leaderboard (read-only).

Layout written by the worker (backend/worker/storage.py):

    PK "TERRITORY#<ownerId>", SK "STATE"
    ownerId, publicId (S), colorIndex, areaM2 (N), updatedAt (S), ...

IAM needed (read only): dynamodb:Scan. The API role already has it.

LIMITATION (MVP): this is a Scan. It reads EVERY item of the table (captures and
territories of all players), in pages of up to 1 MB, and the filter is applied after the
read, so the cost grows with the whole table. The projection leaves out `geometry`
and the other large attributes in the response, but DynamoDB still reads whole items.
The read is strongly consistent, so a player sees a capture that just succeeded.
This is fine for a demo-size table. The real fix, after the MVP, is a maintained
ranking (an index on a score, or a stored leaderboard item).
"""

import math
from datetime import datetime
from decimal import Decimal

from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import BotoCoreError, ClientError

from leaderboard_api import RankedTerritory
from ports import StorageUnavailableError

_deserializer = TypeDeserializer()

# None of these names is a DynamoDB reserved word, so no #alias is needed.
PROJECTION = "ownerId, publicId, colorIndex, areaM2, updatedAt"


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


def ranked_from_item(raw_item: dict) -> RankedTerritory:
    try:
        item = {name: _deserializer.deserialize(v) for name, v in raw_item.items()}
        color = int(_number(item, "colorIndex"))
        if not 0 <= color <= 11:
            raise ValueError("colorIndex out of range")
        updated_at = datetime.fromisoformat(_text(item, "updatedAt"))
        if updated_at.tzinfo is None:
            raise ValueError("updatedAt has no time zone")
        return RankedTerritory(
            owner_id=_text(item, "ownerId"),
            public_id=_text(item, "publicId"),
            color_index=color,
            area_m2=_number(item, "areaM2"),
            updated_at=updated_at,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise StorageUnavailableError(
            "A stored territory could not be read."
        ) from error


class DynamoDbLeaderboardReader:
    def __init__(self, client: object, table_name: str) -> None:
        self._client = client
        self._table = table_name

    def list_ranked_territories(self) -> list[RankedTerritory]:
        records: list[RankedTerritory] = []
        start_key = None
        try:
            while True:
                arguments = {
                    "TableName": self._table,
                    "ConsistentRead": True,
                    "FilterExpression": (
                        "begins_with(PK, :prefix) AND SK = :sk AND areaM2 > :zero"
                    ),
                    "ProjectionExpression": PROJECTION,
                    "ExpressionAttributeValues": {
                        ":prefix": {"S": "TERRITORY#"},
                        ":sk": {"S": "STATE"},
                        ":zero": {"N": "0"},
                    },
                }
                if start_key:
                    arguments["ExclusiveStartKey"] = start_key
                response = self._client.scan(**arguments)
                records.extend(
                    ranked_from_item(raw) for raw in response.get("Items", [])
                )
                start_key = response.get("LastEvaluatedKey")
                if not start_key:
                    return records
        except (BotoCoreError, ClientError) as error:
            raise StorageUnavailableError("The database is unavailable.") from error
