"""Smoke test for a DEPLOYED ConquestRunner API. Not finished: never run on real AWS yet.

What it does (standard library only, no AWS SDK):
  1. GET /health and /ready (no login)
  2. POST /captures without a token -> must be 401 (the authorizer works)
  3. POST /captures with a valid test route near Kobe -> 202 (or 200 on a repeat)
  4. Repeat the same POST with the same Idempotency-Key -> 200, same captureId
  5. Poll the capture until SUCCEEDED, REJECTED or FAILED (up to 2 minutes)
  6. GET /players/me and GET /territories -> check the shape and the privacy rules
  7. Optional (default on): POST a route that is too short -> must end as REJECTED,
     which also exercises the REJECTED path of the worker on the real table

It changes data: it creates captures (and territory) for the account that owns the
token. Use a test account only.

The token is read from the environment variable ACCESS_TOKEN. It is never taken from a
command-line argument, never printed and never written to a file. Only https URLs are
accepted (http only for localhost).

    $env:API_BASE_URL = "https://<api-id>.execute-api.<region>.amazonaws.com"
    $env:ACCESS_TOKEN = "<Cognito access token of a test user>"
    python scripts/smoke_test.py

Run from backend/api. Exit code 0 means every check passed.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlparse

# Near the centre of Kobe (inside the worker's approximate supported area).
KOBE_LON = 135.19
KOBE_LAT = 34.69

POLL_SECONDS = 3.0
POLL_LIMIT_SECONDS = 120.0
TERMINAL = ("SUCCEEDED", "REJECTED", "FAILED")
TERRITORY_PROPERTIES = {"id", "isMine", "colorIndex", "areaM2", "updatedAt"}
FORBIDDEN_KEYS = {"sub", "playerId", "userId", "username", "email", "ownerId"}


class Client(Protocol):
    def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict | None]: ...


# --- test routes ---------------------------------------------------------------------


def _metres_to_degrees(
    east_m: float, north_m: float, lat: float
) -> tuple[float, float]:
    dlat = north_m / 111_320.0
    dlon = east_m / (111_320.0 * math.cos(math.radians(lat)))
    return dlon, dlat


def _route(
    points_m, step_seconds: float, start: datetime, east_m: float, north_m: float
):
    """Samples for points given in metres from the Kobe centre (shifted by east/north)."""
    route = []
    for index, (x, y) in enumerate(points_m):
        dlon, dlat = _metres_to_degrees(x + east_m, y + north_m, KOBE_LAT)
        when = start + timedelta(seconds=index * step_seconds)
        route.append(
            {
                "latitude": round(KOBE_LAT + dlat, 7),
                "longitude": round(KOBE_LON + dlon, 7),
                "timestamp": when.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "accuracyMeters": 10.0,
            }
        )
    return route


def valid_route(
    now: datetime, east_m: float = 0.0, north_m: float = 0.0, side_m: float = 300.0
) -> list[dict]:
    """A closed square walk: side 300 m, 5 m per sample, 2 s per sample (2.5 m/s).

    About 240 samples, 1.2 km, 8 minutes, 90,000 m2. It meets every worker rule
    (distance, duration, gaps, speed, closed loop, area) with a wide margin.
    """
    step_m = 5.0
    corners = [(0, 0), (side_m, 0), (side_m, side_m), (0, side_m), (0, 0)]
    points = []
    for (x1, y1), (x2, y2) in itertools.pairwise(corners):
        count = round(math.dist((x1, y1), (x2, y2)) / step_m)
        for i in range(count):
            points.append((x1 + (x2 - x1) * i / count, y1 + (y2 - y1) * i / count))
    points.append(corners[-1])
    start = now - timedelta(seconds=len(points) * 2 + 60)
    return _route(points, 2.0, start, east_m, north_m)


def too_short_route(now: datetime) -> list[dict]:
    """Four samples within a few metres, 3 seconds apart: the worker must reject it."""
    points = [(0, 0), (2, 0), (2, 2), (0, 2)]
    start = now - timedelta(seconds=60)
    return _route(points, 1.0, start, 5_000.0, 5_000.0)


# --- the checks ----------------------------------------------------------------------


class Report:
    def __init__(self, write: Callable[[str], None] = print) -> None:
        self.write = write
        self.failures = 0
        self.checks = 0

    def check(self, ok: bool, text: str, detail: str = "") -> bool:
        self.checks += 1
        if not ok:
            self.failures += 1
        suffix = f"  ({detail})" if detail and not ok else ""
        self.write(f"  {'OK  ' if ok else 'FAIL'} {text}{suffix}")
        return ok

    def note(self, text: str) -> None:
        self.write(f"       {text}")


def _poll(
    client: Client,
    token: str,
    capture_id: str,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> tuple[int, dict | None]:
    deadline = clock() + POLL_LIMIT_SECONDS
    while True:
        status, body = client.request(
            "GET", f"/api/v1/captures/{capture_id}", token=token
        )
        if status != 200 or body is None or body.get("status") in TERMINAL:
            return status, body
        if clock() >= deadline:
            return status, body
        sleep(POLL_SECONDS)


def run(
    client: Client,
    token: str,
    *,
    now: datetime | None = None,
    east_m: float = 0.0,
    north_m: float = 0.0,
    with_rejection: bool = True,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    report: Report | None = None,
) -> Report:
    report = report or Report()
    now = now or datetime.now(UTC)

    print_step = report.write
    print_step("Step 1: public endpoints")
    status, body = client.request("GET", "/api/v1/health")
    report.check(
        status == 200 and body == {"status": "healthy"},
        "health answers 200",
        str(status),
    )
    status, body = client.request("GET", "/api/v1/ready")
    report.check(
        status == 200 and body == {"status": "ready"}, "ready answers 200", str(status)
    )

    print_step("Step 2: no token is refused")
    status, _ = client.request(
        "POST",
        "/api/v1/captures",
        body={"route": valid_route(now)},
        headers={"Idempotency-Key": uuid.uuid4().hex},
    )
    report.check(status == 401, "POST without a token is 401", str(status))
    status, _ = client.request("GET", "/api/v1/territories")
    report.check(status == 401, "GET territories without a token is 401", str(status))

    print_step("Step 3: submit a valid route")
    key = uuid.uuid4().hex
    route = {"route": valid_route(now, east_m, north_m)}
    status, first = client.request(
        "POST",
        "/api/v1/captures",
        token=token,
        body=route,
        headers={"Idempotency-Key": key},
    )
    accepted = report.check(
        status in (200, 202) and isinstance(first, dict) and "captureId" in first,
        "the route is accepted (202)",
        str(status),
    )
    if not accepted or first is None:
        report.note(
            "Cannot continue without a capture. Is the token valid for this API?"
        )
        return report
    capture_id = first["captureId"]
    report.check(status == 202, "first submit answers 202", str(status))
    report.check(
        first.get("status") == "PENDING", "status is PENDING", str(first.get("status"))
    )

    status, again = client.request(
        "POST",
        "/api/v1/captures",
        token=token,
        body=route,
        headers={"Idempotency-Key": key},
    )
    report.check(
        status == 200
        and isinstance(again, dict)
        and again.get("captureId") == capture_id,
        "a retry with the same key returns the same capture (200)",
        str(status),
    )

    print_step("Step 4: wait for the worker")
    status, done = _poll(client, token, capture_id, sleep, clock)
    final = done.get("status") if isinstance(done, dict) else None
    report.check(
        status == 200 and final == "SUCCEEDED",
        "the capture ends as SUCCEEDED",
        f"{status} {final}",
    )
    if isinstance(done, dict) and final == "SUCCEEDED":
        result = done.get("result") or {}
        report.check(
            isinstance(result.get("capturedAreaM2"), (int, float)),
            "result has capturedAreaM2",
        )
        report.check(
            isinstance(result.get("totalOwnedAreaM2"), (int, float)),
            "result has totalOwnedAreaM2",
        )
        report.note(
            f"capturedAreaM2={result.get('capturedAreaM2')} "
            f"totalOwnedAreaM2={result.get('totalOwnedAreaM2')} "
            "(0 captured means the account already owned this land)"
        )
    elif isinstance(done, dict):
        report.note(f"status={final} error={done.get('error')}")

    print_step("Step 5: player and territories")
    status, me = client.request("GET", "/api/v1/players/me", token=token)
    report.check(
        status == 200 and isinstance(me, dict), "players/me answers 200", str(status)
    )
    if isinstance(me, dict):
        report.check(
            isinstance(me.get("currentAreaM2"), (int, float))
            and me["currentAreaM2"] > 0,
            "the player owns some land",
        )
        report.check(not FORBIDDEN_KEYS & set(me), "players/me has no identifier")

    status, collection = client.request("GET", "/api/v1/territories", token=token)
    report.check(
        status == 200
        and isinstance(collection, dict)
        and collection.get("type") == "FeatureCollection",
        "territories is a FeatureCollection",
        str(status),
    )
    features = collection.get("features", []) if isinstance(collection, dict) else []
    report.check(len(features) >= 1, "there is at least one feature")
    report.check(
        sum(1 for f in features if f.get("properties", {}).get("isMine") is True) == 1,
        "exactly one feature is the player's own",
    )
    shape_ok = all(
        set(f.get("properties", {})) == TERRITORY_PROPERTIES
        and f.get("id") == f["properties"].get("id")
        and not FORBIDDEN_KEYS & set(f.get("properties", {}))
        for f in features
    )
    report.check(
        shape_ok,
        "every feature has only the agreed properties, and id == properties.id",
    )
    colours = [f.get("properties", {}).get("colorIndex") for f in features]
    report.check(
        all(isinstance(c, int) and 0 <= c <= 11 for c in colours),
        "colorIndex is 0 to 11",
    )

    if with_rejection:
        print_step("Step 6: a route that is too short is rejected")
        status, sub = client.request(
            "POST",
            "/api/v1/captures",
            token=token,
            body={"route": too_short_route(now)},
            headers={"Idempotency-Key": uuid.uuid4().hex},
        )
        ok = report.check(
            status in (200, 202) and isinstance(sub, dict) and "captureId" in sub,
            "the short route is accepted for processing",
            str(status),
        )
        if ok and sub is not None:
            status, rejected = _poll(client, token, sub["captureId"], sleep, clock)
            final = rejected.get("status") if isinstance(rejected, dict) else None
            report.check(
                final == "REJECTED", "it ends as REJECTED", f"{status} {final}"
            )
            error = rejected.get("error") if isinstance(rejected, dict) else None
            code = error.get("code") if isinstance(error, dict) else None
            report.check(bool(code), "an error code is present")
            report.note(f"error code: {code}")

    report.write("")
    report.write(
        "RESULT: ALL CHECKS PASSED"
        if report.failures == 0
        else f"RESULT: {report.failures} OF {report.checks} CHECKS FAILED"
    )
    return report


# --- real HTTP -----------------------------------------------------------------------


def check_base_url(url: str) -> str:
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise SystemExit(
            "API_BASE_URL must start with https:// (http only for localhost)."
        )
    if not parsed.hostname or parsed.username or parsed.password or parsed.query:
        raise SystemExit(
            "API_BASE_URL must be a plain base URL, without login or query."
        )
    return url.rstrip("/")


class UrlLibClient:
    def __init__(self, base_url: str, timeout: float = 15.0) -> None:
        self.base_url = check_base_url(base_url)
        self.timeout = timeout

    def request(self, method, path, *, token=None, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        except (urllib.error.URLError, TimeoutError) as error:
            # The reason never contains the token; it is the network problem only.
            print(f"       network error on {method} {path}: {type(error).__name__}")
            return 0, None
        try:
            return status, json.loads(raw) if raw else None
        except ValueError:
            return status, None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Smoke test for a deployed ConquestRunner API."
    )
    parser.add_argument(
        "--east-m", type=float, default=0.0, help="shift the test square east (metres)"
    )
    parser.add_argument(
        "--north-m",
        type=float,
        default=0.0,
        help="shift the test square north (metres)",
    )
    parser.add_argument(
        "--skip-rejection", action="store_true", help="do not send the too-short route"
    )
    options = parser.parse_args(argv)

    base_url = os.environ.get("API_BASE_URL", "")
    token = os.environ.get("ACCESS_TOKEN", "")
    if not base_url or not token:
        print("Set API_BASE_URL and ACCESS_TOKEN (environment variables) first.")
        return 2
    client = UrlLibClient(base_url)
    print("Testing the API at API_BASE_URL (the token is not printed)")
    report = run(
        client,
        token,
        east_m=options.east_m,
        north_m=options.north_m,
        with_rejection=not options.skip_rejection,
    )
    return 0 if report.failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
