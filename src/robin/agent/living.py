"""His life in his bodies. What the interface tells him goes to his mind, and what his
mind answers goes to his mouth, until he's stopped.

    await live(mind, mouth, senses, limit=None, leave=lambda: False)

The news is read in a task of its own, and he answers in another. So a call by name, or
somebody who goes on speaking, ends an answer that's still on its way. Design:
agent/README.md, "One turn".
"""

import asyncio
from collections.abc import Callable, Sequence

from robin.agent.mind import Cut, Mind
from robin.between import (
    Battery,
    Gone,
    Mouth,
    Said,
    Senses,
    Spoken,
    Then,
    Unwell,
    Woken,
)

LOOK = 15.0  # s between two looks at whether an adult has turned him off


async def live(
    mind: Mind,
    mouth: Mouth,
    senses: Senses,
    limit: float | None = None,  # s, for a child who's trying him
    leave: Callable[[], bool] | None = None,  # has an adult turned him off?
) -> None:
    """Until `senses` stops, or he stops it: because the time is up, or an adult has
    turned him off. What breaks in his mind ends it too, and is raised."""
    life = _Life(mind, mouth, senses)
    try:
        senses.at_once(life.at_once)
        await mind.begin()
        async with asyncio.TaskGroup() as g:
            life.group = g
            ending = g.create_task(life.ends(limit, leave))
            await life.reads()
            ending.cancel()
    except BaseExceptionGroup as e:
        raise _first(e) from None
    finally:
        life.too_late()
        try:
            await mind.close()
        finally:  # what came meanwhile, which is looked at when he starts again
            life.too_late()


def _first(e: BaseException) -> BaseException:
    while isinstance(e, BaseExceptionGroup):
        some: Sequence[BaseException] = e.exceptions
        e = some[0]
    return e


class _Life:
    def __init__(self, mind: Mind, mouth: Mouth, senses: Senses) -> None:
        self._mind, self._mouth, self._senses = mind, mouth, senses
        self.group: asyncio.TaskGroup | None = None
        self._answering: asyncio.Task[None] | None = None
        self._awake = False  # is one of his bodies?
        self._leaving = False  # is he about to stop for good?
        self._told: Said | None = None  # and his mind hasn't got it yet

    def at_once(self, words: str) -> bool:
        """Once he's leaving his wheels still stop, but nothing cuts off his last words:
        they may be where to find help."""
        return self._mind.at_once(words) and not self._leaving

    async def reads(self) -> None:
        async for one in self._senses.news():
            match one:
                case Woken():
                    await self._drop(Cut.CALLED)
                    self._awake = True
                    self._mind.comes_to(one.body)
                    self._senses.stays(True)
                    await self._mind.wake()
                case Said():
                    self._told = one
                    hushed = self._mind.obeys(one)
                    await self._drop(Cut.HUSHED if hushed else Cut.THEY_SPOKE)
                    if self._leaving:
                        self._gives_up(one)
                        continue
                    assert self.group is not None
                    self._answering = self.group.create_task(self._answer(one))
                    # It's in the record before anything else can happen: what comes
                    # next may be here already, and stop this before it has begun.
                    await asyncio.sleep(0)
                    if self._told is one:  # he was turned off before it could begin
                        self._gives_up(one)
                case Spoken():
                    self._mind.spoken(one)
                case Gone():
                    await self._drop(Cut.WENT)
                    self._awake = False
                    self._mind.gone(one.how)
                case Battery():
                    if not self._awake:  # so his mouth is wherever this one is
                        self._mind.comes_to(one.body)
                    self._mind.battery(one.body, one, self._senses.talking)
                case Unwell():
                    self._mind.unwell(one)
        await self._drop(Cut.WENT)

    def too_late(self) -> None:
        """He's stopped, and gets no answer to anybody any more. But whoever has just
        spoken may be in trouble, so his mind still gets what it hasn't had: what was in
        hand when he was stopped, and whatever the interface has."""
        if self._told is not None:
            self._gives_up(self._told)
        for one in self._senses.unread():
            self._gives_up(one)

    def _gives_up(self, said: Said) -> None:
        self._told = None
        self._mind.too_late(said)

    async def _answer(self, said: Said) -> None:
        self._told = None  # `hear` has it in the record before it waits for anything
        then = await self._mind.hear(said)
        self._mouth.ask()
        if then is not Then.AWAKE:
            self._senses.stays(False)

    async def _drop(self, why: Cut) -> None:
        """No more of the answer that's on its way. What his mouth has already is the
        interface's to stop, and it has."""
        task, self._answering = self._answering, None
        if task is None or task.done():
            return
        self._mind.cut(why)
        task.cancel()
        await asyncio.wait([task])

    async def ends(self, limit: float | None, leave: Callable[[], bool] | None) -> None:
        clock = asyncio.get_running_loop().time
        by = None if limit is None else clock() + limit
        if by is None and leave is None:
            return
        while leave is None or not leave():
            left = LOOK if by is None else min(LOOK, by - clock())
            if left <= 0:
                break
            await asyncio.sleep(left)
        up = by is not None and clock() >= by
        self._leaving = True
        await self._drop(Cut.WENT)
        self._mouth.hush()  # or a long story would come first
        if up:
            await self._mind.time_is_up()
        else:
            await self._mind.goes()
        self._mouth.ask()
        self._senses.stays(False)
        await self._senses.stop()
