# Template review: `infrastructure/template.yaml` against the API and worker code

Status of 2026-12-04, requested by the technical lead as the last check before
integration. **No shared file was changed and nothing was merged or deployed.**

- Template reviewed: `feature/api-health-check` at `0793d36` (pushed 2026-12-04 11:29 JST).
- Backend code: `feature/backend-api` at `92963e1`.
- Method: reading the template and the code; `sam validate --lint` and `sam build`
  (SAM CLI 1.174.1, Linux, Python 3.13) on a scratch merge of the two branches;
  translating the template with SAM to read the generated roles and event source
  mapping; the test suites; one probe of the API against a FIFO queue on moto.
- Not checked: anything that needs real AWS (see section 6).

## 1. Result in short

1. **`infrastructure/template.yaml` at `0793d36` is byte-for-byte the same as at
   `44ffa14`** (172 lines). The commit is named "add complete SAM infrastructure", but
   it adds no `WorkerFunction`, no FIFO queue, no dead-letter queue, no event source
   mapping, and no routes for `/territories` and `/players/me`. Of the five things
   asked for: the API `CodeUri`, handler, environment variables and the table match.
   The FIFO queue, the DLQ, the worker (`CodeUri` and handler) and the event source
   mapping **do not exist yet**, and the API role lacks `Scan`.
2. **The commit also adds 26 files under `backend/api/` that are older copies of
   the API code** (no territory endpoints, no FIFO sending). They conflict with
   `feature/backend-api` (26 add/add conflicts). Worse, they do not work with a FIFO
   queue (section 2).
3. **`docs/TEMPLATE_PROPOSAL.md` still applies cleanly** to the template as it is, and
   closes every gap above. With it, on a scratch merge that takes the
   `feature/backend-api` versions of the API files: `sam validate --lint` passes,
   `sam build` passes, both handlers import from the built packages, and all
   suites pass (API 283, worker 230, integration 55, the lead's `test_handler.py` 1).
4. Two small, optional additions are suggested (section 4).

## 2. What `0793d36` changes

It changes 27 files: 26 new files under `backend/api/`, and `test_handler.py`, which
now sends a real health event (this fixes the problem reported as M1 in
`docs/INTEGRATION_READINESS.md`).
`infrastructure/template.yaml` and `backend/worker/` are not touched.

The API files are an older version of mine. The difference that matters:

| | `0793d36` (lead) | `feature/backend-api` |
|---|---|---|
| `sqs_queue.py` | sends no `MessageGroupId`, no `MessageDeduplicationId` | adds both when the queue URL ends in `.fifo` |
| `GET /territories`, `GET /players/me` | not in the code | implemented |
| `territory_api.py`, `territory_repository.py` | missing | present |

Probe on moto with a FIFO queue, same request, `POST /api/v1/captures`:

| API code | Answer | Messages in the queue |
|---|---|---|
| from `0793d36` | **503** `INTERNAL_ERROR` (SQS refuses a FIFO message without a group id) | 0 |
| from `feature/backend-api` | 202 `PENDING` | 1 |

So the FIFO queue of the proposal needs the API code of `feature/backend-api`. When the
branches are merged, take my versions of the 26 files (or remove them from the
infrastructure commit). Only `handler.py` and `test_handler.py` of the lead's
branch are needed; they merge without a conflict.

## 3. Item by item

Lines refer to the template at `0793d36`.

| # | Item | Template now | What the code needs | Result |
|---|---|---|---|---|
| 1 | API `CodeUri` and handler | `../backend/api/`, `handler.lambda_handler` (lines 94-95) | `backend/api/handler.py` calls `capture_lambda` | OK. Imports from the built package. |
| 2 | Worker `CodeUri` and handler | none | `../backend/worker/`, `handler.lambda_handler` | **Missing.** In the proposal. Imports from the built package. |
| 3 | Queue | standard queue, default visibility 30 s (lines 57-61) | FIFO, one group, visibility 360 s | **Mismatch.** |
| 4 | DLQ | none | FIFO DLQ, `maxReceiveCount` 5 | **Missing.** |
| 5 | Event source mapping | none | batch size 1 on the FIFO queue | **Missing.** |
| 6 | API environment | `CAPTURE_QUEUE_URL: !Ref CaptureQueue`, `CAPTURES_TABLE_NAME: !Ref CapturesTable` (96-99) | the same two names (`REQUIRED_ENV`) | OK. `Ref` of a queue is its URL, of a table its name. |
| 7 | Worker environment | none | `CAPTURES_TABLE_NAME` only (the other settings are defaults in `config.py`) | **Missing.** In the proposal. |
| 8 | Table | `PK` and `SK` strings, on demand, SSE on (40-55) | the same keys; no index, no TTL used | OK. `DATA_MODEL.md` mentions GSIs and a spatial index as ideas; no code uses them. |
| 9 | API permissions | `GetItem`, `PutItem`, `UpdateItem`, `sqs:SendMessage` (100-111) | also `Scan` (`GET /territories`) | **Mismatch.** `Scan` is missing. |
| 10 | Worker permissions | none | `GetItem`, `UpdateItem`, `Scan`. The transaction uses only `Update` actions, so `UpdateItem` covers it. | **Missing.** In the proposal. |
| 11 | HTTP routes | health, ready, `POST /captures`, `GET /captures/{captureId}` (113-151) | also `GET /players/me` and `GET /territories` | **Mismatch.** API Gateway answers a route that is not defined with its own 404, and the Lambda is never called. The map needs `/territories`. |
| 12 | Runtime, memory, architecture | `python3.13`; 10 s and 256 MB for all functions; no `Architectures` | worker 60 s and 1024 MB; x86_64 wheels | API OK. Worker settings are in the proposal. Keep `Architectures` unset (the pinned wheels are x86_64). |

Where a row says "in the proposal", the lines are in `docs/TEMPLATE_PROPOSAL.md`.

## 4. Suggested fixes (not applied)

1. **Take the API code from `feature/backend-api`** (section 2).
2. **Apply the diff in `docs/TEMPLATE_PROPOSAL.md`** to `infrastructure/template.yaml`.
   It adds: the FIFO queue (`.fifo` name, deduplication off, visibility 360, redrive
   to the DLQ after 5), the FIFO DLQ (14 days), an alarm on "DLQ has a message",
   `Scan` for the API, the two routes, and `WorkerFunction` (60 s, 1024 MB, batch size 1).
3. **Optional, small.** A diff on top of the proposal, checked with
   `sam validate --lint` (it is at the end of this file):
   - an output `CaptureDeadLetterQueueUrl`, because the manual DLQ procedure needs the URL;
   - a parameter `EnablePasswordAuthForSmokeTest` (default `false`) that adds
     `ALLOW_USER_PASSWORD_AUTH` to the app client **in a test stack only**. Today the
     client allows only SRP and refresh, so the smoke test (`docs/SMOKE_TEST.md`) has
     no simple way to get a token. The alternative is to copy a token from the app
     after logging in.
4. **If a stack was already deployed from the old template:** the queue type cannot
   be changed in place (`FifoQueue` needs a replacement, and CloudFormation cannot
   replace a queue that has a fixed `QueueName`). Delete that stack and create it again.

## 5. Checked with the proposal applied

- `sam validate --lint`: valid. `sam build`: succeeded in 6 s.
- Built packages: API 32 MB, worker 127 MB unzipped (limit 250 MB). In both, `import handler`
  works and `lambda_handler` exists. The worker's shapely, pyproj and numpy wheels are
  `cp313 manylinux_2_28 x86_64`.
- SAM's translation of the template:
  - API role: `GetItem`, `PutItem`, `UpdateItem`, `Scan` on the table; `SendMessage` on the queue.
  - Worker role: `GetItem`, `UpdateItem`, `Scan` on the table, plus two managed policies:
    `AWSLambdaBasicExecutionRole` and `AWSLambdaSQSQueueExecutionRole`. The second one is
    what SAM adds for an SQS event. It allows receiving and deleting messages on **all**
    queues of the account, not only this one. That is fine for this project; it can be
    narrowed later.
  - Event source mapping: batch size 1, the FIFO queue, the worker. Nothing else is set.
    No batch response type is needed with batch size 1. AWS documents that Lambda runs
    one invocation per active message group, so one group means one at a time.

## 6. Notes and what is not checked

- Both packages contain `tests/`, `scripts/` and other development files, and a bundled
  `boto3`. Harmless; the sizes above are well inside the limits.
- The alarm has no notification target. It is visible in the CloudWatch console only.
- Deleting the stack deletes the table (no deletion policy). Acceptable for this course project.
- CORS allows one origin (`FrontendOrigin`, default `http://localhost:5173`). It must be
  set to the real frontend address when the app is not served from that address.
- The app polls a capture for 2 minutes (`docs/API_CONTRACT.md`). A failing capture
  stays `PENDING` or `PROCESSING` for about 18 to 30 minutes (M3 in
  `docs/INTEGRATION_READINESS.md`), so the app will give up before the server does.
- Needs real AWS and was not checked: IAM evaluation, whether Lambda accepts the
  event source mapping (AWS documents that the queue's visibility timeout must be at
  least the function timeout; the proposal uses 360 s against 60 s), real
  durations and memory (`REPORT` lines), Windows `sam build`, account concurrency limits.

## Appendix: optional additions (diff on top of the proposal)

```diff
--- template.yaml (proposal)
+++ template.yaml (proposal + optional extras)
@@ -8,6 +8,17 @@
     Default: http://localhost:5173
     Description: Allowed browser frontend origin
 
+  EnablePasswordAuthForSmokeTest:
+    Type: String
+    AllowedValues:
+      - "false"
+      - "true"
+    Default: "false"
+    Description: Test stacks only. Adds the USER_PASSWORD_AUTH flow so the smoke test can get a token without the app.
+
+Conditions:
+  PasswordAuthForSmokeTest: !Equals [!Ref EnablePasswordAuthForSmokeTest, "true"]
+
 Globals:
   Function:
     Runtime: python3.13
@@ -32,9 +43,13 @@
       ClientName: ConquestRunnerWeb
       GenerateSecret: false
       PreventUserExistenceErrors: ENABLED
-      ExplicitAuthFlows:
-        - ALLOW_USER_SRP_AUTH
-        - ALLOW_REFRESH_TOKEN_AUTH
+      ExplicitAuthFlows: !If
+        - PasswordAuthForSmokeTest
+        - - ALLOW_USER_SRP_AUTH
+          - ALLOW_REFRESH_TOKEN_AUTH
+          - ALLOW_USER_PASSWORD_AUTH
+        - - ALLOW_USER_SRP_AUTH
+          - ALLOW_REFRESH_TOKEN_AUTH
 
   # Capture storage
   CapturesTable:
@@ -249,3 +264,7 @@
   CaptureQueueUrl:
     Description: SQS capture queue URL
     Value: !Ref CaptureQueue
+
+  CaptureDeadLetterQueueUrl:
+    Description: SQS dead-letter queue URL (manual procedure)
+    Value: !Ref CaptureDeadLetterQueue
```
