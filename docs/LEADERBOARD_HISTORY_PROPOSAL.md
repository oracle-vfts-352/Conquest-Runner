# Proposal: leaderboard and capture history (minimal, Scan-based)

Status: **DECIDED by the technical lead on 2026-12-09 and implemented on `feature/backend-api`.** The normative
text is now `docs/API_CONTRACT.md` section 5B (and 5.5 for the result fields). This page is kept as the
reasoning and the record of the options. Where it differs from the contract, **the contract wins**:
history paging uses an opaque `cursor` / `nextCursor` (not `before` / `nextBefore`), and the result carries
`distanceM` and `durationS`. `infrastructure/template.yaml` is not changed by this repository: the lead adds the
two events (section 5; the same text is in `docs/INFRASTRUCTURE_REQUIREMENTS.md` section 4).
Author: Sein Min Htet (API layer, worker)
Date: 2026-12-07 (decisions added 2026-12-09)

**Decisions of 2026-12-09 (answers to section 6):**

1. Names: **option A, anonymous.** Rank, colour, short opaque public id and "You" for the caller. No Cognito `sub`,
   email, `ownerId` or `playerId`, and no `displayName` or profile in the MVP. The response sends `isMine`; the
   app writes "You". The `id` is the full random public id (the same as `Feature.id` on the map); the app may show a
   short form of it.
2. `distanceM` and `durationS` are added to successful results, also when no land is gained. Rejected captures omit them.
3. Paths, response shapes, ranking rule and limits approved, with one change: history paging uses an **opaque cursor
   that encodes both `createdAt` and `captureId`**. The history lists `SUCCEEDED`, `REJECTED`, `FAILED`, `PENDING`
   and `PROCESSING` and hides `RECEIVED`.
4. The lead adds the two template events. Scan-based reads are accepted for the MVP; the limitation is documented
   in `docs/API_CONTRACT.md` section 5B.4.

The lead asked (2026-12-07) to keep both in the MVP, to keep them minimal, to rank by **current net
owned area**, to return the caller's **recent capture results**, and to check the existing records
first. This page is that check, with the paths, the response shapes and the limits. Please answer
the questions in section 6 before I write any code.

## 1. In short

- The records hold enough for a **leaderboard of anonymous players** (rank, public id, colour,
  area). They hold **no player name** anywhere, so the screen cannot show names yet (section 3).
- The records hold enough for a **history of capture results** (status, time, captured area, total
  area). They hold **no distance, duration or title**, which the frontend history screen shows
  (section 4).
- Both can be built with `Scan` as the lead allowed. The API role already has `dynamodb:Scan`.
- Correction to my earlier message: **the template does need a change**. Every new route needs an
  event on `ApiFunction` (section 5). IAM and environment variables do not change.

## 2. What the records contain today

| Item | Key | Attributes (as written by the code) |
|---|---|---|
| Territory | `TERRITORY#<ownerId>` / `STATE` | `ownerId` (internal), `publicId` (random, public), `colorIndex` (0-11), `areaM2` (**net current area**), `version`, `updatedAt`, `geometry` and `minLon`, `minLat`, `maxLon`, `maxLat` (absent when the player owns nothing) |
| Capture | `CAPTURE#<captureId>` / `META` | `captureId`, `playerId` (the Cognito `sub`, internal), `requestHash`, `status`, `createdAt`, `updatedAt`, then `attemptCount`, `attemptToken`, `leaseExpiresAt` (only while processing), `result` (`capturedAreaM2`, `totalOwnedAreaM2`) on success, `error` (`code`, `message`) on rejection or failure |

What the frontend screens use (`integration/ui-map-gps`, still on mock data, no API client yet):

- Leaderboard: `{ id, name, score, territories }`.
- Running history: `{ id, title, date, distanceKm, durationSeconds }`.

## 3. Leaderboard

`GET /api/v1/leaderboard?limit=20&offset=0` (same Cognito JWT as the other endpoints)

```json
{
  "generatedAt": "2026-12-07T05:00:00Z",
  "total": 37,
  "players": [
    { "rank": 1, "id": "<publicId>", "isMine": false, "colorIndex": 3, "areaM2": 12345.6, "updatedAt": "2026-12-06T10:00:00Z" }
  ],
  "me": { "rank": 5, "areaM2": 800.0 }
}
```

- Ranking: `areaM2` (net current area, the same number as `currentAreaM2` in `/players/me`),
  largest first. Ties: the player who reached that area first (older `updatedAt`), then `publicId`.
  Ranks are consecutive (1, 2, 3, ...) even when two areas are equal.
- Players who own nothing are not listed. `me` is `null` for a caller who owns nothing, and it shows
  the caller's rank even when the caller is outside the requested page.
- `limit`: 1-50, default 20. `offset`: 0 or more. Anything else is `400 INVALID_REQUEST`. The page
  is cut after sorting, so `total` is the number of ranked players.
- Privacy is unchanged: no `sub`, no `ownerId`, no `playerId`. `isMine` is computed from the token.
- How: one `Scan` over the territory items (`begins_with(PK, :t) AND SK = :s AND areaM2 > :zero`)
  with a projection that leaves out `geometry`, sorted in the Lambda. Scan reads whole pages of up
  to 1 MB, so geometry still counts for the read.

**Limits and gaps**

- **No names.** Nothing stores a nickname. The frontend has a local-only nickname field. Options:
  - A. No names in the MVP. The screen shows "Runner" plus the colour or a short form of `id`, and
    marks the caller ("You"). No new data. This is my recommendation.
  - B. Store a `displayName` on the territory item, set with a new `PUT /api/v1/players/me`. It is a
    public text field, so it needs length and character rules. A player with no territory has no
    item yet, so the name could only be set after the first capture.
  - C. Take it from a Cognito attribute. This needs a user pool change (template) and a sign-up
    change, and other players' names would still have to be stored by the API. Not for the MVP.
  - The email address must never be used as a public name.
- `territories` (a count per player) does not exist: there is one territory item per owner. The
  frontend can show 1 or leave the column out. `score` can be `areaM2`.
- Not measured: a Scan over many players. It is fine for a demo-size table. The real fix is a
  maintained ranking (an index or a stored score), after the MVP.

## 4. Capture history

`GET /api/v1/captures?limit=20&cursor=<nextCursor>` (a new list route; `POST /captures` and
`GET /captures/{captureId}` do not change). *The first proposal used `before=<createdAt>`; the decision replaced it
with an opaque cursor.*

```json
{
  "captures": [
    {
      "captureId": "capture_0123456789abcdef0123456789abcdef",
      "status": "SUCCEEDED",
      "createdAt": "2026-12-06T10:00:00Z",
      "updatedAt": "2026-12-06T10:00:07Z",
      "result": { "capturedAreaM2": 1200.5, "totalOwnedAreaM2": 3400.0, "distanceM": 812.4, "durationS": 640.0 }
    }
  ],
  "nextCursor": "<opaque>"
}
```

- Each entry has exactly the fields of `GET /captures/{captureId}` (`result` only for `SUCCEEDED`,
  `error` only for `REJECTED` and `FAILED`).
- Only the caller's captures (from the token). `RECEIVED` captures stay hidden, as in the status
  endpoint. `PENDING` and `PROCESSING` are listed so a run in progress is visible.
- Newest first by `createdAt`, then `captureId`. `limit`: 1-50, default 20. `cursor`: the `nextCursor` of the
  previous page (opaque; it encodes `createdAt` and `captureId`). `nextCursor` is `null` on the last page.
  Anything malformed is `400 INVALID_REQUEST`.
- How: one `Scan` over the capture items (`begins_with(PK, :c) AND SK = :meta AND playerId = :me AND
  #status <> :received`) with a projection of the fields above, sorted in the Lambda.

**Limits and gaps**

- **No distance, duration or title** *(in the first proposal)*. The worker computes both while validating the
  route, so it now adds `distanceM` and `durationS` to `result` (decided 2026-12-09), for every success, also when
  no land is gained. Captures that succeeded before this change do not have them. A title such as "Morning Run"
  does not exist; the client can build one from `createdAt`.
- **The Scan reads every capture of every player.** There is no index on `playerId`, and nothing
  deletes capture items today (contract section 10.2, item 2). Fine for the demo. The real fix is an
  index on `playerId` and `createdAt` (a template change), after the MVP.
- *(First proposal: two captures with the same `createdAt` could be skipped at a page boundary.)* **Solved by the
  decision:** the cursor holds the `captureId` too, so such captures are neither skipped nor repeated.

## 5. What changes where

| File | Change | Owner |
|---|---|---|
| `infrastructure/template.yaml` | Two events on `ApiFunction` (below). No IAM change, no new variable | lead |
| `backend/api` | Two small modules and two port methods, tests with fakes | me |
| `backend/integration` | Tests on moto for both endpoints | me |
| `docs/API_CONTRACT.md` | New sections for both endpoints | me, after the lead agrees |
| `backend/worker` | Only if `distanceM` and `durationS` are wanted | me |

```yaml
        GetLeaderboard:
          Type: HttpApi
          Properties:
            ApiId: !Ref HttpApi
            Path: /api/v1/leaderboard
            Method: GET
            Auth:
              Authorizer: CognitoJwtAuthorizer
            PayloadFormatVersion: "2.0"

        ListCaptures:
          Type: HttpApi
          Properties:
            ApiId: !Ref HttpApi
            Path: /api/v1/captures
            Method: GET
            Auth:
              Authorizer: CognitoJwtAuthorizer
            PayloadFormatVersion: "2.0"
```

My estimate is about one working day for both with tests and docs. Not verified on real AWS: the
Scan expressions run on moto in the tests, and moto is more lenient than DynamoDB.

## 6. Questions for the lead

1. Names on the leaderboard: A (anonymous, recommended), or B (`displayName` with `PUT /players/me`)?
2. Add `distanceM` and `durationS` to the `result` of a successful capture, so the history screen
   can show them?
3. Are the paths, the ranking rule (consecutive ranks, ties by older `updatedAt`), and the limits
   (1-50, default 20) acceptable?
4. Will you add the two template events yourself (the snippet is above)?
