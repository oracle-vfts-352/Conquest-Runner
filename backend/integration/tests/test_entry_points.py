"""The Lambda entry points named in the template."""

import pytest

from support import routes
from support.api import ApiClient
from support.players import PLAYER_A


def test_the_api_entry_point_is_wired_to_the_capture_code(
    api_side, aws, monkeypatch, now
):
    """The template runs `handler.lambda_handler` from backend/api. That file belongs
    to the technical lead and lives on feature/api-health-check. It must pass the
    event on to capture_lambda. On a branch where the file is still empty this test
    is skipped, and the other tests call capture_lambda.lambda_handler directly."""
    entry = getattr(api_side.handler, "lambda_handler", None)
    if entry is None:
        pytest.skip("backend/api/handler.py has no lambda_handler on this branch")
    monkeypatch.setenv("CAPTURE_QUEUE_URL", aws.queue_url)
    monkeypatch.setenv("CAPTURES_TABLE_NAME", aws.table_name)
    api_side.capture_lambda.reset_service()
    try:
        client = ApiClient(entry, PLAYER_A)
        assert client.request("GET", "/api/v1/health", sub=None)[0] == 200
        status, _ = client.submit(routes.square(now))
        assert status == 202
        assert aws.counts(aws.queue_url) == (1, 0)
    finally:
        api_side.capture_lambda.reset_service()


def test_the_worker_entry_point_exists(worker_side):
    assert callable(worker_side.handler.lambda_handler)


def test_the_worker_rejects_an_event_that_is_not_from_sqs(worker_side):
    with pytest.raises(TypeError):
        worker_side.handler.lambda_handler({"not": "sqs"}, None)
