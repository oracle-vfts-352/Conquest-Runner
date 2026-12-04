"""Make selected DynamoDB calls fail, to test retries.

FaultyClient wraps a real (moto) boto3 client. A call is passed on unchanged unless
the test asked for it to fail.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from botocore.exceptions import ClientError


def throttled(operation: str) -> Exception:
    """What DynamoDB says when it is overloaded. The worker must treat it as temporary."""
    return ClientError(
        {
            "Error": {
                "Code": "ProvisionedThroughputExceededException",
                "Message": "injected by the test",
            }
        },
        operation,
    )


class Faults:
    def __init__(self) -> None:
        self._plans: dict[str, tuple[Callable[[str], Exception], int | None]] = {}
        self._hooks: dict[str, list[Callable[[], None]]] = {}
        self.calls: dict[str, int] = {}

    def fail(
        self,
        operation: str,
        error: Callable[[str], Exception] = throttled,
        times: int | None = None,
    ) -> None:
        """Fail `operation` (for example "scan") `times` times, or always if None."""
        self._plans[operation] = (error, times)

    def before(self, operation: str, action: Callable[[], None]) -> None:
        """Run `action` once, just before the next call of `operation`.

        Used to let something else happen at an exact moment, for example to let
        the worker run between two steps of the API.
        """
        self._hooks.setdefault(operation, []).append(action)

    def clear(self) -> None:
        self._plans.clear()
        self._hooks.clear()

    def check(self, operation: str) -> None:
        self.calls[operation] = self.calls.get(operation, 0) + 1
        hooks = self._hooks.get(operation)
        if hooks:
            hooks.pop(0)()
        plan = self._plans.get(operation)
        if plan is None:
            return
        error, times = plan
        if times is not None:
            if times <= 0:
                return
            self._plans[operation] = (error, times - 1)
        raise error(operation)


class FaultyClient:
    def __init__(self, real: Any, faults: Faults) -> None:
        self._real = real
        self._faults = faults

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._real, name)
        if not callable(target):
            return target

        def call(*args: Any, **kwargs: Any) -> Any:
            self._faults.check(name)
            return target(*args, **kwargs)

        return call
