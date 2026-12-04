"""The two Lambdas and docs/API_CONTRACT.md must use the same words.

A code or status that one side invents and the other does not know would only show
up as a confusing answer in the app. These checks compare the names, not the flow.
"""

import re

import pytest

from support.sides import BACKEND

CONTRACT = BACKEND.parent / "docs" / "API_CONTRACT.md"
STATUSES = {"RECEIVED", "PENDING", "PROCESSING", "SUCCEEDED", "REJECTED", "FAILED"}


@pytest.fixture(scope="module")
def documented_codes():
    text = CONTRACT.read_text("utf-8")
    codes = set(re.findall(r"^\| `([A-Z][A-Z_]+)` \|", text, re.MULTILINE))
    assert "INVALID_REQUEST" in codes and "CAPTURE_PROCESSING_FAILED" in codes
    return codes


def test_every_worker_error_code_is_in_the_contract(worker_side, documented_codes):
    emitted = set(worker_side.validation.CONTRACT_CODE.values())
    emitted.add(worker_side.service.PROCESSING_FAILED)
    assert emitted - documented_codes == set()


def test_every_api_error_code_is_in_the_contract(api_side, documented_codes):
    codes = {
        value
        for name, value in vars(api_side.errors).items()
        if name.isupper() and isinstance(value, str) and value == name
    }
    assert codes
    assert codes - documented_codes == set()


def test_both_sides_know_the_same_statuses(api_side, worker_side):
    api = {
        getattr(api_side.ports, name)
        for name in STATUSES
        if hasattr(api_side.ports, name)
    }
    worker = {getattr(worker_side.ports, name) for name in STATUSES}
    assert api == worker == STATUSES
    assert worker_side.storage.ALL_STATUSES == STATUSES
