"""The two Lambda folders must not leak into each other inside the test process."""

import ast
import sys

import pytest

from support.sides import BACKEND


def test_clashing_modules_are_different_objects(api_side, worker_side):
    assert api_side.config is not worker_side.config
    assert api_side.ports is not worker_side.ports
    assert hasattr(api_side.config, "MAX_MESSAGE_BYTES")
    assert hasattr(worker_side.config, "MAX_TRANSACTION_ACTIONS")


def test_sys_modules_is_left_as_it_was(api_side, worker_side):
    for name in ("capture_lambda", "service", "storage"):
        assert name not in sys.modules
    for name in ("config", "ports"):
        module = sys.modules.get(name)
        assert module is None or not str(getattr(module, "__file__", "")).startswith(
            str(BACKEND)
        )


@pytest.mark.parametrize("folder", ["api", "worker"])
def test_no_local_imports_inside_functions(folder):
    """A local import inside a function is resolved when the function runs, when the
    other side's module may be the one in sys.modules. support/sides.py only works
    while the top-level imports are the only local imports."""
    local = {file.stem for file in (BACKEND / folder).glob("*.py")}
    offenders = []
    for file in sorted((BACKEND / folder).glob("*.py")):
        tree = ast.parse(file.read_text("utf-8-sig"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.ImportFrom) and node.module in local:
                    offenders.append(f"{file.name}: from {node.module}")
                if isinstance(node, ast.Import):
                    offenders += [
                        f"{file.name}: import {alias.name}"
                        for alias in node.names
                        if alias.name in local
                    ]
    assert offenders == []
