# Smoke test for the deployed stack

> **Status: prepared, not run.** Nothing in this repository has run on real AWS yet. This page and
> `backend/api/scripts/smoke_test.py` are for the first deployment, after the SAM template has the
> API routes, the worker function and the FIFO queue (`docs/WORKER_DESIGN_PROPOSAL.md` section 10,
> `docs/TEMPLATE_PROPOSAL.md`). Timeout and memory values are checked here, not assumed.

The script checks the behaviour a client sees. The checklist after it covers what only the AWS
console and the logs can show.

## 1. Before you start

- Use a **test account** in a test stack. The script creates captures and a territory for the
  account that owns the token. Nothing is removed afterwards (see section 5).
- The token is an Amazon Cognito **access token** of a test user. How to get one depends on the
  user pool and the app client in the template (the hosted login page, or `aws cognito-idp
  initiate-auth` if the app client allows the `USER_PASSWORD_AUTH` flow): this is still open.
  Tokens expire after a limited time.
- The token is read from the environment variable `ACCESS_TOKEN`. It is never a command-line
  argument, is never printed and is never written to a file. Do not paste it into a chat, an issue
  or a commit.
- If the API answers `401` to a valid token, check that the JWT authorizer's audience matches the
  app client ID (an access token carries `client_id`, not `aud`).

## 2. Run the script

From `backend/api`, with Python 3.11 or newer (standard library only):

```powershell
$env:API_BASE_URL = "https://<api-id>.execute-api.<region>.amazonaws.com"
$env:ACCESS_TOKEN = "<access token of the test user>"
python scripts/smoke_test.py
```

Options: `--east-m` and `--north-m` move the test square (metres); `--skip-rejection` leaves out the
too-short route. A second run with the same square ends as `SUCCEEDED` with `capturedAreaM2: 0`
(the account already owns the land): that is the "no gain" decision working. Only `https` addresses
are accepted (`http` for `localhost`).

What it checks, in order:

| Step | Check |
|---|---|
| 1 | `GET /api/v1/health` and `/api/v1/ready` answer `200` without a login |
| 2 | `POST /api/v1/captures` and `GET /api/v1/territories` without a token answer `401` |
| 3 | A valid route (a 300 m square near Kobe, about 240 samples) is accepted with `202` and `PENDING`; the same request with the same `Idempotency-Key` answers `200` with the same `captureId` |
| 4 | Polling every 3 seconds (up to 2 minutes), the capture ends as `SUCCEEDED` with `capturedAreaM2` and `totalOwnedAreaM2` |
| 5 | `GET /api/v1/players/me` has area and no identifier; `GET /api/v1/territories` is a `FeatureCollection` with exactly one `isMine` feature, only the agreed properties, `Feature.id` equal to `properties.id`, and `colorIndex` 0 to 11 |
| 6 | A route of 4 samples within a few metres is accepted for processing and ends as `REJECTED` with an error code (this uses the `REJECTED` path on the real table) |

Exit code `0` means every check passed. A failed check names what was expected; read the logs
(section 3) before changing anything. The script was run end to end against the real API and
worker handlers with local stand-ins (moto), and all checks passed; that is **not** a result from AWS.

## 3. Checks in the console and the logs

Do these once, right after a passing run. Write the values into the table in section 4.

1. **DynamoDB.** The capture item has `status = SUCCEEDED`, a `result`, no `leaseExpiresAt`. The
   territory item `TERRITORY#<owner id>` exists with `publicId`, `colorIndex`, `areaM2`,
   `version` and `geometry` (binary). The rejected capture has `status = REJECTED` and an `error`.
2. **Queues.** The capture queue shows 0 messages and 0 not visible. The dead-letter queue is empty.
3. **Worker log (CloudWatch).** One `REPORT` line per message: write down `Duration`,
   `Max Memory Used`, `Memory Size` and (first call only) `Init Duration`. Compare with the first
   guesses in `docs/WORKER_DESIGN_PROPOSAL.md` section 10 (timeout 60 s, 1024 MB).
4. **No coordinates in any log.** Search the worker and API logs for `latitude` and `longitude`:
   there must be no match. The logs must also not contain the token.
5. **Permissions.** No `AccessDenied` or `ValidationException` in the logs. The worker role needs
   only the actions in section 10 (`TransactWriteItems` is not an IAM action).
6. **Order.** Send captures for two test users within a second of each other (the script, run twice
   in two windows). The worker log must show them one after the other, never overlapping
   (one FIFO message group).
7. **Browser access (CORS).** Only if the map runs on another address: the preflight request must
   allow the `Authorization`, `Content-Type` and `Idempotency-Key` headers.

## 4. Results to record

Fill in after the run and keep it with the pull request. Do not write the account ID, the API ID
or any token.

| Item | Value |
|---|---|
| Date and commit | |
| Region | |
| Script result (checks passed / total) | |
| Worker `Duration` of the 240-sample capture (cold / warm) | |
| Worker `Init Duration` | |
| Worker `Max Memory Used` / `Memory Size` | |
| API Lambda `Duration` and `Max Memory Used` | |
| Dead-letter queue empty | |
| Logs free of coordinates and tokens | |
| Problems found | |

## 5. Clean up

The test creates data in the table. Delete the test user's capture items and the item
`TERRITORY#<owner id>` in the console, or delete the test stack. Do this in the test stack only.
If the table is shared, remove only items of the test user.

## 6. Not covered here

- The limit of 90 affected owners and the transaction limit were checked on DynamoDB Local (see
  `docs/WORKER_DESIGN_PROPOSAL.md`), not on AWS. Creating 91 owners by hand is not practical.
- The manual dead-letter procedure (`docs/WORKER_DESIGN_PROPOSAL.md`) has never been run.
- Load, throttling and cost.
