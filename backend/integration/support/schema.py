"""The DynamoDB item layouts both Lambdas must agree on, as the code writes them today.

These sets are checked by the tests. If either Lambda adds, renames or drops an
attribute, a test fails and the change has to be agreed on (docs/DATA_MODEL.md and
docs/WORKER_DESIGN_PROPOSAL.md describe the layouts).
"""

# Capture item: PK "CAPTURE#<captureId>", SK "META".
CAPTURE_AFTER_API = {
    "PK",
    "SK",
    "captureId",
    "playerId",
    "requestHash",
    "status",
    "createdAt",
    "updatedAt",
}
# The worker adds a claim (attemptCount, attemptToken) and the outcome.
# leaseExpiresAt exists only while the capture is PROCESSING.
CAPTURE_AFTER_SUCCESS = CAPTURE_AFTER_API | {"attemptCount", "attemptToken", "result"}
CAPTURE_AFTER_REJECTION = CAPTURE_AFTER_API | {"attemptCount", "attemptToken", "error"}
# Marked FAILED before any claim (unreadable message, attempt limit): no token.
CAPTURE_PROCESSING = CAPTURE_AFTER_API | {
    "attemptCount",
    "attemptToken",
    "leaseExpiresAt",
}

# Territory item: PK "TERRITORY#<ownerId>", SK "STATE".
TERRITORY = {
    "PK",
    "SK",
    "ownerId",
    "publicId",
    "colorIndex",
    "areaM2",
    "version",
    "updatedAt",
    "geometry",
    "minLon",
    "minLat",
    "maxLon",
    "maxLat",
}
# A player whose land was all taken keeps an item without geometry.
TERRITORY_WITHOUT_LAND = TERRITORY - {
    "geometry",
    "minLon",
    "minLat",
    "maxLon",
    "maxLat",
}

# What the app may see in a territory feature (docs/API_CONTRACT.md section 5A).
FEATURE_PROPERTIES = {"id", "isMine", "colorIndex", "areaM2", "updatedAt"}
# No identifier of a player may reach the app.
FORBIDDEN_KEYS = {"sub", "playerId", "userId", "username", "email", "ownerId"}
