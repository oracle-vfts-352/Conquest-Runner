# Integration tests: API, queue, worker, DynamoDB

These tests run the real API Lambda code and the real worker Lambda code against a
fake AWS ([moto](https://github.com/getmoto/moto): DynamoDB and SQS). They check
that the two Lambdas work together through the queue and the table, and that the
rules in `docs/API_CONTRACT.md` and `docs/WORKER_DESIGN_PROPOSAL.md` hold from one
end to the other.

**Status: prepared and run locally on moto only. Nothing here has run on real AWS.**

## Run

```powershell
cd C:\...\Conquest-Runner\backend\integration
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

`requirements-dev.txt` includes `../worker/requirements.txt`, whose pins
(`numpy==2.5.5`, `pyproj==3.8.0`) need **Python 3.12 or newer** (the Lambda runtime
is 3.13). On Python 3.11, if the worker's packages are already installed, install
only moto: `python -m pip install "moto[dynamodb,sqs]==5.2.6"`.

**Windows with Python from the Microsoft Store.** `pip install moto` into the default
folder can stop with "No such file or directory ... Windows Long Path support".
moto has file paths of up to 128 characters and the default folder name already uses
139 of the 260 that Windows allows by default. Install moto into a short folder
instead (this does not touch the other packages):

```powershell
python -m pip install --no-user --target C:\pylib "moto[dynamodb,sqs]==5.2.6"
$env:PYTHONPATH = "C:\pylib"
python -m pytest
```

`--no-user` is needed when pip is set to install per user (otherwise: "Can not combine '--user' and '--target'"). `PYTHONPATH` is set for that PowerShell window only. If an earlier attempt left a
broken `moto` folder in the default location (`No module named 'moto.utilities'`),
run `python -m pip uninstall moto -y` first and delete that folder. The other way is
to turn on long paths in Windows (administrator, then restart).

One test (`test_the_api_entry_point_is_wired_to_the_capture_code`) is skipped on a
branch where `backend/api/handler.py` is still empty. It runs once the lead's
`handler.py` is there.

The suite takes about 15 seconds. About 9 of them are one test that creates 91
players. It is not part of the GitHub Actions workflow (`.github/workflows/ci.yml`
only builds the frontend); that file is not changed.

## What is covered

| Check asked for | Where |
|---|---|
| API submits a capture, a message is created | `test_api_to_queue.py` |
| Worker receives and processes the message | `test_worker_processing.py` (first four tests) |
| A successful capture updates territory ownership | `test_worker_processing.py` (the rest) |
| Duplicate messages do not process a capture twice | `test_duplicates.py`, and the retry tests in `test_api_to_queue.py` |
| Invalid captures are rejected correctly | `test_rejections.py`, and the 400/401 tests in `test_api_to_queue.py` |
| Failed processing is retried, then FAILED or the DLQ | `test_retry_and_dlq.py` |
| The attempt limit cannot override a worker that holds a live lease (the real DynamoDB condition) | `test_attempt_limit_lease.py` |
| The leaderboard and the capture history, end to end (ranking, privacy, cursor paging, `distanceM`/`durationS`) | `test_leaderboard_and_history.py` |
| Names agree with `docs/API_CONTRACT.md` | `test_contract_docs.py` |
| The Lambda entry points | `test_entry_points.py` |
| The test set-up itself | `test_sides.py` |

The tests also pin the message format (`parse_message` of the worker accepts what the
API sends), the FIFO attributes, the attribute names of the capture and territory
items (`support/schema.py`), and the capture status transitions.

## How it works

- **One process, two Lambdas.** `backend/api` and `backend/worker` both contain
  `config.py`, `ports.py` and `handler.py`. `support/sides.py` imports each folder in
  turn and keeps its modules apart, so the production code needs no change.
  `test_sides.py` fails if a local import ever appears inside a function (that would
  break this).
- **The queue.** `support/aws.py` creates a FIFO queue, a FIFO dead-letter queue and
  a table with the settings of `docs/TEMPLATE_PROPOSAL.md` (visibility timeout 360,
  `maxReceiveCount` 5, 1 MiB messages). If the lead's template changes, change the
  constants there.
- **The event source mapping.** `support/emulator.py` plays the part of Lambda's SQS
  trigger with batch size 1: it reads one message, calls the real
  `handler.lambda_handler`, deletes the message when the handler returns, and keeps
  it when the handler raises. SQS would hide a kept message for 360 s. The tests
  move a fake clock forward by 360 s instead, so the worker's 120 s lease has
  expired when the message comes back. Moving messages to the DLQ after five
  deliveries is done by moto.
- **Failures.** `support/faults.py` makes chosen DynamoDB calls fail (a throttling
  error, or a bug), or lets something happen between two calls.

## What happens when processing fails

Two different endings are pinned by `test_retry_and_dlq.py`:

1. The worker claimed the capture and then failed (for example, the territories
   could not be read). Each claim counts as an attempt (`max_attempts` is 3). On the
   fourth delivery the worker marks the capture `FAILED` and deletes the message.
   The DLQ stays empty. This write is **conditional**: it is refused while another
   worker holds a live lease (the message is kept), and it only succeeds if the
   attempt token is still the one that was read (`test_attempt_limit_lease.py`).
2. The worker could not read or claim the capture at all (DynamoDB down), or the
   message cannot be understood. No attempt is counted. After five deliveries SQS
   moves the message to the DLQ and the capture stays `PENDING` for the player.
   Nothing in the code changes it. See `docs/INTEGRATION_READINESS.md`.

## What these tests do not prove

- IAM permissions, resource names in the deployed template, packaging, Lambda
  timeout and memory, API Gateway and Cognito. These need the real stack
  (`docs/SMOKE_TEST.md`).
- Real SQS timing, and what a stuck message does to the other messages of the same
  FIFO message group.
- DynamoDB's own validation of expressions. **moto is more lenient than DynamoDB**:
  a reserved word that DynamoDB Local rejected had passed on moto. DynamoDB Local is
  the check for that. It is not part of the repository yet.
- Concurrency. The tests run one step at a time. Races are tested by placing the
  other side's step at an exact moment (`Faults.before`), not by running threads.
