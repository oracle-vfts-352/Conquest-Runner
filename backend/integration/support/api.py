"""Calls the API Lambda the way API Gateway (HTTP API, payload v2) does.

API Gateway checks the Cognito token before the Lambda runs and passes the verified
claims in requestContext.authorizer.jwt.claims. The Lambda trusts only that. Here
the test sets the claim itself, so no token or Cognito is involved.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable

CAPTURES_PATH = "/api/v1/captures"
TERRITORIES_PATH = "/api/v1/territories"
PLAYER_ME_PATH = "/api/v1/players/me"
LEADERBOARD_PATH = "/api/v1/leaderboard"


class ApiClient:
    def __init__(self, entry: Callable[[dict, object], dict], sub: str) -> None:
        self._entry = entry
        self.sub = sub

    def request(
        self,
        method: str,
        path: str,
        *,
        body: object = None,
        key: str | None = None,
        sub: str | None | bool = True,
        query: dict[str, str] | None = None,
    ) -> tuple[int, dict | None]:
        """`sub=True` uses the client's player, a string uses that player, None sends
        no claims (as if the request had not passed the authorizer)."""
        claim = self.sub if sub is True else sub
        context: dict = {"http": {"method": method}, "requestId": "integration"}
        if claim:
            context["authorizer"] = {"jwt": {"claims": {"sub": claim}}}
        headers = {"content-type": "application/json"}
        if key is not None:
            headers["idempotency-key"] = key
        event = {
            "version": "2.0",
            "rawPath": path,
            "headers": headers,
            "queryStringParameters": query,
            "body": None if body is None else json.dumps(body),
            "isBase64Encoded": False,
            "requestContext": context,
        }
        response = self._entry(event, None)
        text = response.get("body")
        return response["statusCode"], json.loads(text) if text else None

    def submit(
        self,
        route: list[dict],
        *,
        key: str | None = None,
        sub: str | None | bool = True,
    ) -> tuple[int, dict | None]:
        return self.request(
            "POST",
            CAPTURES_PATH,
            body={"route": route},
            key=key or uuid.uuid4().hex,
            sub=sub,
        )

    def status(
        self, capture_id: str, *, sub: str | None | bool = True
    ) -> tuple[int, dict | None]:
        return self.request("GET", f"{CAPTURES_PATH}/{capture_id}", sub=sub)

    def territories(
        self, *, sub: str | None | bool = True, bbox: str | None = None
    ) -> tuple[int, dict | None]:
        query = {"bbox": bbox} if bbox else None
        return self.request("GET", TERRITORIES_PATH, sub=sub, query=query)

    def me(self, *, sub: str | None | bool = True) -> tuple[int, dict | None]:
        return self.request("GET", PLAYER_ME_PATH, sub=sub)

    def leaderboard(
        self,
        *,
        sub: str | None | bool = True,
        limit: int | str | None = None,
        offset: int | str | None = None,
    ) -> tuple[int, dict | None]:
        query = {}
        if limit is not None:
            query["limit"] = str(limit)
        if offset is not None:
            query["offset"] = str(offset)
        return self.request("GET", LEADERBOARD_PATH, sub=sub, query=query or None)

    def history(
        self,
        *,
        sub: str | None | bool = True,
        limit: int | str | None = None,
        cursor: str | None = None,
    ) -> tuple[int, dict | None]:
        query = {}
        if limit is not None:
            query["limit"] = str(limit)
        if cursor is not None:
            query["cursor"] = cursor
        return self.request("GET", CAPTURES_PATH, sub=sub, query=query or None)
