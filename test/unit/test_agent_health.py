"""The light on his back, from every real call to Claude: robin.agent.health."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import aclosing

import pytest
from agent_sim import done, run

from robin.agent.claude import End, Request, Unreachable
from robin.agent.health import AWHILE, LONG, RUNNING, Watched
from robin.agent.models import CHECK, MIND, Usage
from robin.between import Health, Trouble

REQUEST = Request(MIND, "", ())


class _Claude:
    """Fails with these, one after another, and then it's well."""

    def __init__(self, *fails: Trouble) -> None:
        self.fails = [*fails]
        self.takes = 0.0

    async def _call(self) -> None:
        await asyncio.sleep(self.takes)
        if self.fails:
            raise Unreachable(self.fails.pop(0), False)

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        yield "Hello."
        await self._call()
        yield done("Hello.")

    async def ask(self, r: Request) -> tuple[str, End]:
        await self._call()
        return "", done("")

    async def warm(self, r: Request) -> Usage:
        await self._call()
        return Usage()


async def _stream(claude: Watched) -> None:
    async with aclosing(claude.stream(REQUEST)) as answer:
        async for _ in answer:
            pass


CALLS: list[Callable[[Watched], Awaitable[object]]] = [
    _stream,
    lambda c: c.ask(REQUEST),
    lambda c: c.warm(REQUEST),
]


def told(claude: _Claude, what: Callable[[Watched], Awaitable[None]]) -> list[Health]:
    got: list[Health] = []
    run(what(Watched(claude, got.append)))  # pyright: ignore[reportArgumentType]
    return got


async def _tries(call: Callable[[Watched], Awaitable[object]], c: Watched) -> bool:
    try:
        await call(c)
    except Unreachable:
        return False
    return True


@pytest.mark.parametrize("call", CALLS)
def test_each_way_of_asking_counts(
    call: Callable[[Watched], Awaitable[object]],
) -> None:
    async def f(c: Watched) -> None:
        assert [await _tries(call, c) for _ in range(RUNNING + 2)] == [
            *[False] * RUNNING,
            *[True] * 2,
        ]

    fails = _Claude(*[Trouble.NETWORK] * RUNNING)
    assert told(fails, f) == [Health.TROUBLE, Health.DOWN, Health.OK]


@pytest.mark.parametrize("why", [Trouble.KEY, Trouble.CREDIT, Trouble.LIMIT])
def test_with_these_hes_down_at_once(why: Trouble) -> None:
    async def f(c: Watched) -> None:
        await _tries(CALLS[1], c)

    assert told(_Claude(why), f) == [Health.DOWN]


def test_a_mistake_of_his_own_says_nothing_of_claude() -> None:
    async def f(c: Watched) -> None:
        await _tries(CALLS[1], c)

    assert told(_Claude(Trouble.REQUEST), f) == []


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
    ("after", "then"), [(LONG + 0.1, [Health.TROUBLE]), (LONG - 0.1, [])]
)
def test_giving_up_says_something_only_after_a_while(
    call: Callable[[Watched], Awaitable[object]], after: float, then: list[Health]
) -> None:
    async def f(c: Watched) -> None:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(after):
                await call(c)

    slow = _Claude()
    slow.takes = 60
    assert told(slow, f) == then


def test_he_isnt_slow_while_words_come() -> None:
    class Talks(_Claude):
        async def stream(self, r: Request) -> AsyncGenerator[str | End]:
            for _ in range(9):
                await asyncio.sleep(LONG - 1)
                yield "Hello."

    async def f(c: Watched) -> None:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(3 * LONG):
                await _stream(c)

    assert told(Talks(), f) == []


def test_a_quick_check_doesnt_hide_that_he_gets_no_answers() -> None:
    class NoMind(_Claude):
        async def ask(self, r: Request) -> tuple[str, End]:
            if r.model == MIND:
                raise Unreachable(Trouble.NETWORK, False)
            return "", done("")

    async def f(c: Watched) -> None:
        for _ in range(RUNNING):
            await _tries(lambda c: c.ask(REQUEST), c)
            await c.ask(Request(CHECK, "", ()))
        await asyncio.sleep(AWHILE + 1)  # nobody has asked it anything since
        await c.ask(Request(CHECK, "", ()))

    assert told(NoMind(), f) == [Health.TROUBLE, Health.DOWN, Health.OK]
