"""Tests for the DynamoDB code, with a fake boto3 client. Nothing contacts AWS."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from shapely.geometry import Polygon, box

import storage
from geometry_codec import decode_geometry, encode_geometry
from ports import (
    CaptureState,
    OwnershipLostError,
    StorageUnavailableError,
    TerritoryConflictError,
    TerritoryWrite,
)
from storage import DynamoDbWorldStore

TABLE = "test-table"
CAPTURE = "capture_0123456789abcdef0123456789abcdef"
NOW = datetime(2026, 12, 3, 1, 2, 3, 456789, tzinfo=UTC)


def client_error(code, operation="Op", **extra):
    return ClientError(
        {"Error": {"Code": code, "Message": "details"}, **extra}, operation
    )


class FakeClient:
    """Records every call. Answers come from queues the test fills."""

    def __init__(self):
        self.calls = []
        self.answers = {
            "get_item": [],
            "update_item": [],
            "scan": [],
            "transact_write_items": [],
        }

    def _call(self, name, **arguments):
        self.calls.append((name, arguments))
        answer = self.answers[name].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def get_item(self, **arguments):
        return self._call("get_item", **arguments)

    def update_item(self, **arguments):
        return self._call("update_item", **arguments)

    def scan(self, **arguments):
        return self._call("scan", **arguments)

    def transact_write_items(self, **arguments):
        return self._call("transact_write_items", **arguments)


def capture_item(status="PENDING", **extra):
    item = {
        "PK": {"S": f"CAPTURE#{CAPTURE}"},
        "SK": {"S": "META"},
        "captureId": {"S": CAPTURE},
        "playerId": {"S": "alice"},
        "status": {"S": status},
    }
    item.update(extra)
    return item


def territory_item(owner="alice", geometry=None, **extra):
    item = {
        "PK": {"S": f"TERRITORY#{owner}"},
        "SK": {"S": "STATE"},
        "ownerId": {"S": owner},
        "publicId": {"S": "pub-1"},
        "colorIndex": {"N": "3"},
        "areaM2": {"N": "100.5"},
        "version": {"N": "2"},
    }
    if geometry is not None:
        item["geometry"] = {"B": encode_geometry(geometry)}
    item.update(extra)
    return item


@pytest.fixture
def fake():
    return FakeClient()


@pytest.fixture
def world(fake):
    return DynamoDbWorldStore(fake, TABLE)


def has_set_or_binary(value):
    if isinstance(value, dict):
        return any(k in ("SS", "NS", "BS", "B") for k in value) or any(
            has_set_or_binary(v) for v in value.values()
        )
    if isinstance(value, list):
        return any(has_set_or_binary(v) for v in value)
    return False


# --- numbers and attributes ----------------------------------------------------------------


def test_numbers_are_written_without_exponents():
    assert storage._number(5) == {"N": "5"}
    assert storage._number(0.00001) == {"N": "0.00001"}
    assert storage._number(1234.5) == {"N": "1234.5"}
    assert storage._number(135.19) == {"N": "135.19"}
    assert storage._number(0.0) == {"N": "0"}


def test_attribute_builds_maps_without_sets():
    attribute = storage._attribute(
        {"code": "X", "n": 1.5, "ok": True, "l": [1, "a", None]}
    )
    assert attribute["M"]["code"] == {"S": "X"}
    assert attribute["M"]["n"] == {"N": "1.5"}
    assert not has_set_or_binary(attribute)


def test_attribute_refuses_unsupported_values():
    with pytest.raises(TypeError):
        storage._attribute({"x": {1, 2}})


# --- get_capture ---------------------------------------------------------------------------------


def test_get_capture_reads_consistently_and_parses(world, fake):
    fake.answers["get_item"].append(
        {
            "Item": capture_item(
                "PROCESSING", attemptCount={"N": "2"}, leaseExpiresAt={"N": "1000.5"}
            )
        }
    )
    state = world.get_capture(CAPTURE)
    assert (state.status, state.attempt_count, state.lease_expires_at) == (
        "PROCESSING",
        2,
        1000.5,
    )
    _, arguments = fake.calls[0]
    assert arguments["ConsistentRead"] is True
    assert arguments["Key"] == {"PK": {"S": f"CAPTURE#{CAPTURE}"}, "SK": {"S": "META"}}
    assert arguments["TableName"] == TABLE


def test_get_capture_without_lease_and_attempts(world, fake):
    fake.answers["get_item"].append({"Item": capture_item()})
    state = world.get_capture(CAPTURE)
    assert state.attempt_count == 0 and state.lease_expires_at is None


def test_get_capture_missing_returns_none(world, fake):
    fake.answers["get_item"].append({})
    assert world.get_capture(CAPTURE) is None


@pytest.mark.parametrize(
    "bad",
    [
        {"status": {"N": "1"}},
        {"status": {"S": "DONE"}},
        {"playerId": {"BOOL": True}},
        {"attemptCount": {"S": "2"}},
        {"leaseExpiresAt": {"BOOL": True}},
    ],
)
def test_get_capture_unreadable_item_is_unavailable(world, fake, bad):
    item = capture_item()
    item.update(bad)
    fake.answers["get_item"].append({"Item": item})
    with pytest.raises(StorageUnavailableError):
        world.get_capture(CAPTURE)


def test_get_capture_missing_attribute_is_unavailable(world, fake):
    item = capture_item()
    del item["playerId"]
    fake.answers["get_item"].append({"Item": item})
    with pytest.raises(StorageUnavailableError):
        world.get_capture(CAPTURE)


@pytest.mark.parametrize(
    "error",
    [client_error("AccessDeniedException"), EndpointConnectionError(endpoint_url="x")],
)
def test_get_capture_aws_failure_is_unavailable(world, fake, error):
    fake.answers["get_item"].append(error)
    with pytest.raises(StorageUnavailableError) as caught:
        world.get_capture(CAPTURE)
    assert "details" not in str(caught.value)


# --- claim ----------------------------------------------------------------------------------------


def test_claim_sends_the_conditional_update(world, fake):
    fake.answers["update_item"].append(
        {"Attributes": capture_item("PROCESSING", attemptCount={"N": "1"})}
    )
    result = world.claim_capture(CAPTURE, NOW, 120)
    assert result.claimed and result.token and result.state.attempt_count == 1
    _, arguments = fake.calls[0]
    assert arguments["ReturnValues"] == "ALL_NEW"
    assert "ADD attemptCount :one" in arguments["UpdateExpression"]
    condition = arguments["ConditionExpression"]
    assert "#s IN (:received, :pending)" in condition
    assert "leaseExpiresAt < :nowEpoch" in condition
    values = arguments["ExpressionAttributeValues"]
    assert values[":token"] == {"S": result.token}
    assert float(values[":lease"]["N"]) == pytest.approx(NOW.timestamp() + 120)
    assert values[":now"] == {"S": "2026-12-03T01:02:03.456789Z"}
    assert arguments["ExpressionAttributeNames"] == {"#s": "status"}


def test_claim_tokens_differ_between_calls(world, fake):
    for _ in range(2):
        fake.answers["update_item"].append({"Attributes": capture_item("PROCESSING")})
    assert (
        world.claim_capture(CAPTURE, NOW, 1).token
        != world.claim_capture(CAPTURE, NOW, 1).token
    )


def test_claim_refused_returns_the_current_state(world, fake):
    fake.answers["update_item"].append(client_error("ConditionalCheckFailedException"))
    fake.answers["get_item"].append({"Item": capture_item("SUCCEEDED")})
    result = world.claim_capture(CAPTURE, NOW, 120)
    assert not result.claimed and result.token is None
    assert result.state.status == "SUCCEEDED"


def test_claim_refused_but_record_gone_is_unavailable(world, fake):
    fake.answers["update_item"].append(client_error("ConditionalCheckFailedException"))
    fake.answers["get_item"].append({})
    with pytest.raises(StorageUnavailableError):
        world.claim_capture(CAPTURE, NOW, 120)


@pytest.mark.parametrize(
    "error",
    [
        client_error("ProvisionedThroughputExceededException"),
        EndpointConnectionError(endpoint_url="x"),
    ],
)
def test_claim_other_failure_is_unavailable(world, fake, error):
    fake.answers["update_item"].append(error)
    with pytest.raises(StorageUnavailableError):
        world.claim_capture(CAPTURE, NOW, 120)


# --- finish ---------------------------------------------------------------------------------------


def test_finish_with_token_is_conditional_on_the_token(world, fake):
    fake.answers["update_item"].append({})
    world.finish_capture(
        CAPTURE, "tok", "REJECTED", NOW, {"code": "ROUTE_TOO_SHORT", "message": "m"}
    )
    _, arguments = fake.calls[0]
    assert (
        arguments["ConditionExpression"] == "#s = :processing AND attemptToken = :token"
    )
    assert arguments["ExpressionAttributeNames"]["#p"] == "error"
    assert "#p = :payload" in arguments["UpdateExpression"]
    assert "REMOVE leaseExpiresAt" in arguments["UpdateExpression"]
    values = arguments["ExpressionAttributeValues"]
    assert values[":token"] == {"S": "tok"} and values[":status"] == {"S": "REJECTED"}
    assert values[":payload"]["M"]["code"] == {"S": "ROUTE_TOO_SHORT"}
    assert not has_set_or_binary(values[":payload"])


def test_finish_succeeded_writes_result_not_error(world, fake):
    fake.answers["update_item"].append({})
    world.finish_capture(
        CAPTURE,
        "tok",
        "SUCCEEDED",
        NOW,
        {"capturedAreaM2": 0, "totalOwnedAreaM2": 12.5},
    )
    _, arguments = fake.calls[0]
    assert arguments["ExpressionAttributeNames"]["#p"] == "result"
    assert "#p = :payload" in arguments["UpdateExpression"]
    assert arguments["ExpressionAttributeValues"][":payload"]["M"][
        "totalOwnedAreaM2"
    ] == {"N": "12.5"}


@pytest.mark.parametrize("token", [None, ""])
def test_finish_without_a_token_is_refused_before_any_call(world, fake, token):
    """No token, no write. A tokenless finish could end a capture whose lease another
    worker still holds, so the store has no such operation any more."""
    with pytest.raises(ValueError):
        world.finish_capture(
            CAPTURE, token, "FAILED", NOW, {"code": "X", "message": "m"}
        )
    assert fake.calls == []


# --- fail_unclaimed: FAILED for a capture the worker does not own -------------------------------

NOW_EPOCH = NOW.timestamp()
FAIL_PAYLOAD = {"code": "CAPTURE_PROCESSING_FAILED", "message": "m"}


def observed(token=None, **fields):
    return CaptureState(CAPTURE, "alice", "PROCESSING", 3, None, token, **fields)


def test_fail_unclaimed_needs_no_live_lease_and_the_token_that_was_read(world, fake):
    fake.answers["update_item"].append({})
    world.fail_unclaimed(CAPTURE, observed("tok-3"), NOW, FAIL_PAYLOAD)
    _, arguments = fake.calls[0]
    condition = arguments["ConditionExpression"]
    # not final
    assert "#s IN (:received, :pending, :processing)" in condition
    # no live lease: never set, or already over
    assert (
        "attribute_not_exists(leaseExpiresAt) OR leaseExpiresAt < :nowEpoch"
        in condition
    )
    # nobody claimed it since it was read
    assert "attemptToken = :token" in condition
    values = arguments["ExpressionAttributeValues"]
    assert values[":token"] == {"S": "tok-3"}
    assert values[":nowEpoch"] == storage._number(NOW_EPOCH)
    assert values[":status"] == {"S": "FAILED"}
    assert arguments["ExpressionAttributeNames"]["#p"] == "error"
    assert "REMOVE leaseExpiresAt" in arguments["UpdateExpression"]
    assert values[":payload"]["M"]["code"] == {"S": "CAPTURE_PROCESSING_FAILED"}


def test_fail_unclaimed_for_a_capture_never_claimed_requires_no_token(world, fake):
    """A message that cannot be read can arrive before any claim: the capture has no
    attemptToken, and the write must still fail if one appears in the meantime."""
    fake.answers["update_item"].append({})
    world.fail_unclaimed(CAPTURE, observed(None), NOW, FAIL_PAYLOAD)
    _, arguments = fake.calls[0]
    assert "attribute_not_exists(attemptToken)" in arguments["ConditionExpression"]
    assert ":token" not in arguments["ExpressionAttributeValues"]


def test_fail_unclaimed_is_refused_when_the_condition_fails(world, fake):
    """A live lease, a newer claim or a final status: DynamoDB answers
    ConditionalCheckFailedException and the store reports it as lost ownership."""
    fake.answers["update_item"].append(client_error("ConditionalCheckFailedException"))
    with pytest.raises(OwnershipLostError):
        world.fail_unclaimed(CAPTURE, observed("tok-3"), NOW, FAIL_PAYLOAD)


@pytest.mark.parametrize(
    "error",
    [client_error("InternalServerError"), EndpointConnectionError(endpoint_url="x")],
)
def test_fail_unclaimed_other_failure_is_unavailable(world, fake, error):
    fake.answers["update_item"].append(error)
    with pytest.raises(StorageUnavailableError):
        world.fail_unclaimed(CAPTURE, observed("tok-3"), NOW, FAIL_PAYLOAD)


def test_get_capture_reads_the_attempt_token(world, fake):
    fake.answers["get_item"].append(
        {
            "Item": capture_item(
                "PROCESSING",
                attemptCount={"N": "2"},
                attemptToken={"S": "tok-2"},
                leaseExpiresAt={"N": "1000"},
            )
        }
    )
    state = world.get_capture(CAPTURE)
    assert state.attempt_token == "tok-2" and state.attempt_count == 2


def test_get_capture_without_a_claim_has_no_token(world, fake):
    fake.answers["get_item"].append({"Item": capture_item("PENDING")})
    assert world.get_capture(CAPTURE).attempt_token is None


def test_finish_condition_failure_means_ownership_lost(world, fake):
    fake.answers["update_item"].append(client_error("ConditionalCheckFailedException"))
    with pytest.raises(OwnershipLostError):
        world.finish_capture(
            CAPTURE, "tok", "FAILED", NOW, {"code": "X", "message": "m"}
        )


@pytest.mark.parametrize(
    "error",
    [client_error("InternalServerError"), EndpointConnectionError(endpoint_url="x")],
)
def test_finish_other_failure_is_unavailable(world, fake, error):
    fake.answers["update_item"].append(error)
    with pytest.raises(StorageUnavailableError):
        world.finish_capture(
            CAPTURE, "tok", "FAILED", NOW, {"code": "X", "message": "m"}
        )


# --- territories -------------------------------------------------------------------------------


def test_load_territories_scans_all_pages_and_decodes_geometry(world, fake):
    fake.answers["scan"].append(
        {
            "Items": [territory_item("alice", box(135.1, 34.6, 135.2, 34.7))],
            "LastEvaluatedKey": {"PK": {"S": "x"}},
        }
    )
    fake.answers["scan"].append({"Items": [territory_item("bob")]})
    loaded = world.load_territories()
    assert set(loaded) == {"alice", "bob"}
    assert loaded["alice"].geometry.area == pytest.approx(0.01)
    assert loaded["alice"].version == 2 and loaded["alice"].color_index == 3
    assert loaded["bob"].geometry.is_empty
    first, second = fake.calls[0][1], fake.calls[1][1]
    assert first["ConsistentRead"] is True
    assert "begins_with(PK, :prefix)" in first["FilterExpression"]
    assert "ExclusiveStartKey" not in first and second["ExclusiveStartKey"] == {
        "PK": {"S": "x"}
    }


def test_load_territories_unreadable_item_is_unavailable(world, fake):
    item = territory_item()
    del item["version"]
    fake.answers["scan"].append({"Items": [item]})
    with pytest.raises(StorageUnavailableError):
        world.load_territories()


def test_load_territories_corrupt_geometry_is_unavailable(world, fake):
    fake.answers["scan"].append(
        {
            "Items": [
                territory_item(geometry=None, geometry_extra=None)
                | {"geometry": {"B": b"not gzip"}}
            ]
        }
    )
    with pytest.raises(StorageUnavailableError):
        world.load_territories()


def test_load_territories_aws_failure_is_unavailable(world, fake):
    fake.answers["scan"].append(client_error("AccessDeniedException"))
    with pytest.raises(StorageUnavailableError):
        world.load_territories()


# --- commit ---------------------------------------------------------------------------------------


def write(owner, geometry, expected, area=100.0):
    return TerritoryWrite(owner, f"pub-{owner}", 5, geometry, area, expected)


def commit(world, writes):
    world.commit_capture(
        CAPTURE, "tok", NOW, writes, {"capturedAreaM2": 1.5, "totalOwnedAreaM2": 2.5}
    )


def test_commit_is_one_transaction_with_the_capture_last(world, fake):
    fake.answers["transact_write_items"].append({})
    shape = box(135.1, 34.6, 135.2, 34.7)
    commit(
        world,
        [write("alice", shape, None), write("bob", box(135.3, 34.8, 135.4, 34.9), 4)],
    )
    assert len(fake.calls) == 1
    items = fake.calls[0][1]["TransactItems"]
    assert len(items) == 3
    assert all(list(item) == ["Update"] for item in items)

    created, updated, capture = (item["Update"] for item in items)
    assert created["Key"]["PK"] == {"S": "TERRITORY#alice"}
    assert created["ConditionExpression"] == "attribute_not_exists(PK)"
    assert created["ExpressionAttributeValues"][":newVersion"] == {"N": "1"}
    assert updated["ConditionExpression"] == "#v = :expected"
    assert updated["ExpressionAttributeValues"][":expected"] == {"N": "4"}
    assert updated["ExpressionAttributeValues"][":newVersion"] == {"N": "5"}
    assert capture["Key"]["PK"] == {"S": f"CAPTURE#{CAPTURE}"}
    assert (
        capture["ConditionExpression"] == "#s = :processing AND attemptToken = :token"
    )
    assert capture["ExpressionAttributeValues"][":token"] == {"S": "tok"}
    assert capture["ExpressionAttributeValues"][":result"]["M"]["capturedAreaM2"] == {
        "N": "1.5"
    }
    assert "REMOVE leaseExpiresAt" in capture["UpdateExpression"]
    stored = decode_geometry(created["ExpressionAttributeValues"][":geometry"]["B"])
    assert stored.equals_exact(shape, 1e-9)
    values = created["ExpressionAttributeValues"]
    assert float(values[":minLon"]["N"]) == pytest.approx(135.1)
    assert float(values[":maxLat"]["N"]) == pytest.approx(34.7)
    assert not has_set_or_binary(capture["ExpressionAttributeValues"][":result"])


def test_commit_territory_without_land_removes_the_geometry(world, fake):
    fake.answers["transact_write_items"].append({})
    commit(world, [write("bob", None, 4, area=0.0)])
    update = fake.calls[0][1]["TransactItems"][0]["Update"]
    assert (
        "REMOVE geometry, minLon, minLat, maxLon, maxLat" in update["UpdateExpression"]
    )
    assert ":geometry" not in update["ExpressionAttributeValues"]
    assert update["ExpressionAttributeValues"][":area"] == {"N": "0"}


def cancelled(*codes):
    return client_error(
        "TransactionCanceledException",
        CancellationReasons=[{"Code": code} for code in codes],
    )


def test_commit_capture_condition_failed_means_ownership_lost(world, fake):
    fake.answers["transact_write_items"].append(
        cancelled("None", "ConditionalCheckFailed")
    )
    with pytest.raises(OwnershipLostError):
        commit(world, [write("alice", Polygon([(0, 0), (1, 0), (1, 1)]), None)])


def test_commit_territory_condition_failed_means_conflict(world, fake):
    fake.answers["transact_write_items"].append(
        cancelled("ConditionalCheckFailed", "None")
    )
    with pytest.raises(TerritoryConflictError):
        commit(world, [write("alice", box(0, 0, 1, 1), 1)])


@pytest.mark.parametrize(
    "error",
    [
        cancelled("TransactionConflict", "None"),
        cancelled("ThrottlingError", "None"),
        cancelled("None"),  # the wrong number of reasons
        client_error("TransactionCanceledException"),  # no reasons at all
        client_error("ProvisionedThroughputExceededException"),
        EndpointConnectionError(endpoint_url="x"),
    ],
)
def test_commit_other_failures_are_unavailable(world, fake, error):
    fake.answers["transact_write_items"].append(error)
    with pytest.raises(StorageUnavailableError):
        commit(world, [write("alice", box(0, 0, 1, 1), 1)])


# --- DynamoDB reserved words ---------------------------------------------------------
# A reserved word used as an attribute name without an alias is refused by DynamoDB
# ("Attribute name is a reserved keyword"). A fake client cannot notice that, so this
# test checks every expression the store sends against the AWS list of reserved words.

RESERVED = {
    line.strip()
    for line in (Path(__file__).parent / "dynamodb_reserved_words.txt")
    .read_text(encoding="utf-8")
    .splitlines()
    if line.strip() and not line.startswith("#")
}
SYNTAX = {"SET", "REMOVE", "ADD", "DELETE", "AND", "OR", "NOT", "IN", "BETWEEN"}
EXPRESSIONS = ("UpdateExpression", "ConditionExpression", "FilterExpression")


def bare_attribute_names(expression: str) -> set[str]:
    """Names written directly in an expression (no #alias, no :value, no function)."""
    found = set()
    for match in re.finditer(
        r"(?<![#:\w])([A-Za-z_][A-Za-z0-9_]*)(?!\w)(\s*\()?", expression
    ):
        name, is_function = match.group(1), match.group(2)
        if not is_function and name.upper() not in SYNTAX:
            found.add(name)
    return found


def reserved_hits(expression: str) -> set[str]:
    return {
        name for name in bare_attribute_names(expression) if name.upper() in RESERVED
    }


def all_expressions(calls):
    for _, arguments in calls:
        for name in EXPRESSIONS:
            if name in arguments:
                yield arguments[name]
        for action in arguments.get("TransactItems", []):
            for body in action.values():
                for name in EXPRESSIONS:
                    if name in body:
                        yield body[name]


def test_no_expression_uses_a_reserved_word_as_a_bare_attribute_name(world, fake):
    answers = fake.answers
    answers["update_item"] += [
        {"Attributes": capture_item("PROCESSING", attemptCount={"N": "1"})},
        {},
        {},
        {},
        {},
        {},
    ]
    answers["scan"].append({"Items": []})
    answers["transact_write_items"].append({})
    world.claim_capture(CAPTURE, NOW, 120)
    for status, payload in (
        ("REJECTED", {"code": "X", "message": "m"}),
        ("FAILED", {"code": "X", "message": "m"}),
        ("SUCCEEDED", {"capturedAreaM2": 1}),
    ):
        world.finish_capture(CAPTURE, "tok", status, NOW, payload)
    world.fail_unclaimed(CAPTURE, observed("tok"), NOW, {"code": "X", "message": "m"})
    world.fail_unclaimed(CAPTURE, observed(None), NOW, {"code": "X", "message": "m"})
    world.load_territories()
    commit(
        world,
        [write("alice", box(0, 0, 1, 1), None), write("bob", None, 3, area=0.0)],
    )
    expressions = list(all_expressions(fake.calls))
    assert len(expressions) >= 10
    for expression in expressions:
        assert not reserved_hits(expression), expression


def test_the_reserved_word_check_notices_a_mistake():
    assert reserved_hits("SET #s = :a, error = :b, updatedAt = :c") == {"error"}
    assert reserved_hits("SET #p = :a, updatedAt = :c REMOVE leaseExpiresAt") == set()
    assert reserved_hits("begins_with(PK, :p) AND SK = :sk") == set()
    assert reserved_hits("attribute_not_exists(PK) OR result = :r") == {"result"}
    assert {"ERROR", "RESULT", "STATUS"} <= RESERVED


# --- the actions in the transaction and the worker IAM policy ----------------------------------------

# TransactWriteItems has no IAM action of its own. DynamoDB checks the action of every
# item inside it: Update needs dynamodb:UpdateItem, Put needs dynamodb:PutItem, Delete needs
# dynamodb:DeleteItem and ConditionCheck needs dynamodb:ConditionCheckItem. The WorkerFunction
# policy in infrastructure/template.yaml grants only dynamodb:GetItem, UpdateItem and Scan.
# moto does not enforce IAM, so this test is the reminder.


def commit_shapes():
    """The kinds of transaction commit_capture builds, from one write to the largest."""
    land = box(135.1, 34.6, 135.2, 34.7)
    many = [
        write(f"owner{number}", land, number if number % 2 else None)
        for number in range(storage.MAX_TRANSACTION_ACTIONS - 1)
    ]
    return {
        "a new territory": [write("alice", land, None)],
        "an existing territory": [write("alice", land, 4)],
        "a territory that lost all its land": [write("bob", None, 4, area=0.0)],
        "a new and a shrunk territory": [
            write("alice", land, None),
            write("bob", None, 4, area=0.0),
        ],
        "the most writes one transaction may hold": many,
    }


@pytest.mark.parametrize("shape", list(commit_shapes()))
def test_commit_capture_sends_only_update_actions(world, fake, shape):
    fake.answers["transact_write_items"].append({})
    commit(world, commit_shapes()[shape])
    items = fake.calls[0][1]["TransactItems"]
    kinds = {kind for item in items for kind in item}
    assert kinds == {"Update"}, (
        f"commit_capture now sends {sorted(kinds)} for {shape}. "
        "TransactWriteItems has no IAM action of its own: DynamoDB checks each item "
        "(Put: dynamodb:PutItem, Delete: dynamodb:DeleteItem, "
        "ConditionCheck: dynamodb:ConditionCheckItem). "
        "The WorkerFunction policy in infrastructure/template.yaml only grants "
        "dynamodb:GetItem, UpdateItem and Scan. Review that policy, "
        "then update this test."
    )
