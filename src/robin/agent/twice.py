"""Asking Claude the same a second time, if nothing has come of the first for a while.
Whichever speaks first is his answer, and nobody ever sees a word of the other.

    async for x in either(lambda: claude.stream(request), spare): ...

Slow answers mostly come of bad luck on the way or at Anthropic's end, so a second try
helps where a quicker Claude wouldn't. Design: agent/README.md, "Delay".

**The other isn't cut off, but read to its end,** unless he stops. What Claude has begun
is paid for either way, and nobody learns how much if it's cut off: then it has to count
at its worst, which is some fifteen times what an answer costs. A day of those would use
up his money. Only one is ever read like that: until it's over, nothing is asked twice.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing, suppress
from dataclasses import dataclass

from robin.agent.claude import End, Unreachable

UNUSED = 20.0  # s that it's read for. A whole answer takes about five

type Stream = AsyncGenerator[str | End]


@dataclass(frozen=True)
class Spare:
    after: float  # s without a word before the same is asked again
    may: Callable[[], bool]  # is there room for it? If so, it counts as asked
    # What became of the one that wasn't used. Never called if it's cut off.
    ended: Callable[[End | Unreachable], None]
    going: set[asyncio.Task[None]]  # those that are still being read


class _Try:
    """One of the two. It's read whether or not anybody wants it yet."""

    def __init__(self, stream: Stream) -> None:
        self.things: asyncio.Queue[str | End | Exception | None] = asyncio.Queue()
        self.last: End | Unreachable | None = None
        # Has it said anything? False: it broke, or was over, before it did.
        self.spoke: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.reading = asyncio.create_task(self._read(stream))

    async def _read(self, stream: Stream) -> None:
        try:
            async with aclosing(stream) as pieces:
                async for x in pieces:
                    if isinstance(x, End):
                        self.last = x
                    self._comes(x, True)
            self._comes(None, False)
        except Exception as e:  # whoever reads his answer gets it
            if isinstance(e, Unreachable):
                self.last = e
            self._comes(e, False)

    def _comes(self, x: str | End | Exception | None, spoke: bool) -> None:
        self.things.put_nowait(x)
        if not self.spoke.done():
            self.spoke.set_result(spoke)

    async def rest(self) -> Stream:
        while (x := await self.things.get()) is not None:
            if isinstance(x, Exception):
                raise x
            yield x

    async def stop(self) -> None:
        self.reading.cancel()
        await asyncio.wait([self.reading])


async def either(ask: Callable[[], Stream], spare: Spare) -> Stream:
    """As if it had been asked once. If neither can be reached, that's raised."""
    tries = [_Try(ask())]
    try:
        his = await _first(tries, ask, spare)
        for other in tries:
            if other is not his:
                _reads(other, spare)
        tries = [his]
        async with aclosing(his.rest()) as pieces:
            async for x in pieces:
                yield x
    finally:
        for x in tries:
            await x.stop()


async def _first(tries: list[_Try], ask: Callable[[], Stream], spare: Spare) -> _Try:
    """To say anything. If one breaks before that, it's up to the other."""
    clock = asyncio.get_running_loop().time
    by: float | None = clock() + spare.after
    while True:
        for x in tries:
            if x.spoke.done() and x.spoke.result():
                return x
        silent = [x.spoke for x in tries if not x.spoke.done()]
        if not silent:
            return tries[-1]
        if by is not None and clock() >= by:
            by = None
            if not spare.going and spare.may():
                tries.append(_Try(ask()))
            continue
        left = None if by is None else by - clock()
        await asyncio.wait(silent, timeout=left, return_when=asyncio.FIRST_COMPLETED)


def _reads(other: _Try, spare: Spare) -> None:
    async def to_its_end() -> None:
        # If this is stopped, or that takes for ever, that's cut off too.
        with suppress(TimeoutError):
            async with asyncio.timeout(UNUSED):
                await other.reading
        if other.last is not None:
            spare.ended(other.last)

    task = asyncio.create_task(to_its_end())
    spare.going.add(task)
    task.add_done_callback(spare.going.discard)
