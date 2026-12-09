"""Stores captures and territories in Amazon DynamoDB (the worker's side).

THE LAYOUT IS A PROPOSAL (docs/WORKER_DESIGN_PROPOSAL.md). It extends the capture
item of the API (docs/WORKER_CONTRACT.md section 3) and adds one item per owner:

    Capture   PK "CAPTURE#<captureId>", SK "META"   (written by the API and worker)
              worker attributes: attemptToken (S), attemptCount (N), leaseExpiresAt (N)
    Territory PK "TERRITORY#<ownerId>", SK "STATE"
              ownerId (S), publicId (S), colorIndex (N), areaM2 (N), version (N),
              updatedAt (S), geometry (B: gzip GeoJSON, absent when nothing is left),
              minLon, minLat, maxLon, maxLat (N: bounding box of the geometry)

Every capture result is committed with ONE TransactWriteItems: all territory
updates plus the capture's SUCCEEDED status. A transaction needs the permissions
of its operations (UpdateItem, GetItem, Scan here), not a separate permission.

The territory list is read with a Scan. That reads every item of the table and is
only acceptable while the table is small (MVP). The AWS client is passed in so
tests never contact AWS.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import BotoCoreError, ClientError

from config import MAX_TRANSACTION_ACTIONS
from geometry_codec import bounds_of, decode_geometry, empty_geometry, encode_geometry
from ports import (
    FAILED,
    PENDING,
    PROCESSING,
    RECEIVED,
    REJECTED,
    SUCCEEDED,
    CaptureState,
    ClaimResult,
    OwnershipLostError,
    StorageUnavailableError,
    StoredTerritory,
    TerritoryConflictError,
    TerritoryWrite,
    TransactionTooLargeError,
)

ALL_STATUSES = frozenset({RECEIVED, PENDING, PROCESSING, SUCCEEDED, REJECTED, FAILED})
_CONDITION_FAILED = "ConditionalCheckFailedException"
_deserializer = TypeDeserializer()


def format_timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _number(value: float) -> dict:
    """A DynamoDB number. Floats are written with fixed decimals (no exponent)."""
    if isinstance(value, int):
        return {"N": str(value)}
    return {"N": format(value, ".9f").rstrip("0").rstrip(".") or "0"}


def _attribute(value: object) -> dict:
    """Plain Python value -> DynamoDB attribute (Map, List, S, N, BOOL, NULL; no Sets)."""
    if value is None:
        return {"NULL": True}
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, (int, float)):
        return _number(value)
    if isinstance(value, str):
        return {"S": value}
    if isinstance(value, list):
        return {"L": [_attribute(item) for item in value]}
    if isinstance(value, dict):
        return {"M": {str(name): _attribute(item) for name, item in value.items()}}
    raise TypeError("unsupported value")


def _capture_key(capture_id: str) -> dict:
    return {"PK": {"S": f"CAPTURE#{capture_id}"}, "SK": {"S": "META"}}


def _territory_key(owner_id: str) -> dict:
    return {"PK": {"S": f"TERRITORY#{owner_id}"}, "SK": {"S": "STATE"}}


def _error_code(error: ClientError) -> str:
    return error.response.get("Error", {}).get("Code", "")


def _plain(item: dict) -> dict:
    return {name: _deserializer.deserialize(v) for name, v in item.items()}


def _text(item: dict, name: str) -> str:
    value = item[name]
    if not isinstance(value, str):
        raise TypeError(f"{name} is not a string")
    return value


def _count(item: dict, name: str, default: int | None = None) -> float:
    value = item.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise TypeError(f"{name} is not a number")
    return float(value)


def _capture_state(raw: dict) -> CaptureState:
    try:
        item = _plain(raw)
        status = _text(item, "status")
        if status not in ALL_STATUSES:
            raise ValueError("unknown status")
        lease = item.get("leaseExpiresAt")
        token = item.get("attemptToken")
        if token is not None and not isinstance(token, str):
            raise TypeError("attemptToken is not a string")
        return CaptureState(
            capture_id=_text(item, "captureId"),
            player_id=_text(item, "playerId"),
            status=status,
            attempt_count=int(_count(item, "attemptCount", 0)),
            lease_expires_at=_count(item, "leaseExpiresAt")
            if lease is not None
            else None,
            attempt_token=token,
        )
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        raise StorageUnavailableError("A stored capture could not be read.") from error


def _territory(raw: dict) -> StoredTerritory:
    try:
        item = _plain(raw)
        data = item.get("geometry")
        return StoredTerritory(
            owner_id=_text(item, "ownerId"),
            public_id=_text(item, "publicId"),
            color_index=int(_count(item, "colorIndex")),
            geometry=decode_geometry(bytes(data)) if data else empty_geometry(),
            area_m2=_count(item, "areaM2"),
            version=int(_count(item, "version")),
        )
    except (KeyError, TypeError, ValueError, ArithmeticError, OSError) as error:
        raise StorageUnavailableError(
            "A stored territory could not be read."
        ) from error


class DynamoDbWorldStore:
    def __init__(self, client: object, table_name: str) -> None:
        self._client = client
        self._table = table_name

    # -- captures ------------------------------------------------------------------

    def get_capture(self, capture_id: str) -> CaptureState | None:
        try:
            response = self._client.get_item(
                TableName=self._table, Key=_capture_key(capture_id), ConsistentRead=True
            )
        except (BotoCoreError, ClientError) as error:
            raise StorageUnavailableError("The database is unavailable.") from error
        item = response.get("Item")
        return _capture_state(item) if item is not None else None

    def claim_capture(
        self, capture_id: str, now: datetime, lease_seconds: int
    ) -> ClaimResult:
        token = uuid.uuid4().hex
        now_epoch = now.timestamp()
        try:
            response = self._client.update_item(
                TableName=self._table,
                Key=_capture_key(capture_id),
                UpdateExpression=(
                    "SET #s = :processing, updatedAt = :now, leaseExpiresAt = :lease,"
                    " attemptToken = :token ADD attemptCount :one"
                ),
                ConditionExpression=(
                    "#s IN (:received, :pending) OR (#s = :processing AND"
                    " (attribute_not_exists(leaseExpiresAt) OR leaseExpiresAt < :nowEpoch))"
                ),
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={
                    ":processing": {"S": PROCESSING},
                    ":received": {"S": RECEIVED},
                    ":pending": {"S": PENDING},
                    ":now": {"S": format_timestamp(now)},
                    ":lease": _number(now_epoch + lease_seconds),
                    ":nowEpoch": _number(now_epoch),
                    ":token": {"S": token},
                    ":one": {"N": "1"},
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as error:
            if _error_code(error) != _CONDITION_FAILED:
                raise StorageUnavailableError("The database is unavailable.") from error
            state = self.get_capture(capture_id)
            if state is None:
                raise StorageUnavailableError(
                    "The capture record is missing."
                ) from error
            return ClaimResult(False, None, state)
        except BotoCoreError as error:
            raise StorageUnavailableError("The database is unavailable.") from error
        return ClaimResult(True, token, _capture_state(response["Attributes"]))

    def finish_capture(
        self,
        capture_id: str,
        token: str,
        status: str,
        now: datetime,
        payload: dict,
    ) -> None:
        # A finish always needs the token of the claim. Without one, a worker could end
        # a capture another worker still holds a lease on (WORKER_CONTRACT.md 4.2, E).
        if not isinstance(token, str) or not token:
            raise ValueError("finish_capture needs the attempt token of the claim.")
        attribute_name = "result" if status == "SUCCEEDED" else "error"
        values = {
            ":status": {"S": status},
            ":now": {"S": format_timestamp(now)},
            ":payload": _attribute(payload),
            ":processing": {"S": PROCESSING},
            ":token": {"S": token},
        }
        self._finish_update(
            capture_id,
            attribute_name,
            "#s = :processing AND attemptToken = :token",
            values,
        )

    def fail_unclaimed(
        self,
        capture_id: str,
        observed: CaptureState,
        now: datetime,
        payload: dict,
    ) -> None:
        """FAILED without a claim, only if nobody holds a live lease and nothing changed.

        The token in the condition is the one that was read: a claim made since then
        sets a new token, so the write fails instead of overriding that worker.
        """
        values = {
            ":status": {"S": FAILED},
            ":now": {"S": format_timestamp(now)},
            ":payload": _attribute(payload),
            ":received": {"S": RECEIVED},
            ":pending": {"S": PENDING},
            ":processing": {"S": PROCESSING},
            ":nowEpoch": _number(now.timestamp()),
        }
        condition = (
            "#s IN (:received, :pending, :processing)"
            " AND (attribute_not_exists(leaseExpiresAt) OR leaseExpiresAt < :nowEpoch)"
        )
        if observed.attempt_token is None:
            condition += " AND attribute_not_exists(attemptToken)"
        else:
            condition += " AND attemptToken = :token"
            values[":token"] = {"S": observed.attempt_token}
        self._finish_update(capture_id, "error", condition, values)

    def _finish_update(
        self, capture_id: str, attribute_name: str, condition: str, values: dict
    ) -> None:
        try:
            self._client.update_item(
                TableName=self._table,
                Key=_capture_key(capture_id),
                # "result" and "error" are DynamoDB reserved words: always use an alias.
                UpdateExpression=(
                    "SET #s = :status, #p = :payload, updatedAt = :now"
                    " REMOVE leaseExpiresAt"
                ),
                ConditionExpression=condition,
                ExpressionAttributeNames={"#s": "status", "#p": attribute_name},
                ExpressionAttributeValues=values,
            )
        except ClientError as error:
            if _error_code(error) == _CONDITION_FAILED:
                raise OwnershipLostError from error
            raise StorageUnavailableError("The database is unavailable.") from error
        except BotoCoreError as error:
            raise StorageUnavailableError("The database is unavailable.") from error

    # -- territories ---------------------------------------------------------------

    def load_territories(self) -> dict[str, StoredTerritory]:
        territories: dict[str, StoredTerritory] = {}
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
                    "ConsistentRead": True,
                }
                if start_key:
                    arguments["ExclusiveStartKey"] = start_key
                response = self._client.scan(**arguments)
                for raw in response.get("Items", []):
                    territory = _territory(raw)
                    territories[territory.owner_id] = territory
                start_key = response.get("LastEvaluatedKey")
                if not start_key:
                    return territories
        except (BotoCoreError, ClientError) as error:
            raise StorageUnavailableError("The database is unavailable.") from error

    def commit_capture(
        self,
        capture_id: str,
        token: str,
        now: datetime,
        writes: list[TerritoryWrite],
        result: dict,
    ) -> None:
        now_text = {"S": format_timestamp(now)}
        actions = [self._territory_action(write, now_text) for write in writes]
        actions.append(
            {
                "Update": {
                    "TableName": self._table,
                    "Key": _capture_key(capture_id),
                    "UpdateExpression": (
                        "SET #s = :succeeded, #r = :result, updatedAt = :now"
                        " REMOVE leaseExpiresAt"
                    ),
                    "ConditionExpression": "#s = :processing AND attemptToken = :token",
                    "ExpressionAttributeNames": {"#s": "status", "#r": "result"},
                    "ExpressionAttributeValues": {
                        ":succeeded": {"S": "SUCCEEDED"},
                        ":processing": {"S": PROCESSING},
                        ":token": {"S": token},
                        ":result": _attribute(result),
                        ":now": now_text,
                    },
                }
            }
        )
        if len(actions) > MAX_TRANSACTION_ACTIONS:
            # DynamoDB would refuse it anyway. Nothing is sent.
            raise TransactionTooLargeError
        try:
            self._client.transact_write_items(TransactItems=actions)
        except ClientError as error:
            raise self._transaction_error(error, len(actions)) from error
        except BotoCoreError as error:
            raise StorageUnavailableError("The database is unavailable.") from error

    def _territory_action(self, write: TerritoryWrite, now_text: dict) -> dict:
        values = {
            ":owner": {"S": write.owner_id},
            ":public": {"S": write.public_id},
            ":color": _number(write.color_index),
            ":area": _number(write.area_m2),
            ":now": now_text,
        }
        sets = [
            "ownerId = :owner",
            "publicId = :public",
            "colorIndex = :color",
            "areaM2 = :area",
            "updatedAt = :now",
        ]
        removes: list[str] = []
        if write.geometry is not None:
            min_lon, min_lat, max_lon, max_lat = bounds_of(write.geometry)
            values.update(
                {
                    ":geometry": {"B": encode_geometry(write.geometry)},
                    ":minLon": _number(min_lon),
                    ":minLat": _number(min_lat),
                    ":maxLon": _number(max_lon),
                    ":maxLat": _number(max_lat),
                }
            )
            sets += [
                "geometry = :geometry",
                "minLon = :minLon",
                "minLat = :minLat",
                "maxLon = :maxLon",
                "maxLat = :maxLat",
            ]
        else:
            removes = ["geometry", "minLon", "minLat", "maxLon", "maxLat"]

        if write.expected_version is None:
            condition = "attribute_not_exists(PK)"
            sets.append("#v = :newVersion")
            values[":newVersion"] = {"N": "1"}
        else:
            condition = "#v = :expected"
            sets.append("#v = :newVersion")
            values[":expected"] = _number(write.expected_version)
            values[":newVersion"] = _number(write.expected_version + 1)

        expression = "SET " + ", ".join(sets)
        if removes:
            expression += " REMOVE " + ", ".join(removes)
        return {
            "Update": {
                "TableName": self._table,
                "Key": _territory_key(write.owner_id),
                "UpdateExpression": expression,
                "ConditionExpression": condition,
                "ExpressionAttributeNames": {"#v": "version"},
                "ExpressionAttributeValues": values,
            }
        }

    @staticmethod
    def _transaction_error(error: ClientError, action_count: int) -> Exception:
        """Tell apart: the claim is lost, a territory changed, or a temporary failure."""
        if _error_code(error) != "TransactionCanceledException":
            return StorageUnavailableError("The database is unavailable.")
        reasons = error.response.get("CancellationReasons") or []
        if len(reasons) != action_count:
            return StorageUnavailableError("The database is unavailable.")
        codes = [reason.get("Code") for reason in reasons]
        if codes[-1] == "ConditionalCheckFailed":
            return OwnershipLostError()
        if "ConditionalCheckFailed" in codes[:-1]:
            return TerritoryConflictError()
        return StorageUnavailableError("The database is unavailable.")
