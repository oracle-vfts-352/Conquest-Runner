# Template Proposal: worker, FIFO queue, DLQ and the territory routes

Status: **proposal for the technical lead. `infrastructure/template.yaml` is NOT changed by this PR.**
Author: Sein Min Htet (API layer, worker)
Date: 2026-12-03
Base: `infrastructure/template.yaml` on `feature/api-health-check` (commit `44ffa14`). `main` has an empty file.

The final worker requirements (handler, environment variable, timeout, IAM, transaction limits) are in `docs/WORKER_DESIGN_PROPOSAL.md` section 10.

The diff below applies cleanly to that template. The result passed `cfn-lint` (no findings), `sam validate --lint` and `sam build` (SAM CLI 1.174.1 on Linux x86_64, checked on 2026-12-03). **It has never been deployed.** Everything marked "verify" must be checked on the first deployment.

## 1. What the diff adds and why

| Change | Reason |
|---|---|
| `CaptureQueue` becomes FIFO (`.fifo` name, `ContentBasedDeduplication: false`) | Decision 1 of 2026-12-02: one FIFO queue, one message group `world`. `backend/api/sqs_queue.py` already sends `MessageGroupId=world` and `MessageDeduplicationId=<captureId>` when the URL ends with `.fifo`. |
| `VisibilityTimeout: 360` | Must be at least the lease (`lease_seconds` = 120 in `backend/worker/config.py`) and, per AWS guidance for Lambda, about 6 times the function timeout (60 s). The design rule is `timeout (60) < lease (120) <= visibility (360)`. |
| `RedrivePolicy.maxReceiveCount: 5` | The worker allows 3 attempts (`max_attempts` = 3, rule `MAX_ATTEMPTS < maxReceiveCount`), so it marks a capture `FAILED` itself before SQS gives up. |
| `CaptureDeadLetterQueue` (FIFO, 14 days) | Decision 11: FIFO DLQ approved. Manual procedure: `docs/WORKER_DESIGN_PROPOSAL.md` section 7.3. |
| `CaptureDeadLetterQueueAlarm` | A message in the DLQ must be visible. No notification target is set (needs an SNS topic: your decision). |
| `WorkerFunction` (`../backend/worker/`, timeout 60 s, 1024 MB, batch size 1) | Decision 1: batch size 1. Memory and timeout are first guesses. Typical local runs used under 100 MB and under 1 s (see `docs/WORKER_DESIGN_PROPOSAL.md`, section 10), but **nothing is measured on Lambda: verify** (CloudWatch REPORT line). |
| Worker IAM: `GetItem`, `UpdateItem`, `Scan` on the table | The worker uses a conditional update and one `TransactWriteItems` made of updates. `TransactWriteItems` is not an IAM action. `Scan` is only for the MVP territory load. SAM adds the SQS receive and delete permissions for the SQS event (**verify** in the deployed role). |
| API IAM: add `dynamodb:Scan` | `GET /api/v1/territories` reads the table with a Scan (MVP only). `GET /api/v1/players/me` uses `GetItem`, which is already allowed. |
| Routes `GET /api/v1/players/me` and `GET /api/v1/territories` (Cognito authorizer) | Implemented in `backend/api/territory_api.py`. They are served by the existing `ApiFunction` through `capture_lambda.py`. CORS needs no change (GET is already allowed). |

## 2. Things to know before deploying

- **The queue is replaced.** An existing standard queue cannot be changed into a FIFO queue, so CloudFormation creates a new one. Messages in the old queue are lost. `CAPTURE_QUEUE_URL` of the API function follows automatically.
- **Order of rollout.** `sqs_queue.py` works with both queue types, so the code and the template can be deployed in any order.
- **Packaging (checked once).** `backend/worker/requirements.txt` has `boto3`, `shapely`, `pyproj` and `numpy==2.5.5`. `pyproj==3.8.0` needs Python 3.12 or newer (the template uses `python3.13`, which is fine). `sam build` must download Linux wheels, not Windows ones. A `sam build` of the proposed template with SAM CLI 1.174.1 on Linux x86_64 succeeded and picked Linux wheels (`manylinux_2_28`; the builder `aws-lambda-builders` 1.71.0 lists them for Python 3.12 and newer). It was **not** tried on Windows or with an older SAM CLI. If `sam build` finds no matching `pyproj` wheel, update the SAM CLI or use `sam build --use-container`. `numpy` is pinned (the lead's suggestion of 2026-12-03); it also needs Python 3.12 or newer.
- **Package size (checked locally).** Measured locally: worker code plus Shapely, pyproj, numpy and boto3 are about 127 MB unzipped and 43 MB zipped, below the 250 MB unzipped limit (see `docs/WORKER_DESIGN_PROPOSAL.md`, section 10). In the `sam build` output the worker folder is 127 MB unzipped and 43.4 MB zipped, and `handler` imports from that folder. It was not run on Lambda.
- **Region and bounds.** The worker rejects captures outside the provisional Kobe bounds (`backend/worker/validation.py`), so a smoke test must use coordinates near Kobe (about 34.69 N, 135.19 E).
- **Optional:** `ReservedConcurrentExecutions: 1` on the worker is not needed, because one FIFO message group already means one message at a time.

## 3. Smoke test after the first deployment (not done)

1. `GET /api/v1/health` returns 200 without a login; `GET /api/v1/ready` returns 200.
2. With a Cognito token: `POST /api/v1/captures` with a closed square route near Kobe returns 202.
3. `GET /api/v1/captures/<captureId>` changes from `PENDING` to `SUCCEEDED` within a few seconds.
4. `GET /api/v1/players/me` shows the area; `GET /api/v1/territories` shows one feature with `isMine: true`.
5. CloudWatch: the worker REPORT line (duration, memory used) to confirm the 60 s and 1024 MB guesses; the DLQ is empty.

## 4. The diff

```diff
--- template.yaml (feature/api-health-check, 44ffa14)
+++ template.yaml (proposed)
@@ -54,11 +54,43 @@
       SSESpecification:
         SSEEnabled: true
 
-  # Capture queue
+  # Capture queue (FIFO: one message group "world", so captures run one by one)
   CaptureQueue:
     Type: AWS::SQS::Queue
     Properties:
+      QueueName: !Sub "${AWS::StackName}-captures.fifo"
+      FifoQueue: true
+      ContentBasedDeduplication: false
       MaximumMessageSize: 1048576
+      VisibilityTimeout: 360
+      RedrivePolicy:
+        deadLetterTargetArn: !GetAtt CaptureDeadLetterQueue.Arn
+        maxReceiveCount: 5
+
+  # Messages that failed 5 times end up here (manual procedure: docs/WORKER_DESIGN_PROPOSAL.md 7.3)
+  CaptureDeadLetterQueue:
+    Type: AWS::SQS::Queue
+    Properties:
+      QueueName: !Sub "${AWS::StackName}-captures-dlq.fifo"
+      FifoQueue: true
+      MaximumMessageSize: 1048576
+      MessageRetentionPeriod: 1209600
+
+  CaptureDeadLetterQueueAlarm:
+    Type: AWS::CloudWatch::Alarm
+    Properties:
+      AlarmDescription: A capture message is in the dead-letter queue and needs the manual procedure
+      Namespace: AWS/SQS
+      MetricName: ApproximateNumberOfMessagesVisible
+      Dimensions:
+        - Name: QueueName
+          Value: !GetAtt CaptureDeadLetterQueue.QueueName
+      Statistic: Maximum
+      Period: 300
+      EvaluationPeriods: 1
+      Threshold: 0
+      ComparisonOperator: GreaterThanThreshold
+      TreatMissingData: notBreaching
 
   # HTTP API and JWT authentication
   HttpApi:
@@ -104,6 +136,7 @@
                 - dynamodb:GetItem
                 - dynamodb:PutItem
                 - dynamodb:UpdateItem
+                - dynamodb:Scan
               Resource: !GetAtt CapturesTable.Arn
             - Effect: Allow
               Action:
@@ -150,6 +183,52 @@
               Authorizer: CognitoJwtAuthorizer
             PayloadFormatVersion: "2.0"
 
+        GetPlayerMe:
+          Type: HttpApi
+          Properties:
+            ApiId: !Ref HttpApi
+            Path: /api/v1/players/me
+            Method: GET
+            Auth:
+              Authorizer: CognitoJwtAuthorizer
+            PayloadFormatVersion: "2.0"
+
+        GetTerritories:
+          Type: HttpApi
+          Properties:
+            ApiId: !Ref HttpApi
+            Path: /api/v1/territories
+            Method: GET
+            Auth:
+              Authorizer: CognitoJwtAuthorizer
+            PayloadFormatVersion: "2.0"
+
+  # Capture worker (reads the FIFO queue, one message at a time)
+  WorkerFunction:
+    Type: AWS::Serverless::Function
+    Properties:
+      CodeUri: ../backend/worker/
+      Handler: handler.lambda_handler
+      Timeout: 60
+      MemorySize: 1024
+      Environment:
+        Variables:
+          CAPTURES_TABLE_NAME: !Ref CapturesTable
+      Policies:
+        - Statement:
+            - Effect: Allow
+              Action:
+                - dynamodb:GetItem
+                - dynamodb:UpdateItem
+                - dynamodb:Scan
+              Resource: !GetAtt CapturesTable.Arn
+      Events:
+        CaptureMessages:
+          Type: SQS
+          Properties:
+            Queue: !GetAtt CaptureQueue.Arn
+            BatchSize: 1
+
 Outputs:
   ApiUrl:
     Description: ConquestRunner HTTP API URL
```
