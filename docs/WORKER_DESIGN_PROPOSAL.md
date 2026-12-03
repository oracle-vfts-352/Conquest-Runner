# Worker and DynamoDB Design Proposal (MVP)

Status: **proposal; decisions of 2026-12-02 recorded in section 7; worker not finished.**
Author: Sein Min Htet (BE: API layer, proposed worker owner)
Date: 2026-12-02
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

The colour index is computed from the owner id (a hash modulo the palette size), so nothing is stored. Two players can share a colour; the frontend uses `isMine` to separate the player's own land.

### 7.3 Failure handling

- The worker marks a capture `FAILED` itself on its last allowed attempt (`MAX_ATTEMPTS < maxReceiveCount`).
- A hard crash (timeout, out of memory) or a message in the DLQ leaves the capture `PENDING`. Manual procedure (to be written and tested): read the DLQ message, take the `captureId`, check the capture item, and mark it `FAILED` with a conditional update (only if the status is still not final). An alarm on the DLQ depth is recommended so this is observable.

## 8. IAM actions (least privilege)

`TransactWriteItems` is not an IAM action. A transaction needs the permission of each operation inside it (`dynamodb:UpdateItem`, `dynamodb:PutItem`, `dynamodb:DeleteItem`, `dynamodb:ConditionCheckItem`). The worker design uses only updates, so it does not need `PutItem` or `DeleteItem`.

Resource for all DynamoDB actions: the table ARN only (no index is used in this design).

| Function | Actions needed |
|---|---|
| API Lambda (existing) | `dynamodb:GetItem`, `dynamodb:PutItem`, `dynamodb:UpdateItem`; `sqs:SendMessage` on the FIFO queue |
| API Lambda (new reads) | add `dynamodb:Scan` (GET /territories) and use `dynamodb:GetItem` for GET /players/me |
| Worker Lambda | `dynamodb:GetItem`, `dynamodb:UpdateItem`, `dynamodb:Scan`; SQS: `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes` on the FIFO queue; CloudWatch Logs |

Notes: no `Scan` is needed if the implementation later queries by key. `ConditionCheckItem` is added only if a transaction checks an item it does not update. These lists are for review; the final lists must match the code at integration time.
