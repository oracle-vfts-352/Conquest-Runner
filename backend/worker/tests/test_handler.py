"""Tests for the Lambda entry point. No AWS, no network."""

import pytest

import handler
from config import TABLE_NAME_ENV
from ports import StorageUnavailableError
from service import Outcome


class FakeService:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.bodies = []

    def handle(self, body):
        self.bodies.append(body)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture(autouse=True)
def clean_service():
    handler.reset_service()
    yield
    handler.reset_service()


def use(monkeypatch, service):
    monkeypatch.setattr(handler, "_service", service)


def event(*bodies):
    return {"Records": [{"body": body} for body in bodies]}


def test_all_messages_deleted_returns_normally(monkeypatch):
    service = FakeService([Outcome(True, "succeeded"), Outcome(True, "already_final")])
    use(monkeypatch, service)
    assert handler.lambda_handler(event("a", "b"), None) == {"processed": 2}
    assert service.bodies == ["a", "b"]


def test_kept_message_fails_the_invocation(monkeypatch):
    use(monkeypatch, FakeService([Outcome(False, "lease_held")]))
    with pytest.raises(handler.RetryLater):
        handler.lambda_handler(event("a"), None)


def test_storage_error_fails_the_invocation_but_other_records_still_run(monkeypatch):
    service = FakeService([StorageUnavailableError("down"), Outcome(True, "succeeded")])
    use(monkeypatch, service)
    with pytest.raises(handler.RetryLater):
        handler.lambda_handler(event("a", "b"), None)
    assert service.bodies == ["a", "b"]


def test_error_text_is_not_logged_or_raised_with_message_content(monkeypatch, caplog):
    use(monkeypatch, FakeService([RuntimeError("secret 35.1,135.2")]))
    with pytest.raises(handler.RetryLater) as caught:
        handler.lambda_handler(event("a"), None)
    assert "secret" not in str(caught.value)
    assert "secret" not in caplog.text


@pytest.mark.parametrize("bad_event", [None, {}, {"Records": "x"}, []])
def test_event_without_records_is_an_error(monkeypatch, bad_event):
    use(monkeypatch, FakeService([]))
    with pytest.raises(TypeError):
        handler.lambda_handler(bad_event, None)


def test_record_without_a_body_is_passed_as_none(monkeypatch):
    service = FakeService([Outcome(False, "unreadable_keep")])
    use(monkeypatch, service)
    with pytest.raises(handler.RetryLater):
        handler.lambda_handler({"Records": [{}]}, None)
    assert service.bodies == [None]


def test_build_service_needs_the_table_name():
    with pytest.raises(handler.ConfigurationError) as caught:
        handler.build_service({}, lambda name: object())
    assert TABLE_NAME_ENV in str(caught.value)


def test_build_service_creates_a_dynamodb_client():
    names = []

    def factory(name):
        names.append(name)
        return object()

    assert handler.build_service({TABLE_NAME_ENV: "my-table"}, factory) is not None
    assert names == ["dynamodb"]


def test_get_service_is_created_once(monkeypatch):
    monkeypatch.setenv(TABLE_NAME_ENV, "my-table")
    monkeypatch.setattr(handler, "_default_client_factory", lambda name: object())
    first = handler.get_service()
    assert handler.get_service() is first
