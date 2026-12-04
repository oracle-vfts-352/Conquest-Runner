# Integration readiness: API, worker, DynamoDB

Status of 2026-12-04. Everything here was checked **on moto (a fake AWS) and by
reading the code**. Nothing was deployed and nothing ran on real AWS. The technical
lead's consolidated SAM template was not available yet; the template side is checked
against `docs/TEMPLATE_PROPOSAL.md` and the lead's `feature/api-health-check`
(`44ffa14`).

The tests are in `backend/integration/` (see its README). No shared architecture was
changed and no endpoint was added.

## 1. What was checked and matches

| Item | Result |
|---|---|
| SQS message body (`schemaVersion`, `captureId`, `playerId`, `route.encoding`, `route.data`) | The worker's `parse_message` accepts what the API sends (test). |
| Capture ID format `capture_` + 32 hex characters | Same pattern on both sides. |
| FIFO attributes | Group `world`; deduplication id = capture id (test). |
| Message size | API limit 1,048,576 bytes for the whole body equals the queue's `MaximumMessageSize`. |
| Capture item | `PK CAPTURE#<id>`, `SK META`. Attribute names are pinned in `support/schema.py`. |
| Territory item | `PK TERRITORY#<ownerId>`, `SK STATE`. Written by the worker, read by the API (test). |
| Statuses | `RECEIVED` (hidden), `PENDING`, `PROCESSING`, `SUCCEEDED`, `REJECTED`, `FAILED`: the same six words on both sides. |
| Status order | The API's update to `PENDING` is conditional on `RECEIVED`, so a fast worker's `SUCCEEDED` is not overwritten (test). |
| Player id | The API takes it only from the verified JWT claim. The worker refuses a message whose player differs from the capture record (test). |
| Error codes | Every code the worker can write is in the table of `docs/API_CONTRACT.md` section 6.2 (test). |
| Environment variables | API: `CAPTURE_QUEUE_URL`, `CAPTURES_TABLE_NAME`. Worker: `CAPTURES_TABLE_NAME`. Both are in the template. |
| IAM actions the code uses | API: `GetItem`, `PutItem`, `UpdateItem`, `Scan`, `sqs:SendMessage`. Worker: `GetItem`, `UpdateItem`, `Scan` (plus the SQS actions that the SAM event source adds). `TransactWriteItems` needs no action of its own: it uses the permissions of each write, and the worker's writes are all `UpdateItem`. This matches the proposal. |
| Retry signal | The worker raises to keep a message. This works with or without "report batch item failures" because the batch size is 1. |
| Timing rule | Worker timeout 60 s < lease 120 s <= visibility timeout 360 s. The tests show why the lease must be over when the message returns (`test_the_lease_must_be_over_...`). |
| The six cases the lead listed | Covered by `backend/integration/tests` (README has the table). |

## 2. Mismatches and gaps found

**M1. After the two branches are merged, the lead's `backend/api/test_handler.py`
fails.** The lead's `handler.py` (on `feature/api-health-check`) passes the event to
`capture_lambda.lambda_handler`, which lives only on `feature/backend-api`. The two
branches merge without a conflict, but the test calls `handler.lambda_handler({}, None)`
with an empty event and expects `200` and `{"status": "healthy"}`. The handler now
answers `500` (no configuration) for an empty event. API Gateway never sends an empty
event; with a real health event (`rawPath` `/api/v1/health`, method `GET`) the
handler answers 200. Also, `feature/api-health-check` alone cannot run, because it
imports a module that is not on that branch. This is the lead's file, so it is not
changed. A test with a real event would be:

```python
event = {"rawPath": "/api/v1/health", "requestContext": {"http": {"method": "GET"}}}
response = handler.lambda_handler(event, None)
```

Update 2026-12-04: the lead's commit `0793d36` already changes `test_handler.py` to a
real health event, and it passes on the merged tree. The second part of M1 (the
import of `capture_lambda`) is settled by merging; see `docs/TEMPLATE_REVIEW.md` for
the other thing that commit brings.

**M2. A message that reaches the DLQ leaves the capture `PENDING` for good.** For a
temporary problem the worker marks a capture `FAILED` only after it has claimed it
three times. If it cannot read or claim the capture (DynamoDB down) or cannot read the message, no
attempt is counted, and after five deliveries SQS moves the message to the DLQ. Nothing
reads the DLQ. The player's app polls a `PENDING` capture forever. Pinned by
`test_when_dynamodb_is_down_the_message_ends_in_the_dlq`. This needs a decision;
see section 3.

**M3. One FIFO message group plus a 360 s visibility timeout means a stuck message
holds up everyone.** With the single group `world`, SQS does not deliver the next
message of the group while one is waiting to be retried (as described in the AWS
documentation; not testable on moto). A failing capture is retried every 360 s:

| Ending | Time until it is over |
|---|---|
| Claimed and failed three times, `FAILED` written on the 4th delivery | about 18 minutes (3 x 360 s) |
| Never claimed, moved to the DLQ after 5 deliveries | about 30 minutes |

During that time no other player's capture is processed, and the player whose
capture failed sees `PENDING` or `PROCESSING` for the same time. The 360 s follows
the AWS advice of 6 times the function timeout (60 s). If the real timings (the
`REPORT` lines of the deployed worker) show that one capture takes about 1 s, a shorter
timeout and visibility timeout would shorten both waits (keeping timeout < lease <=
visibility). This is the lead's decision.

**M4. Known limit: both Lambdas read the whole table.** The worker (every capture) and
`GET /api/v1/territories` use a Scan with a filter. A filter does not reduce what is
read: capture items are read too, and they are never deleted. The cost grows with
the number of captures, not only with the number of owners. Fine for a demo with
hundreds of captures; not for more. This was already marked "MVP only" in the code.

## 3. Decisions needed from the technical lead

1. **M2:** which of these? (a) A CloudWatch alarm on "DLQ has a message" in the
   template, plus a written manual step (read the message, mark the capture `FAILED`,
   delete it). (b) Later, a small Lambda that does (a) automatically. For the MVP, (a)
   is the smallest. Nothing was added.
2. **M3:** keep 60 s / 120 s / 360 s, or choose again after the first real `REPORT` values.
3. **M1:** how to change `test_handler.py` (suggestion above).
4. Open from before: how the smoke test gets a Cognito token (the app client allows
   only SRP and refresh flows).

## 4. What will be checked when the consolidated template arrives

- Names: `CAPTURES_TABLE_NAME`, `CAPTURE_QUEUE_URL` on the right functions; handler
  `handler.lambda_handler` for both, with `CodeUri` `../backend/api/` and
  `../backend/worker/`.
- Queue: FIFO, `ContentBasedDeduplication` off (the API sends its own id), visibility
  360, `MaximumMessageSize` 1048576, redrive `maxReceiveCount` 5 to a FIFO DLQ.
- Event source: batch size 1, the right queue, no `MaximumConcurrency` that conflicts
  with one message group.
- Worker: `Timeout` 60 and `MemorySize` 1024 set on the function (the `Globals` of
  10 s and 256 MB would otherwise apply); Python 3.13; **architecture left at the
  default `x86_64`**: the pinned wheels (shapely, pyproj, numpy) were checked for
  `manylinux_2_28` x86_64, and an `arm64` setting would need other wheels.
- IAM: the actions listed in section 1, scoped to the table and queue ARNs.
- Outputs the smoke test needs (API URL).

## 5. Reproduce

```
cd backend/integration
python -m pytest
```

Local checks of this report: API 283, worker 230 and integration 55 tests pass on
`feature/backend-api` merged with `feature/api-health-check` (the lead's
`test_handler.py` excepted, M1). Nine deliberate breakages of the production code
(for example a claim that ignores the lease, or a queue that does not use the capture
id for deduplication) were each caught by at least one integration test.
