"""Tests for scripts/smoke_test.py (the smoke test for a deployed API).

The script itself is not run against AWS here. These tests check that its test routes
are accepted by the API validation, that it finds real problems, and that the token is
never printed.
"""

import importlib.util
import itertools
import math
import urllib.error
from datetime import UTC, datetime
from pathlib import Path

import pytest

from request_validation import parse_capture_body

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "smoke_test.py"
spec = importlib.util.spec_from_file_location("smoke_test", SCRIPT)
smoke_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke_test)

NOW = datetime(2026, 12, 3, 5, 0, 0, tzinfo=UTC)
TOKEN = "fake-test-token-not-a-real-token"


# --- the test routes -------------------------------------------------------------------


def metres(route):
    """Route as (x, y) metres from the first sample (flat-earth, fine for 300 m)."""
    lat0 = route[0]["latitude"]
    lon0 = route[0]["longitude"]
    scale = math.cos(math.radians(lat0))
    return [
        (
            (s["longitude"] - lon0) * 111_320.0 * scale,
            (s["latitude"] - lat0) * 111_320.0,
        )
        for s in route
    ]


def seconds(route):
    stamps = [datetime.fromisoformat(s["timestamp"]) for s in route]
    return [(t - stamps[0]).total_seconds() for t in stamps]


def test_valid_route_is_accepted_by_the_api_validation():
    route = smoke_test.valid_route(NOW)
    samples = parse_capture_body({"route": route})
    assert 200 <= len(samples) <= 10_000
    assert all(a.timestamp < b.timestamp for a, b in itertools.pairwise(samples))
    assert samples[-1].timestamp < NOW  # nothing in the future


def test_valid_route_has_the_numbers_the_worker_needs():
    route = smoke_test.valid_route(NOW)
    points = metres(route)
    times = seconds(route)
    distance = sum(math.dist(a, b) for a, b in itertools.pairwise(points))
    area = (
        abs(
            sum(
                x1 * y2 - x2 * y1
                for (x1, y1), (x2, y2) in itertools.pairwise(points + points[:1])
            )
        )
        / 2
    )
    gaps = [b - a for a, b in itertools.pairwise(times)]
    speeds = [math.dist(points[i], points[i + 1]) / gaps[i] for i in range(len(gaps))]
    assert distance > 1000  # the worker needs 200 m
    assert times[-1] > 300  # the worker needs 60 s
    assert max(gaps) <= 5  # the worker allows 30 s
    assert max(speeds) < 4  # the worker allows 8 m/s
    assert area > 50_000  # the worker needs 1,000 m2
    assert math.dist(points[0], points[-1]) < 1  # a closed loop (limit 50 m)
    assert all(s["accuracyMeters"] == 10.0 for s in route)  # limit 50 m


def test_shifting_the_square_moves_it():
    here = smoke_test.valid_route(NOW)
    there = smoke_test.valid_route(NOW, east_m=1000.0, north_m=500.0)
    dx, dy = metres([here[0], there[0]])[1]
    assert dx == pytest.approx(1000.0, abs=2)
    assert dy == pytest.approx(500.0, abs=2)


def test_too_short_route_is_valid_for_the_api_but_tiny():
    route = smoke_test.too_short_route(NOW)
    samples = parse_capture_body({"route": route})
    points = metres(route)
    assert len(samples) == 4
    assert sum(math.dist(a, b) for a, b in itertools.pairwise(points)) < 20
    assert seconds(route)[-1] < 10


# --- address and token safety --------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["https://abc.execute-api.ap-northeast-1.amazonaws.com", "http://localhost:3000"],
)
def test_accepted_base_urls(url):
    assert smoke_test.check_base_url(url + "/") == url


@pytest.mark.parametrize(
    "url",
    [
        "http://abc.execute-api.ap-northeast-1.amazonaws.com",
        "ftp://example.com",
        "https://user:pw@example.com",
        "https://example.com/?x=1",
        "example.com",
    ],
)
def test_refused_base_urls(url):
    with pytest.raises(SystemExit):
        smoke_test.check_base_url(url)


def test_main_without_settings_does_nothing(monkeypatch, capsys):
    monkeypatch.delenv("API_BASE_URL", raising=False)
    monkeypatch.delenv("ACCESS_TOKEN", raising=False)
    assert smoke_test.main([]) == 2
    assert "Set API_BASE_URL and ACCESS_TOKEN" in capsys.readouterr().out


def test_network_error_neither_raises_nor_prints_the_token(monkeypatch, capsys):
    def refuse(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(smoke_test.urllib.request, "urlopen", refuse)
    client = smoke_test.UrlLibClient("https://example.com")
    assert client.request("GET", "/api/v1/health", token=TOKEN) == (0, None)
    out = capsys.readouterr().out
    assert "network error" in out
    assert TOKEN not in out


# --- the flow, with a scripted API ---------------------------------------------------

SQUARE = [[[135.19, 34.69], [135.1905, 34.69], [135.1905, 34.6905], [135.19, 34.69]]]


class FakeApi:
    """Answers like the deployed API. `problems` switches parts of it off."""

    def __init__(self, problems=(), polls_until_done=2):
        self.problems = set(problems)
        self.polls_until_done = polls_until_done
        self.posts = {}
        self.polls = {}
        self.calls = []

    def request(self, method, path, *, token=None, body=None, headers=None):
        self.calls.append((method, path, token))
        if path in ("/api/v1/health", "/api/v1/ready"):
            return 200, {"status": "healthy" if path.endswith("health") else "ready"}
        if token is None:
            return (200, {}) if "open" in self.problems else (401, None)
        if token != TOKEN:
            return 401, None
        if method == "POST" and path == "/api/v1/captures":
            return self.post(body, headers or {})
        if method == "GET" and path.startswith("/api/v1/captures/"):
            return self.get_capture(path.rsplit("/", 1)[1])
        if path == "/api/v1/players/me":
            return 200, {"currentAreaM2": 90_000.0, "territoryUpdatedAt": "x"}
        if path == "/api/v1/territories":
            return 200, self.territories()
        return 404, None

    def post(self, body, headers):
        key = headers["Idempotency-Key"]
        short = len(body["route"]) == 4
        if key in self.posts:
            return 200, {"captureId": self.posts[key][0], "status": "PENDING"}
        capture_id = f"capture_{len(self.posts) + 1:032x}"
        self.posts[key] = (capture_id, short)
        return 202, {"captureId": capture_id, "status": "PENDING"}

    def get_capture(self, capture_id):
        short = next(s for c, s in self.posts.values() if c == capture_id)
        self.polls[capture_id] = self.polls.get(capture_id, 0) + 1
        if "stuck" in self.problems or self.polls[capture_id] < self.polls_until_done:
            return 200, {"captureId": capture_id, "status": "PENDING"}
        if short:
            return 200, {
                "captureId": capture_id,
                "status": "REJECTED",
                "error": {"code": "ROUTE_TOO_SHORT", "message": "x"},
            }
        return 200, {
            "captureId": capture_id,
            "status": "SUCCEEDED",
            "result": {"capturedAreaM2": 89_777.8, "totalOwnedAreaM2": 89_777.8},
        }

    def territories(self):
        props = {
            "id": "pub1",
            "isMine": True,
            "colorIndex": 3,
            "areaM2": 1.0,
            "updatedAt": "x",
        }
        if "leak" in self.problems:
            props["playerId"] = "secret"
        if "id_mismatch" in self.problems:
            props["id"] = "other"
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "pub1",
                    "properties": props,
                    "geometry": {"type": "Polygon", "coordinates": SQUARE},
                }
            ],
        }


class FakeTime:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds_):
        self.now += seconds_

    def clock(self):
        return self.now


def run_with(api, **options):
    fake = FakeTime()
    lines = []
    report = smoke_test.run(
        api,
        TOKEN,
        now=NOW,
        sleep=fake.sleep,
        clock=fake.clock,
        report=smoke_test.Report(lines.append),
        **options,
    )
    return report, lines, fake


def test_all_checks_pass_against_a_correct_api():
    report, lines, _ = run_with(FakeApi())
    assert report.failures == 0, lines
    assert lines[-1] == "RESULT: ALL CHECKS PASSED"
    assert any("error code: ROUTE_TOO_SHORT" in line for line in lines)


def test_the_token_is_never_in_the_report():
    _, lines, _ = run_with(FakeApi())
    assert TOKEN not in "\n".join(lines)


def test_rejection_step_can_be_skipped():
    api = FakeApi()
    report, _, _ = run_with(api, with_rejection=False)
    assert report.failures == 0
    assert len(api.posts) == 1


def test_polling_waits_between_requests():
    _, _, fake = run_with(FakeApi(polls_until_done=4))
    assert fake.now >= 3 * smoke_test.POLL_SECONDS


def test_an_api_that_does_not_ask_for_a_login_is_reported():
    report, lines, _ = run_with(FakeApi(problems={"open"}))
    assert report.failures >= 1
    assert any(line.startswith("  FAIL POST without a token") for line in lines)
    assert "CHECKS FAILED" in lines[-1]


def test_a_capture_that_never_finishes_is_reported_after_two_minutes():
    report, lines, fake = run_with(FakeApi(problems={"stuck"}), with_rejection=False)
    assert report.failures >= 1
    assert any("FAIL the capture ends as SUCCEEDED" in line for line in lines)
    assert (
        smoke_test.POLL_LIMIT_SECONDS <= fake.now < smoke_test.POLL_LIMIT_SECONDS + 10
    )


def test_an_identifier_in_a_territory_is_reported():
    report, lines, _ = run_with(FakeApi(problems={"leak"}))
    assert report.failures >= 1
    assert any(
        "FAIL every feature has only the agreed properties" in line for line in lines
    )


def test_feature_id_must_equal_properties_id():
    report, _, _ = run_with(FakeApi(problems={"id_mismatch"}))
    assert report.failures >= 1


def test_a_refused_token_stops_the_run_early():
    fake = FakeTime()
    lines = []
    api = FakeApi()
    report = smoke_test.run(
        api,
        "another-token",
        now=NOW,
        sleep=fake.sleep,
        clock=fake.clock,
        report=smoke_test.Report(lines.append),
    )
    assert report.failures >= 1
    assert not any("Step 4" in line for line in lines)
    assert not any(call[1].startswith("/api/v1/captures/") for call in api.calls)
