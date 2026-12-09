"""Connects the capture API pieces for AWS Lambda.

handler.py is owned by the technical lead and is NOT changed here. When the
handler is integrated, it can call lambda_handler() from this module.

Rules for this file:
- Importing it never contacts AWS and needs no credentials or region.
- AWS clients are created on the first request and then reused (warm starts).
- The incoming event is never logged: it holds the player's claims and the route.
- The variable names below are PROPOSED and not yet agreed with the technical lead.
- GET /api/v1/health only says "the handler is alive". It never builds the
  service, so it works even when the configuration is missing.
- GET /api/v1/ready builds the service and says whether the configuration is
  complete. It returns 503 when it is not. (Not finished: the API Gateway route
  for /ready is not added; template.yaml belongs to the technical lead.)
"""

import json
import logging
import os
import traceback
from collections.abc import Callable, Mapping

import boto3

from capture_service import CaptureService
from dynamodb_repository import DynamoDbCaptureRepository
from errors import INTERNAL_ERROR, ApiError
from http_api import (
    HEALTH_PATH,
    LEADERBOARD_PATH,
    PLAYER_ME_PATH,
    TERRITORIES_PATH,
    handle_request,
)
from inline_route_store import InlineRouteStore
from leaderboard_api import LeaderboardService
from leaderboard_repository import DynamoDbLeaderboardReader
from sqs_queue import SqsCaptureQueue
from territory_api import TerritoryService
from territory_repository import DynamoDbTerritoryReader

logger = logging.getLogger(__name__)

QUEUE_URL_ENV = "CAPTURE_QUEUE_URL"
TABLE_NAME_ENV = "CAPTURES_TABLE_NAME"
REQUIRED_ENV = (QUEUE_URL_ENV, TABLE_NAME_ENV)
READY_PATH = "/api/v1/ready"

# The service is built once and reused. A failed attempt is never stored.
_cache: dict[str, object] = {}


class ConfigurationError(Exception):
    """A required environment variable is missing. Only the NAMES are kept."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__("Missing environment variables: " + ", ".join(missing))
        self.missing = missing


def _client_factory(service_name: str) -> object:
    return boto3.client(service_name)


def build_service(
    environ: Mapping[str, str], client_factory: Callable[[str], object]
) -> CaptureService:
    """Create the capture service from environment variables and AWS clients."""
    missing = [name for name in REQUIRED_ENV if not environ.get(name, "").strip()]
    if missing:
        raise ConfigurationError(missing)

    return CaptureService(
        DynamoDbCaptureRepository(client_factory("dynamodb"), environ[TABLE_NAME_ENV]),
        InlineRouteStore(),
        SqsCaptureQueue(client_factory("sqs"), environ[QUEUE_URL_ENV]),
    )


def build_territory_service(
    environ: Mapping[str, str], client_factory: Callable[[str], object]
) -> TerritoryService:
    """Create the read-only territory service. It only needs the table name."""
    if not environ.get(TABLE_NAME_ENV, "").strip():
        raise ConfigurationError([TABLE_NAME_ENV])
    return TerritoryService(
        DynamoDbTerritoryReader(client_factory("dynamodb"), environ[TABLE_NAME_ENV])
    )


def build_leaderboard_service(
    environ: Mapping[str, str], client_factory: Callable[[str], object]
) -> LeaderboardService:
    """Create the read-only leaderboard service. It only needs the table name."""
    if not environ.get(TABLE_NAME_ENV, "").strip():
        raise ConfigurationError([TABLE_NAME_ENV])
    return LeaderboardService(
        DynamoDbLeaderboardReader(client_factory("dynamodb"), environ[TABLE_NAME_ENV])
    )


def _get_leaderboard_service() -> LeaderboardService:
    service = _cache.get("leaderboard")
    if service is None:
        service = build_leaderboard_service(os.environ, _client_factory)
        _cache["leaderboard"] = service
    return service  # type: ignore[return-value]


def _get_territory_service() -> TerritoryService:
    service = _cache.get("territories")
    if service is None:
        service = build_territory_service(os.environ, _client_factory)
        _cache["territories"] = service
    return service  # type: ignore[return-value]


def reset_service() -> None:
    """Forget the cached service. Used by tests."""
    _cache.clear()


def _get_service() -> CaptureService:
    service = _cache.get("service")
    if service is None:
        service = build_service(os.environ, _client_factory)
        _cache["service"] = service
    return service  # type: ignore[return-value]


def _json_response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
        },
        "body": json.dumps(body, separators=(",", ":")),
    }


def _server_error_response() -> dict:
    body = ApiError(500, INTERNAL_ERROR, "An unexpected error occurred.").to_body()
    return _json_response(500, body)


def _method_and_path(event: object) -> tuple[object, object]:
    """Read method and path the same way http_api does. Never raises."""
    if not isinstance(event, dict):
        return None, None
    context = event.get("requestContext")
    http = context.get("http") if isinstance(context, dict) else None
    method = http.get("method") if isinstance(http, dict) else None
    return method, event.get("rawPath")


def _ready_response() -> dict:
    """200 when the configuration is complete, 503 otherwise. No details leak."""
    try:
        _get_service()
    except ConfigurationError as error:
        # Names only, never values. The response itself names nothing.
        logger.error("Not ready, missing configuration: %s", ", ".join(error.missing))
    except Exception as error:  # noqa: BLE001 - last safety net, nothing may leak
        logger.error("Not ready, service failed: %s", type(error).__name__)
    else:
        return _json_response(200, {"status": "ready"})
    body = ApiError(503, INTERNAL_ERROR, "The service is not ready.").to_body()
    return _json_response(503, body)


def lambda_handler(event: dict, context: object) -> dict:
    method, path = _method_and_path(event)
    if method == "GET" and path == HEALTH_PATH:
        # Alive check only: must not depend on configuration or AWS.
        return _json_response(200, {"status": "healthy"})
    if method == "GET" and path == READY_PATH:
        return _ready_response()

    try:
        service = _get_service()
        territories = (
            _get_territory_service()
            if method == "GET" and path in (TERRITORIES_PATH, PLAYER_ME_PATH)
            else None
        )
        leaderboard = (
            _get_leaderboard_service()
            if method == "GET" and path == LEADERBOARD_PATH
            else None
        )
    except ConfigurationError as error:
        # Names only, never values.
        logger.error("Missing configuration: %s", ", ".join(error.missing))
        return _server_error_response()
    except Exception as error:  # noqa: BLE001 - last safety net, nothing may leak
        logger.error(
            "Could not create the service: %s\n%s",
            type(error).__name__,
            "".join(traceback.format_tb(error.__traceback__)),
        )
        return _server_error_response()

    return handle_request(
        event, service, territories=territories, leaderboard=leaderboard
    )
