"""Time for the tests of the program on the Mac: it costs nothing to wait."""

import asyncio
import selectors
from collections.abc import Coroutine
from datetime import datetime, timedelta, timezone
from typing import Any

START = datetime(2026, 5, 4, 15, 30, tzinfo=timezone(timedelta(hours=3)))


class Stuck(Exception):
    """Nothing is going to happen, ever."""


class Loop(asyncio.SelectorEventLoop):
    """Time passes only when there's nothing left to do, and then at once."""

    def __init__(self) -> None:
        self.at = 0.0
        loop = self

        class Selector(selectors.DefaultSelector):
            def select(self, timeout: float | None = None) -> Any:
                if timeout is None:
                    raise Stuck
                loop.at += max(timeout, 0)
                return super().select(0)

        super().__init__(Selector())

    def time(self) -> float:
        return self.at


def run[T](what: Coroutine[Any, Any, T]) -> T:
    with asyncio.Runner(loop_factory=Loop) as r:
        return r.run(what)
