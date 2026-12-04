"""Stands in for the Lambda "SQS event source mapping" with batch size 1.

What it copies from AWS:
- It reads ONE message and calls the worker with an SQS event of one record.
- If the worker returns normally, the message is deleted.
- If the worker raises, the message is NOT deleted. SQS then hides it for the
  visibility timeout (360 s) and delivers it again. Here the message is visible at
  once (VisibilityTimeout=0 on the read) and the test clock is moved forward by the
  visibility timeout instead, so the worker's lease (120 s) has run out when the
  message comes back, as it does in AWS.
- After maxReceiveCount reads, SQS moves the message to the dead-letter queue.
  That part is done by moto.

What it does not copy: real waiting, Lambda concurrency and scaling, long polling,
or the 60 s function timeout.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .aws import REGION, VISIBILITY_TIMEOUT_S, Aws
from .clock import FakeClock


@dataclass(frozen=True)
class Delivery:
    message_id: str
    receive_count: int
    error: str | None  # the exception class name, or None when the worker returned
    deleted: bool


class SqsToLambda:
    def __init__(
        self,
        aws: Aws,
        invoke: Callable[[dict], object],
        clock: FakeClock,
        visibility_timeout_s: int = VISIBILITY_TIMEOUT_S,
    ) -> None:
        self._aws = aws
        self._invoke = invoke
        self._clock = clock
        self._visibility = visibility_timeout_s

    def poll(self) -> Delivery | None:
        """Deliver one message. None when the queue has nothing to deliver."""
        got = self._aws.sqs.receive_message(
            QueueUrl=self._aws.queue_url,
            MaxNumberOfMessages=1,
            VisibilityTimeout=0,
            MessageSystemAttributeNames=["All"],
        )
        messages = got.get("Messages", [])
        if not messages:
            return None
        message = messages[0]
        attributes = message.get("Attributes", {})
        record = {
            "messageId": message["MessageId"],
            "receiptHandle": message["ReceiptHandle"],
            "body": message["Body"],
            "attributes": attributes,
            "messageAttributes": {},
            "md5OfBody": message["MD5OfBody"],
            "eventSource": "aws:sqs",
            "awsRegion": REGION,
        }
        receive_count = int(attributes.get("ApproximateReceiveCount", "0"))
        try:
            self._invoke({"Records": [record]})
        except Exception as error:  # noqa: BLE001 - any failure keeps the message
            self._clock.advance(self._visibility)
            return Delivery(
                message["MessageId"], receive_count, type(error).__name__, False
            )
        self._aws.sqs.delete_message(
            QueueUrl=self._aws.queue_url, ReceiptHandle=message["ReceiptHandle"]
        )
        return Delivery(message["MessageId"], receive_count, None, True)

    def drain(self, limit: int = 20) -> list[Delivery]:
        """Deliver messages until the queue is empty (at most `limit` deliveries)."""
        deliveries: list[Delivery] = []
        while len(deliveries) < limit:
            delivery = self.poll()
            if delivery is None:
                break
            deliveries.append(delivery)
        return deliveries
