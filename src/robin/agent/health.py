"""How Claude is, from every real call to it, for the light on his back.

    claude = Watched(claude, senses.claude)     # and then use it like any other

Fine after a call that came to its end. In trouble after one that didn't, or that
somebody gave up because nothing had come for so long. Down once that has happened three
times running, or at once if no call can work: the key, the credit or a limit. A call
that was given up for any other reason says nothing. Design: agent/README.md, "When
something goes wrong".
"""

import asyncio
from collections.abc import AsyncGenerator, Callable, Generator
from contextlib import aclosing, contextmanager

from robin.agent.claude import Claude, End, Request, Unreachable
from robin.agent.models import Usage
from robin.between import Health, Trouble

RUNNING = 3  # failures, and he's down. A guess
LONG = 3.0  # s without a word. Giving a call up after that says something. A guess
# With these no call can work until somebody has seen to it.
NEVER = Trouble.KEY, Trouble.CREDIT, Trouble.LIMIT


class Watched:
    def __init__(self, claude: Claude, tell: Callable[[Health], None]) -> None:
        self._claude, self._tell = claude, tell
        self._failed = 0  # running
        self._last: Health | None = None

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        with self._watching() as heard:
            async with aclosing(self._claude.stream(r)) as answer:
                async for x in answer:
                    heard()
                    if isinstance(x, End):
                        self._went(None)
                    yield x

    async def ask(self, r: Request) -> tuple[str, End]:
        with self._watching():
            answer = await self._claude.ask(r)
        self._went(None)
        return answer

    async def warm(self, r: Request) -> Usage:
        with self._watching():
            usage = await self._claude.warm(r)
        self._went(None)
        return usage

    @contextmanager
    def _watching(self) -> Generator[Callable[[], None]]:
        clock = asyncio.get_running_loop().time
        since = clock()

        def heard() -> None:
            nonlocal since
            since = clock()

        try:
            yield heard
        except Unreachable as e:
            self._went(e.trouble)
            raise
        except asyncio.CancelledError, GeneratorExit:
            if clock() - since >= LONG:
                self._went(Trouble.BUSY)
            raise

    def _went(self, trouble: Trouble | None) -> None:
        """Whenever it changes. The interface repeats it."""
        if trouble is Trouble.REQUEST:
            return  # that's this program's fault, and Claude is well
        self._failed = 0 if trouble is None else self._failed + 1
        now = Health.OK
        if trouble in NEVER or self._failed >= RUNNING:
            now = Health.DOWN
        elif self._failed:
            now = Health.TROUBLE
        if now is not self._last:
            self._last = now
            self._tell(now)
