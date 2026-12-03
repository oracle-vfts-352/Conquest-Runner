# Worker and DynamoDB Design Proposal (MVP)

Status: **proposal; decisions of 2026-12-02 recorded in section 7; worker not finished.**
Author: Sein Min Htet (BE: API layer, proposed worker owner)
Date: 2026-12-02 (updated 2026-12-03: sections 7.2, 7.3 and 9)
Reviews: `Decisions.md` (MVP Game Rules & Capture Worker Decisions, 2026-12-02)

This document raises technical concerns and proposes options. It does **not** change any game rule. Every item marked **DECISION** needs the coordinator's answer before implementation.

## 1. Problem

Two players can submit overlapping captures at nearly the same time. DynamoDB has no geometry queries, no range locks, and `TransactWriteItems` is limited to 100 actions and 4 MB per call. Wrapping every write in a transaction does not by itself make "latest accepted valid capture wins" deterministic, as `Decisions.md` section 5 already warns.

## 2. Proposed concurrency strategy: serialize captures

Process captures **one at a time**, in queue order.

- Use one **SQS FIFO queue** with a single `MessageGroupId` (for example `world`).
- Use `captureId` as `MessageDeduplicationId`.
- Worker Lambda: batch size 1.
- "Latest wins" then means "latest in FIFO order", which is deterministic.

Defence in depth: the DynamoDB write still uses conditional checks (section 4), so a bug or a duplicate delivery cannot corrupt ownership.

Trade-offs and limits (to be written in the docs):

- Throughput is one capture at a time. Acceptable for an MVP and demo.
- Later scaling: separate groups per region or cell. Captures that span cells would need extra design.
- A poison message blocks the group until it reaches the DLQ. Keep `maxReceiveCount` small and define the DLQ procedure.
- Rejected alternative: standard queue plus reserved concurrency 1. Throttling causes retries that consume `maxReceiveCount` and can send good messages to the DLQ.

Changes required (other owners' files, so **needs approval**):

- `infrastructure/template.yaml` (coordinator): FIFO queue name ending `.fifo`, DLQ also FIFO, visibility timeout, worker function, event source mapping.
- `backend/api/sqs_queue.py` (Sein): send `MessageGroupId` and `MessageDeduplicationId`.

**DECISION 1:** serialize through one FIFO group for the MVP?

## 3. Proposed DynamoDB data model

| Item | Key | Main attributes |
|---|---|---|
| Territory (one per player) | `PK = TERRITORY#<playerId>` | `geometry` (compressed WKB or GeoJSON of MultiPolygon, WGS84), `areaM2`, `bbox`, `version` |
| Capture (exists) | `PK = CAPTURE#<captureId>` | status, `attemptToken`, `leaseExpiresAt`, `attemptCount`, `result` or `error` (Map only) |

- Score = `areaM2` of the player's territory item (current net area).
- Candidate victims are found by comparing bbox. MVP: Scan or Query of the (small) territory table; acceptable only while player count is small. Limitation documented.
- Geometry is stored in WGS84; boolean operations run in WGS84 with a fixed precision grid; area is computed after projecting to a local equal-area system.

### Capture commit (one `TransactWriteItems`)

1. Update captor territory (union), `version + 1`, new `areaM2`. Condition: `version` equals the value read.
2. Update every victim territory (difference), `version + 1`, new `areaM2`. Condition: `version` equals the value read.
3. Update capture item to `SUCCEEDED` with `result`. Condition: status is `PENDING` and `attemptToken` equals this worker's token.

Result:

- Ownership, scores and capture result commit **atomically**.
- A redelivered message fails condition 3 and is acknowledged after reading the stored result. The same capture cannot be applied twice.
- A stale worker (lost lease) fails condition 3.

Limits:

- At most 100 actions per transaction. If victims exceed about 90, the capture is rejected with a defined error code (**DECISION 2:** reject, or another policy?).
- Item size limit 400 KB. Cap vertex count and compress geometry. Over the cap: reject with a defined code.
- No hot-partition risk at MVP scale (keys are per player).

## 4. Other technical risks

1. **Area calculation.** Shapely does not project. Options: `pyproj` (larger package, native build) or a local equal-area formula for small polygons. **DECISION 3.**
2. **Slivers and validity.** Union and difference produce tiny slivers and can produce invalid geometry. Use a precision grid, drop pieces below a minimum area, and validate results. Submitted routes are rejected, not repaired (as in `Decisions.md`); only computed results get cleanup. **DECISION 4:** minimum sliver area and grid size.
3. **Packaging.** Shapely and numpy ship native code. Build wheels for the Lambda runtime (python3.13, x86_64 or arm64), for example `pip install --platform manylinux2014_<arch> --only-binary=:all:` or `sam build --use-container`. The worker needs its own function, requirements and `CodeUri` (coordinator's SAM file).
4. **Meaning of "latest".** Options: (a) commit order (FIFO order), (b) recording time. With retries or offline submission, (b) lets an older run overwrite a newer capture. Proposal: (a). **DECISION 5.**
5. **DLQ status.** With `MAX_ATTEMPTS < maxReceiveCount` (`WORKER_CONTRACT.md`), the worker marks `FAILED` on its final attempt, so no DLQ consumer is needed. A hard crash (timeout, out of memory) cannot be recorded this way; the message reaches the DLQ and needs the manual procedure. **DECISION 6.**
6. **Missing read API.** `Decisions.md` says the frontend refreshes territory and score from backend data, but `API_CONTRACT.md` has no endpoint for it. Proposal: `GET /api/v1/territories` and `GET /api/v1/players/me` (API layer, Sein). **DECISION 7:** response shape and whether geometry is returned in full.
7. **Rule alignment.** `Decisions.md` lists 200 m, 60 s, 4 samples, accuracy 50 m. The API's `request_validation.py` will be compared against these numbers and any differences reported. The final numbers need one shared definition in `API_CONTRACT.md`.
8. **Visibility timeout.** `T < L <= V` from `WORKER_CONTRACT.md` still applies; the worker timeout must be larger than the API Lambda's 10 s if geometry work needs it.

## 5. Open decisions summary

| # | Decision | Proposed default |
|---|---|---|
| 1 | Serialization strategy | One FIFO group |
| 2 | Policy when victims exceed transaction limit | Reject with error code |
| 3 | Area calculation method | Local equal-area, no pyproj (to confirm) |
| 4 | Sliver area and precision grid | To be set with tests |
| 5 | Meaning of "latest" | FIFO commit order |
| 6 | DLQ user-facing status | Worker marks FAILED on last attempt; DLQ manual |
| 7 | Territory and score read endpoints | `GET /territories`, `GET /players/me` |

## 6. Proposed plan (to 10 December 2026)

- 3 Dec: decisions above agreed.
- 3 to 5 Dec: pure geometry functions and tests (union, difference, area, validity, slivers).
- 5 to 7 Dec: repository, worker handler, in-memory fakes, idempotency and retry tests.
- 8 Dec: integration with API, infrastructure and frontend.
- 9 Dec: end-to-end test and buffer.

The schedule is tight. If time runs short, keep the single FIFO group and the one-item-per-player model and cut everything else.

## 7. Coordinator decisions of 2026-12-02 (recorded)

| # | Decision |
|---|---|
| 1 | One FIFO queue, one `MessageGroupId` (`world`), worker batch size 1. DynamoDB stays the idempotency authority. |
| 2 | Reject the whole capture if more than 90 other owners are affected (error code `TOO_MANY_AFFECTED_TERRITORIES`). No partial update. |
| 3 | Geometry and area in a metre-based projected CRS; stored geometry in WGS84. |
| 4 | Precision grid and sliver handling: tests first, then a recommendation (see 7.2). |
| 5 | "Latest" means FIFO processing order. |
| 6 | Retry exhaustion in the application gives `FAILED`. Hard crashes and DLQ messages need a documented manual procedure (see 7.3). |
| 7 | Add `GET /api/v1/territories` and `GET /api/v1/players/me` (GeoJSON, simplified if needed). |
| 8 | Accuracy must be present, finite and greater than 0, otherwise the submission is rejected. Samples with accuracy over 50 m are ignored. Distance and the other checks are recalculated on the remaining samples; if they fail, the whole capture is rejected. |
| 9 | Owner identity is not public (option B): return `isMine` and a stable colour index. No Cognito `sub` in public responses. |
| 10 | Loop closure: last valid sample within 50 m of the first valid sample; the polygon is closed automatically. More than 50 m: reject. (`GAME_RULES.md` says 30 m; the decision of 2026-12-02 is 50 m.) |
| 11 | FIFO queue and FIFO DLQ approved. The coordinator edits `infrastructure/template.yaml`. |
| 12 | MVP area: Kobe, Japan. Captures outside the supported bounds are rejected. |

### 7.1 Geometry facts measured while implementing

- Projection: JGD2011 / Japan Plane Rectangular CS V (EPSG:6673) differs from a geodesic area calculation by at most 0.014% over Kobe in the points checked; UTM 53N differs by about 0.08%. Proposed: EPSG:6673. **Please confirm** the CRS and the exact supported bounds. The bounds in the code (134.85 to 135.45 E, 34.50 to 35.05 N) are a PROVISIONAL rough box.
- Snapping results to a precision grid creates overlaps between owners along slanted edges. Worst overlap in 8 random runs of 150 captures: 12.6 m2 at 0.1 m, 1.1 m2 at 0.01 m, 0.09 m2 at 0.001 m, and 0 without snapping. Recommendation: **no snapping** (grid stays configurable, default 0). Pieces below a minimum area (PROVISIONAL 0.5 m2) are dropped, and every result is validated again. The sliver limit needs real GPS data before it is final.

### 7.2 Public colour index

The worker creates a random `publicId` when an owner's territory item is first written. The colour index (0 to 11) is a hash of that `publicId` modulo the palette size and is stored on the item, so it stays stable. Neither value is derived from the Cognito `sub`. Two players can share a colour; the frontend uses `isMine` to separate the player's own land.

### 7.3 Failure handling

- The worker marks a capture `FAILED` itself on its last allowed attempt (`MAX_ATTEMPTS < maxReceiveCount`).
- A hard crash (timeout, out of memory) leaves the capture `PROCESSING` with an expired lease (or `PENDING` if it was never claimed). SQS delivers the message again and the next attempt takes the capture over. Only when the message has been received `maxReceiveCount` times does it move to the DLQ, and then the capture can still be `PENDING` or `PROCESSING`, which a client would see as "still working" forever. That is the case that needs the manual procedure below.
- An alarm on the DLQ depth (`ApproximateNumberOfMessagesVisible` greater than 0) is recommended, so the problem is observable. (Not finished: the alarm belongs to `template.yaml`.)

**Manual DLQ procedure (not finished: written down, never run against real AWS):**

1. Read the DLQ message. Take only the `captureId` from the body. Never copy the route (`route.data`) into a ticket, chat or log: it holds GPS data.
2. Read the capture item (`PK = CAPTURE#<captureId>`, `SK = META`). If the status is already `SUCCEEDED`, `REJECTED` or `FAILED`, do nothing except delete the DLQ message.
3. Otherwise decide: if the cause was a temporary problem that is now fixed, redrive the message to the main queue (SQS "start DLQ redrive"). The worker takes over the capture again, because the lease has expired.
4. If the message can never succeed, mark the capture `FAILED` with one conditional update, then delete the DLQ message:
   - `UpdateExpression`: `SET #s = :failed, #e = :error, updatedAt = :now REMOVE leaseExpiresAt`
   - `ConditionExpression`: `#s IN (:pending, :processing)`
   - names: `#s` = `status`, `#e` = `error`
   - values: `:failed` = `FAILED`, `:pending` = `PENDING`, `:processing` = `PROCESSING`, `:error` = `{code: "CAPTURE_PROCESSING_FAILED", message: "The capture could not be processed."}`, `:now` = the time as `2026-12-03T01:00:00Z`.
   The condition keeps a worker result that arrived in the meantime. This is the same write the worker makes when it gives up (`finish_capture` in `backend/worker/storage.py`).
5. Check that `GET /api/v1/captures/<captureId>` now shows `FAILED` for the player.

## 8. IAM actions (least privilege)

`TransactWriteItems` is not an IAM action. A transaction needs the permission of each operation inside it (`dynamodb:UpdateItem`, `dynamodb:PutItem`, `dynamodb:DeleteItem`, `dynamodb:ConditionCheckItem`). The worker design uses only updates, so it does not need `PutItem` or `DeleteItem`.

Resource for all DynamoDB actions: the table ARN only (no index is used in this design).

| Function | Actions needed |
|---|---|
| API Lambda (existing) | `dynamodb:GetItem`, `dynamodb:PutItem`, `dynamodb:UpdateItem`; `sqs:SendMessage` on the FIFO queue |
| API Lambda (new reads) | add `dynamodb:Scan` (GET /territories) and use `dynamodb:GetItem` for GET /players/me |
| Worker Lambda | `dynamodb:GetItem`, `dynamodb:UpdateItem`, `dynamodb:Scan`; SQS: `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes` on the FIFO queue; CloudWatch Logs |

Notes: no `Scan` is needed if the implementation later queries by key. `ConditionCheckItem` is added only if a transaction checks an item it does not update. These lists are for review; the final lists must match the code at integration time.

## 9. Implementation status (2026-12-03)

Code on `feature/backend-api`, tested only with in-memory fakes and fake AWS clients. **Nothing has been run against real AWS or DynamoDB.**

| Area | Files | Status |
|---|---|---|
| Geometry and route validation | `territory.py`, `validation.py` | Implemented. CRS EPSG:6673 and the Kobe bounds are PROVISIONAL |
| Message reading | `messages.py` | Implemented: strict, size-capped gzip and base64, schema version 1 |
| Decision logic | `service.py`, `ports.py`, `config.py` | Implemented: claim, lease, attempt limit, stale-worker protection, result in one transaction |
| DynamoDB | `storage.py`, `geometry_codec.py` | Implemented. Request shapes checked by tests only. Territories are loaded with a Scan (MVP size only) |
| Lambda entry | `handler.py` | Implemented. Any temporary failure keeps the message (the invocation fails and SQS retries) |
| API reads | `backend/api/territory_api.py`, `territory_repository.py` | Implemented: `GET /territories`, `GET /players/me`. No simplification yet |

Test counts: 192 in `backend/worker`, 257 in `backend/api`.

**Stored territory item (one per owner):** `PK = TERRITORY#<ownerId>`, `SK = STATE`, `ownerId`, `publicId`, `colorIndex`, `areaM2`, `version`, `updatedAt`, `geometry` (gzip GeoJSON, removed when nothing is left), `minLon`, `minLat`, `maxLon`, `maxLat`. This differs from the fragment and H3 draft in `DATA_MODEL.md`. Recommendation: keep one item per owner for the MVP; revisit if the 400 KB item limit or the Scan becomes a problem. **Decision needed from the coordinator.**

**Flow of one message:** read the message, load the capture, stop if it is final, check the attempt limit, claim it with a lease, validate the route, load the territories, apply the capture, write all territory changes and the capture result in one transaction. A loop that gains no land finishes as `SUCCEEDED` with `capturedAreaM2: 0` (proposal, needs confirmation).

**Not finished:**
- Real DynamoDB test (for example DynamoDB Local) and a deployed smoke test.
- `sqs_queue.py` must send `MessageGroupId = world` and `MessageDeduplicationId = captureId` once the FIFO queue exists in `template.yaml`.
- Worker function, event source mapping, DLQ alarm and the two new API routes in `template.yaml` (coordinator).
- Replacing the Scan, geometry simplification and the response size cap values.
- `numpy` is only a transitive dependency of Shapely in `backend/worker/requirements.txt`; consider pinning it.
- `GAME_RULES.md` still says 30 m for loop closure; the code uses 50 m as decided.
