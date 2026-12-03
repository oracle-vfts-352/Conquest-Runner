# ConquestRunner — API Contract

**Status:** Proposed MVP contract — pending team agreement  
**Scope:** Initial HTTP API for ConquestRunner  
**Last updated:** 2026-11-06

---

## 1. Purpose

This document defines the initial HTTP API for the ConquestRunner MVP.

The API accepts authenticated capture requests, queues them for asynchronous processing, and exposes capture status.

The backend is the source of truth for route validity, territory ownership, and scores. The frontend must not independently determine or persist authoritative ownership changes.

This is the proposed contract for implementation. Changes must be agreed upon and reflected in the frontend, backend, tests, and documentation.

---

## 2. General Rules

- Base path: `/api/v1`
- Transport: HTTPS in deployed environments.
- Request and response bodies use JSON unless otherwise stated.
- Authenticated endpoints require a valid Amazon Cognito access token using the configured API Gateway JWT authorizer.
- The player identity comes from trusted authorizer claims. Never trust a client-supplied player ID for ownership or scoring.
- Coordinates use decimal degrees: latitude and longitude.
- Timestamps use ISO 8601 UTC strings.
- The API validates request structure and configured limits. The worker independently validates route and polygon rules.
- Capture processing is asynchronous. A successful HTTP submission does not mean the territory has been captured.
- GPS route samples are private player data. They must not be exposed through public endpoints or unnecessarily included in logs.
- The API and worker must handle retries and duplicate processing safely.

---

## 3. Endpoints

| Method | Path | Purpose | Authentication |
|---|---|---|---|
| `POST` | `/api/v1/captures` | Submit a route for capture processing | Required |
| `GET` | `/api/v1/captures/{captureId}` | Retrieve capture status and result | Required |
| `GET` | `/api/v1/health` | Basic service health check | To be decided |

The health endpoint must not expose secrets, tokens, internal configuration, or personal data.

---

## 4. Submit a Capture

### 4.1 Request

`POST /api/v1/captures`

Headers:

```http
Authorization: Bearer <access-token>
Content-Type: application/json
Idempotency-Key: <unique-client-generated-key>
```

The `Idempotency-Key` identifies one logical capture submission. The frontend must reuse the same key when retrying the same submission.

Example request body:

```json
{
  "route": [
    {
      "latitude": 34.7025,
      "longitude": 135.4959,
      "timestamp": "2026-10-23T01:00:00Z",
      "accuracyMeters": 12.5
    },
    {
      "latitude": 34.7032,
      "longitude": 135.4971,
      "timestamp": "2026-10-23T01:00:15Z",
      "accuracyMeters": 10.0
    }
  ]
}
```

The example contains too few samples to guarantee a valid capture. It illustrates the payload format only.

### 4.2 Request Rules

- `route` is a required array of GPS samples.
- Each sample requires:
  - `latitude`
  - `longitude`
  - `timestamp`
  - `accuracyMeters`
- Latitude must be within `-90` to `90`.
- Longitude must be within `-180` to `180`.
- Numeric values must be finite.
- Timestamps must parse correctly and satisfy the server's ordering and validation rules.
- `accuracyMeters` must be a non-negative finite number.
- The number of samples must not exceed the configured limit of **10,000**.
- The server enforces request-body size and request-rate limits.
- Structural validation must happen before the request is accepted for processing.
- Route geometry, loop closure, distance, area, and ownership validation are performed by the worker according to `docs/GAME_RULES.md`.

### 4.3 Large Route Payload Handling — Proposed S3 Claim-Check Pattern

A route containing up to 10,000 GPS samples may exceed the SQS message size limit. The complete GPS route should therefore not be placed directly into an SQS message.

**Proposed approach:**

1. API Lambda receives and validates the HTTP request.
2. API Lambda obtains the authenticated player identity from trusted Cognito authorizer claims.
3. API Lambda creates or identifies a durable capture record and associates the idempotency key with the request.
4. The full route payload is stored as a private JSON object in Amazon S3.
5. API Lambda submits a small SQS message containing the capture reference and S3 object reference.
6. Worker Lambda receives the SQS message.
7. Worker Lambda retrieves the route JSON from S3 using the object reference.
8. Worker Lambda validates the route geometry and processes the ownership changes.
9. Capture status and result are persisted.

**Proposed SQS message format:**

```json
{
  "captureId": "capture_abc123",
  "playerId": "player_123",
  "routeObject": {
    "bucket": "conquestrunner-private-routes",
    "key": "captures/player_123/capture_abc123/route.json"
  },
  "schemaVersion": 1
}
```

Notes:

- `captureId` is the stable identifier for the logical capture.
- `playerId` must be derived from trusted authentication context, not from the request body.
- The S3 bucket must remain private.
- The worker must only access route objects through its authorized IAM role.
- The frontend must never receive direct access to the S3 object reference or private route object unless a separately approved design requires it.
- The SQS message should contain the minimum metadata needed for processing.
- The proposed object key is an example only; the final key scheme and naming rules need agreement.
- The S3 object should be retained long enough for processing, retry, and recovery. Cleanup and retention policies need agreement.

**This S3 approach is a proposal, not yet a finalized team decision.**

### 4.4 Successful Response

**`202 Accepted` — capture queued**

Return this only after the capture request has been durably recorded sufficiently for safe retries and the SQS enqueue operation has succeeded.

Example:

```http
HTTP/1.1 202 Accepted
Content-Type: application/json
```

```json
{
  "captureId": "capture_abc123",
  "status": "PENDING",
  "statusUrl": "/api/v1/captures/capture_abc123"
}
```

A `202 Accepted` response means the capture was accepted for asynchronous processing. It does not mean the capture succeeded.

### 4.5 Error Responses

**`400 Bad Request` — malformed request**

The request body is missing required fields, contains invalid data types, or is malformed JSON.

Example:

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "The request body is invalid."
  }
}
```

**`401 Unauthorized` — missing or invalid authentication**

The request does not contain a valid access token.

Example:

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Authentication is required."
  }
}
```

**`409 Conflict` — idempotency key reused with different request content**

A key already associated with a logical capture is submitted with different content by the same authenticated player.

Example:

```json
{
  "error": {
    "code": "IDEMPOTENCY_KEY_CONFLICT",
    "message": "The idempotency key is already associated with a different request."
  }
}
```

**`413 Content Too Large` — request body exceeds the configured limit**

Example:

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "The request body exceeds the configured size limit."
  }
}
```

**`429 Too Many Requests` — request rate limit exceeded**

Example:

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many requests. Please try again later."
  }
}
```

**`503 Service Unavailable` — the request cannot currently be accepted**

This may occur when durable storage or queue submission fails.

Example:

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "The capture request could not be accepted at this time."
  }
}
```

If queue submission fails, do not return `202 Accepted`. Ensure retries cannot create duplicate logical captures if the queue operation's outcome is uncertain.

---

## 5. Retrieve Capture Status

### 5.1 Request

`GET /api/v1/captures/{captureId}`

Headers:

```http
Authorization: Bearer <access-token>
```

The endpoint must verify that the authenticated player is authorized to access the requested capture.

A player must not be able to retrieve another player's private capture status or route data.

### 5.2 Capture Statuses

The capture lifecycle uses the following statuses:

| Status | Meaning |
|---|---|
| `PENDING` | Capture accepted and waiting for processing |
| `PROCESSING` | Worker is processing the capture |
| `SUCCEEDED` | Ownership changes and result have been durably committed |
| `REJECTED` | Route or game rules rejected the capture |
| `FAILED` | Processing failed due to an internal or operational error |

The exact persistence and transition rules must be aligned with `docs/GAME_RULES.md` and `docs/DATA_MODEL.md`.

### 5.3 Pending Response

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{
  "captureId": "capture_abc123",
  "status": "PENDING",
  "createdAt": "2026-10-23T01:00:30Z",
  "updatedAt": "2026-10-23T01:00:30Z"
}
```

### 5.4 Processing Response

```json
{
  "captureId": "capture_abc123",
  "status": "PROCESSING",
  "createdAt": "2026-10-23T01:00:30Z",
  "updatedAt": "2026-10-23T01:00:35Z"
}
```

### 5.5 Successful Response

```json
{
  "captureId": "capture_abc123",
  "status": "SUCCEEDED",
  "createdAt": "2026-10-23T01:00:30Z",
  "updatedAt": "2026-10-23T01:00:40Z",
  "result": {
    "capturedAreaM2": 1250.5,
    "totalOwnedAreaM2": 8500.0
  }
}
```

Definitions:

- `capturedAreaM2`: net newly gained area resulting from this capture.
- `totalOwnedAreaM2`: the player's current total owned area after the capture.

Score is based on current net owned area, not cumulative historical captured area.

### 5.6 Rejected Response

```json
{
  "captureId": "capture_abc123",
  "status": "REJECTED",
  "createdAt": "2026-10-23T01:00:30Z",
  "updatedAt": "2026-10-23T01:00:40Z",
  "error": {
    "code": "LOOP_NOT_CLOSED",
    "message": "The submitted route does not form a valid closed loop."
  }
}
```

### 5.7 Failed Response

```json
{
  "captureId": "capture_abc123",
  "status": "FAILED",
  "createdAt": "2026-10-23T01:00:30Z",
  "updatedAt": "2026-10-23T01:00:40Z",
  "error": {
    "code": "CAPTURE_PROCESSING_FAILED",
    "message": "Capture processing could not be completed."
  }
}
```

### 5.8 Not Found / Unauthorized

If the capture does not exist, or the authenticated player is not permitted to access it, the API must return an appropriate error.

The implementation must avoid revealing another player's capture existence through authorization behavior.

---

## 6. Response and Error Format

### 6.1 General Error Format

Errors should use a consistent JSON structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable explanation."
  }
}
```

Error messages are for display and diagnosis. Clients should branch on error codes rather than message text.

### 6.2 Error Codes

| Code | Meaning |
|---|---|
| `INVALID_REQUEST` | Request structure or fields are invalid |
| `INVALID_ROUTE` | Route or polygon geometry is invalid |
| `LOOP_NOT_CLOSED` | Route does not form a valid closed loop |
| `ROUTE_TOO_SHORT` | Route distance is below the configured minimum |
| `AREA_TOO_SMALL` | Polygon area is below the configured minimum |
| `GPS_DATA_INSUFFICIENT` | GPS accuracy, sample gaps, timestamps, or sample data fail validation |
| `IDEMPOTENCY_KEY_CONFLICT` | A key was reused with different request content |
| `CAPTURE_PROCESSING_FAILED` | Processing could not complete |
| `RATE_LIMITED` | Request rate limit exceeded |
| `INTERNAL_ERROR` | Unexpected internal error |

The final set of error codes and their HTTP status mappings must be consistent between the API handler, worker, frontend, and tests.

---

## 7. Idempotency and Reliability

- The frontend generates an idempotency key for each logical capture submission.
- The frontend reuses the same key when retrying that submission.
- The API associates the key with the authenticated player and request content.
- Repeating the same logical request must not create duplicate ownership changes.
- Reusing a key with different content must be rejected.
- The backend must persist enough request state to recover from uncertain queue-submission outcomes.
- SQS delivery is at least once; workers must be idempotent.
- A capture is `SUCCEEDED` only after the required ownership changes and result are durably committed.
- A lost HTTP response must not force the client to create a new logical capture.
- Define retention periods for idempotency records and capture history before production use.

### 7.1 S3 and SQS Failure Considerations

With the proposed S3 claim-check pattern, the API submission workflow includes both object storage and queue submission.

The following failure cases must be considered:

| Failure | Expected consideration |
|---|---|
| Capture record created, S3 upload fails | Request must not be accepted; retry must be safe |
| S3 upload succeeds, SQS send fails | Request must not return `202`; recovery or retry must be defined |
| SQS send outcome is uncertain | Retry must not create a duplicate logical capture or apply ownership twice |
| SQS delivers the same message multiple times | Worker must process idempotently |
| Worker crashes during processing | Retry or recovery must not partially duplicate ownership changes |
| Worker commits result but fails before message acknowledgement | Duplicate delivery must not apply changes again |
| S3 route object is missing or inaccessible | Capture must enter a documented recoverable or failed state |
| Capture record and queue state become inconsistent | A recovery/reconciliation strategy must be defined |

DynamoDB and SQS do not share a single atomic transaction. The API workflow and worker must explicitly handle this boundary.

The specific recovery design (for example, retry strategy, reconciliation process, or an outbox-style pattern) remains a team decision.

---

## 8. Health Endpoint

### 8.1 Request

`GET /api/v1/health`

Authentication: To be decided.

### 8.2 Successful Response

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{
  "status": "healthy"
}
```

The health endpoint should return a minimal response and must not expose:

- Secrets or environment variables
- JWTs or authorization headers
- Private GPS data
- Internal infrastructure details
- Player information

The initial MVP health endpoint indicates that the API handler is responding. Whether it should also check dependencies such as DynamoDB, S3, or SQS is a separate decision.

---

## 9. Implementation Responsibilities

### 9.1 API Lambda

The API Lambda is responsible for:

- Handling HTTP requests.
- Using trusted authorizer claims for player identity.
- Enforcing request-size and sample-count limits.
- Validating request structure and field types.
- Implementing idempotency and durable capture-request creation.
- Storing the route payload using the agreed storage approach.
- Submitting the processing message to SQS.
- Returning `202 Accepted` only when queue submission is confirmed.
- Providing capture-status retrieval.
- Returning consistent errors.
- Avoiding expensive polygon-intersection calculations.

### 9.2 Worker Lambda

The worker Lambda is responsible for:

- Retrieving the capture request and route payload from the agreed storage location.
- Applying the rules in `docs/GAME_RULES.md`.
- Independently validating route geometry and capture eligibility.
- Calculating authoritative territory changes and net area.
- Handling duplicate messages, retries, and conflicting captures.
- Persisting the final capture status and result consistently.
- Ensuring a capture is not reported as successful before ownership changes are durable.

### 9.3 Frontend

The frontend is responsible for:

- Sending the documented request shape.
- Generating and reusing an idempotency key when retrying the same logical submission.
- Displaying pending, successful, rejected, and failed states distinctly.
- Retrieving capture status after network interruptions.
- Treating backend ownership and score results as authoritative.
- Never trusting local calculations as the final score or territory ownership result.

---

## 10. Decisions Still Required

The following decisions must be agreed upon and documented before full integration or production deployment:

1. Exact Cognito authorizer claims used for player identity.
2. Idempotency-key format, persistence, and retention.
3. Durable request creation and recovery if SQS submission has an uncertain outcome.
4. Exact response schema for each status and error.
5. Whether health checks are public.
6. Maximum HTTP request body size and request-rate limits.
7. **Whether to use the proposed S3 claim-check pattern for route payloads.**
8. S3 bucket configuration, object-key scheme, encryption, access permissions, retention, and cleanup.
9. Exact SQS message schema and versioning strategy.
10. Recovery strategy for S3 upload success followed by SQS submission failure.
11. Capture-status and idempotency-record retention policies.
12. Worker retry, dead-letter queue, and reconciliation behavior.
13. Atomicity and recovery strategy for ownership changes and capture status.
14. Exact HTTP status mappings for all errors.

These decisions must be recorded in the relevant documents rather than independently invented by frontend and backend contributors.

---

## 11. Related Documents

- `docs/ARCHITECTURE.md` — system components and engineering boundaries.
- `docs/GAME_RULES.md` — validation, ownership, and scoring behavior.
- `docs/API_CONTRACT.md` — HTTP interface and error behavior.
- `docs/DATA_MODEL.md` — persistence schemas and access patterns.
- `docs/CONTRIBUTING.md` — Git workflow, code review, and development rules.

Update the relevant document and tests whenever a shared decision changes.
