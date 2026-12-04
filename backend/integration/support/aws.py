"""The AWS pieces the two Lambdas share, created inside moto.

The queue and table settings repeat docs/TEMPLATE_PROPOSAL.md (FIFO queue, FIFO
dead-letter queue, visibility timeout 360, maxReceiveCount 5, 1 MiB messages, one
table with PK and SK). If the lead's final template differs, change the constants
here and the tests show what depends on them.

moto is an approximation of AWS. It is more lenient than DynamoDB itself (for
example, it accepted a reserved word that DynamoDB Local refused), so these tests
prove the flow and the contract between the two Lambdas, not IAM, packaging or
timing on real AWS.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.types import TypeDeserializer

REGION = "ap-northeast-1"
TABLE_NAME = "conquest-integration-captures"
QUEUE_NAME = "conquest-integration-captures.fifo"
DLQ_NAME = "conquest-integration-captures-dlq.fifo"
VISIBILITY_TIMEOUT_S = 360
MAX_RECEIVE_COUNT = 5
MAX_MESSAGE_BYTES = 1_048_576

_deserializer = TypeDeserializer()


def plain(value: Any) -> Any:
    """DynamoDB numbers come back as Decimal. Tests compare plain int and float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {name: plain(inner) for name, inner in value.items()}
    if isinstance(value, list):
        return [plain(inner) for inner in value]
    return value


@dataclass
class Aws:
    dynamodb: Any
    sqs: Any
    table_name: str
    queue_url: str
    dlq_url: str

    @classmethod
    def create(cls) -> Aws:
        dynamodb = boto3.client("dynamodb", region_name=REGION)
        dynamodb.create_table(
            TableName=TABLE_NAME,
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        sqs = boto3.client("sqs", region_name=REGION)
        dlq_url = sqs.create_queue(
            QueueName=DLQ_NAME, Attributes={"FifoQueue": "true"}
        )["QueueUrl"]
        dlq_arn = sqs.get_queue_attributes(
            QueueUrl=dlq_url, AttributeNames=["QueueArn"]
        )["Attributes"]["QueueArn"]
        queue_url = sqs.create_queue(
            QueueName=QUEUE_NAME,
            Attributes={
                "FifoQueue": "true",
                "VisibilityTimeout": str(VISIBILITY_TIMEOUT_S),
                "MaximumMessageSize": str(MAX_MESSAGE_BYTES),
                "RedrivePolicy": json.dumps(
                    {
                        "deadLetterTargetArn": dlq_arn,
                        "maxReceiveCount": str(MAX_RECEIVE_COUNT),
                    }
                ),
            },
        )["QueueUrl"]
        return cls(dynamodb, sqs, TABLE_NAME, queue_url, dlq_url)

    # -- helpers for the tests -------------------------------------------------

    def item(self, pk: str, sk: str) -> dict | None:
        """One DynamoDB item as plain Python values, or None."""
        response = self.dynamodb.get_item(
            TableName=self.table_name,
            Key={"PK": {"S": pk}, "SK": {"S": sk}},
            ConsistentRead=True,
        )
        raw = response.get("Item")
        if raw is None:
            return None
        return {
            name: plain(_deserializer.deserialize(value)) for name, value in raw.items()
        }

    def capture(self, capture_id: str) -> dict | None:
        return self.item(f"CAPTURE#{capture_id}", "META")

    def territory(self, owner_id: str) -> dict | None:
        return self.item(f"TERRITORY#{owner_id}", "STATE")

    def item_count(self) -> int:
        return self.dynamodb.scan(TableName=self.table_name, Select="COUNT")["Count"]

    def counts(self, queue_url: str) -> tuple[int, int]:
        """(waiting, in flight) messages of a queue."""
        attributes = self.sqs.get_queue_attributes(
            QueueUrl=queue_url,
            AttributeNames=[
                "ApproximateNumberOfMessages",
                "ApproximateNumberOfMessagesNotVisible",
            ],
        )["Attributes"]
        return (
            int(attributes["ApproximateNumberOfMessages"]),
            int(attributes["ApproximateNumberOfMessagesNotVisible"]),
        )

    def peek(self, queue_url: str) -> list[dict]:
        """Up to 10 messages of a queue, with their system attributes.

        Reading counts as one delivery in SQS (ApproximateReceiveCount goes up by
        one), and the messages stay in the queue (visibility 0).
        """
        got = self.sqs.receive_message(
            QueueUrl=queue_url,
            MaxNumberOfMessages=10,
            VisibilityTimeout=0,
            MessageSystemAttributeNames=["All"],
        )
        return got.get("Messages", [])
