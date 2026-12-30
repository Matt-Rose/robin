"""How Claude is, from every real call to it, for the light on his back.

    claude = Watched(claude, senses.claude)     # and then use it like any other

Fine after a call that came to its end. In trouble after one that didn't, or that
somebody gave up because nothing had come for so long. Down once that has happened three
times running, or at once if no call can work: the key, the credit or a limit. A call
that was given up for any other reason says nothing.

**Each model is counted by itself, and the light shows the worst.** The checks are many
and quick, so a model that no answer comes from would hide behind another that's well.
One that hasn't been asked for a while says nothing any more.

Design: agent/README.md, "When something goes wrong".
"""

import asyncio
from collections.abc import AsyncGenerator, Callable, Generator
from contextlib import aclosing, contextmanager

from robin.agent.claude import Claude, End, Request, Unreachable
from robin.agent.models import Usage
from robin.agent.twice import Spare, either
from robin.between import Health, Trouble

AWHILE = 600.0  # s that a model's failures count. The one who dreams is asked at night
RUNNING = 3  # failures, and he's down. A guess
LONG = 3.0  # s without a word. Giving a call up after that says something. A guess
# With these no call can work until somebody has seen to it.
NEVER = Trouble.KEY, Trouble.CREDIT, Trouble.LIMIT


class Watched:
    def __init__(self, claude: Claude, tell: Callable[[Health], None]) -> None:
        self._claude, self._tell = claude, tell
        # Of each model, by its name: its failures running, and when the last one was.
        self._failed: dict[str, tuple[int, float]] = {}
        self._never = False  # no call can work, whichever model it's for
        self._last: Health | None = None

    def stream(self, r: Request) -> AsyncGenerator[str | End]:
        return self._watched(r, self._claude.stream(r))

    def twice(self, r: Request, spare: Spare) -> AsyncGenerator[str | End]:
        """Asked again if it's slow: twice.py. For the light it's one call."""
        return self._watched(r, either(lambda: self._claude.stream(r), spare))

    async def _watched(
        self, r: Request, stream: AsyncGenerator[str | End]
    ) -> AsyncGenerator[str | End]:
        with self._watching(r) as heard:
            async with aclosing(stream) as answer:
                async for x in answer:
                    heard()
                    if isinstance(x, End):
                        self._went(r, None)
                    yield x

    async def ask(self, r: Request) -> tuple[str, End]:
        with self._watching(r):
            answer = await self._claude.ask(r)
        self._went(r, None)
        return answer

    async def warm(self, r: Request) -> Usage:
        with self._watching(r):
            usage = await self._claude.warm(r)
        self._went(r, None)
        return usage

    @contextmanager
    def _watching(self, r: Request) -> Generator[Callable[[], None]]:
        clock = asyncio.get_running_loop().time
        since = clock()

        def heard() -> None:
            nonlocal since
            since = clock()

        try:
            yield heard
        except Unreachable as e:
            self._went(r, e.trouble)
            raise
        except asyncio.CancelledError, GeneratorExit:
            if clock() - since >= LONG:
                self._went(r, Trouble.BUSY)
            raise

    def _went(self, r: Request, trouble: Trouble | None) -> None:
        """Whenever it changes. The interface repeats it."""
        if trouble is Trouble.REQUEST:
            return  # that's this program's fault, and Claude is well
        now, name = asyncio.get_running_loop().time(), r.model.name
        self._never = trouble in NEVER
        if trouble is None:
            self._failed.pop(name, None)
        else:
            self._failed[name] = self._failed.get(name, (0, now))[0] + 1, now
        self._failed = {x: f for x, f in self._failed.items() if now - f[1] < AWHILE}
        worst = max((n for n, _ in self._failed.values()), default=0)
        health = Health.OK
        if self._never or worst >= RUNNING:
            health = Health.DOWN
        elif worst:
            health = Health.TROUBLE
        if health is not self._last:
            self._last = health
            self._tell(health)
