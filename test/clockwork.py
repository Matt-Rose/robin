"""Time for the tests of the program on the Mac: it costs nothing to wait."""

import asyncio
import selectors
import time
from collections.abc import Callable, Coroutine
from concurrent.futures import Executor
from datetime import datetime, timedelta, timezone
from typing import Any

START = datetime(2026, 5, 4, 15, 30, tzinfo=timezone(timedelta(hours=3)))


class Stuck(Exception):
    """Nothing is going to happen, ever."""


class Loop(asyncio.SelectorEventLoop):
    """Time passes only when there's nothing left to do, and then at once. But while a
    real thread is busy with something, it passes as it really does: otherwise whoever
    waits a second for that thread would have given up in a moment."""

    def __init__(self) -> None:
        self.at = 0.0
        self.outside = 0  # threads that are busy
        loop = self

        class Selector(selectors.DefaultSelector):
            def select(self, timeout: float | None = None) -> Any:
                if loop.outside:
                    began = time.monotonic()
                    found = super().select(timeout)
                    loop.at += time.monotonic() - began
                    return found
                if timeout is None:
                    raise Stuck
                loop.at += max(timeout, 0)
                return super().select(0)

        super().__init__(Selector())

    def time(self) -> float:
        return self.at

    def run_in_executor[*Ts, T](
        self, executor: Executor | None, func: Callable[[*Ts], T], *args: *Ts
    ) -> asyncio.Future[T]:
        def back(_: object) -> None:
            self.outside -= 1

        job = super().run_in_executor(executor, func, *args)
        self.outside += 1
        job.add_done_callback(back)
        return job

    async def shutdown_default_executor(self, timeout: float | None = None) -> None:
        self.outside += 1
        try:
            await super().shutdown_default_executor(timeout)
        finally:
            self.outside -= 1


def run[T](what: Coroutine[Any, Any, T]) -> T:
    with asyncio.Runner(loop_factory=Loop) as r:
        return r.run(what)
