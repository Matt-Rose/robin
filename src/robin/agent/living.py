"""His life in his bodies. What the interface tells him goes to his mind, and what his
mind answers goes to his mouth, until he's stopped.

    await live(mind, mouth, senses, limit=None, leave=lambda: False)

The news is read in a task of its own, and he answers in another. So a call by name, or
somebody who goes on speaking, ends an answer that's still on its way.

**"Goodbye" or "stop" in the middle of his answer,** step by step, because it goes
through four files:

1. The interface knows the words, and asks `at_once` here, hush.py's rule: is that all
   that was said? Then his voice stops at once, unless it was his own that it heard.
2. The same words come as a `Said`. `_to_him` has the mind judge them again (`obeys`),
   and `_drop` ends the answer that was on its way. What nobody heard is in the record.
3. `Mind.hear` sees that it's a goodbye, and asks no Claude. It waits until they can't
   be going on with "… and I'm hurt", says the fixed line, and where to find help if
   anybody still has to hear that. Then he sleeps. After "stop" he says nothing.

Design:
agent/README.md, "One turn" and "In his body".
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import replace

from robin.agent.mind import Cut, Mind
from robin.between import (
    Battery,
    Gone,
    LessonOver,
    Mouth,
    Said,
    Senses,
    Spoken,
    Then,
    Unwell,
    Woken,
)

LOOK = 15.0  # s between two looks at whether an adult has turned him off
SOON = 0.05  # s between two looks at whether nobody in a lesson was in trouble
# s that it may take to know that, of a sentence that's only repeated. Most take less
# than one. Whoever may be in trouble then has his answer as soon as anybody.
PATIENCE = 1.5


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
        self._not_had: list[Said] = []  # by his mind, yet
        self._newest = 0  # the number of what was said last
        # What only repeats a sentence of his, in a lesson, while somebody looks at it.
        self._repeats: dict[asyncio.Task[None], Said] = {}
        # The last thing that was said, if it was one of those.
        self._left: asyncio.Task[None] | None = None
        # Has his mind had something else since, that was said before that?
        self._overtaken = False
        self._one_by_one = asyncio.Lock()  # goes to his mind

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
                    await self._said(one)
                case LessonOver():
                    assert self.group is not None
                    self.group.create_task(self._lesson_over(one))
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

    async def _said(self, one: Said) -> None:
        if one.again and (self._left or self._overtaken):
            # His mind has never had the half of it, or something else since. So to him
            # nothing is said again.
            one = replace(one, again=False)
            if self._left:
                self._left.cancel()
                self._repeats.pop(self._left, None)
        self._left, self._overtaken, self._newest = None, False, one.number
        more = one.again or self._leaving or self._mind.is_enough(one.words)
        if not one.repeats or more:
            await self._to_him(one)
            return
        assert self.group is not None
        self._left = self.group.create_task(self._only_repeats(one))
        self._repeats[self._left] = one

    async def _only_repeats(self, one: Said) -> None:
        """It's left at that only if nobody can be in trouble. If nobody knows that soon
        enough, he answers it as he does anything else, and the look goes on."""
        assert self.group is not None
        look = self.group.create_task(self._mind.only_repeats(one))
        await asyncio.wait([look], timeout=PATIENCE)
        me = asyncio.current_task()
        assert me is not None
        if look.done() and look.result():
            del self._repeats[me]
            if self._left is me and (self._answering is None or self._answering.done()):
                self._mouth.ask()  # or the lesson would wait for an answer to it
            return
        if self._left is me:
            self._left = None
        await self._to_him(one, me)

    async def _to_him(
        self, one: Said, looked: asyncio.Task[None] | None = None
    ) -> None:
        if looked is not None:
            del self._repeats[looked]
            if one.number != self._newest:
                # Something was said meanwhile. That can wait, and this can't. But his
                # mouth takes an answer only to what was said last.
                one = replace(one, number=self._newest)
                self._overtaken = True
        self._not_had.append(one)
        async with self._one_by_one:
            hushed = self._mind.obeys(one)
            await self._drop(Cut.HUSHED if hushed else Cut.THEY_SPOKE)
            if self._leaving:
                self._gives_up(one)
                return
            assert self.group is not None
            self._answering = self.group.create_task(self._answer(one))
            # It's in the record before anything else can happen: what comes next may
            # be here already, and stop this before it has begun.
            await asyncio.sleep(0)
            if any(x is one for x in self._not_had):
                self._gives_up(one)  # he was turned off before it could begin

    async def _lesson_over(self, lesson: LessonOver) -> None:
        """Not while somebody in it may be in trouble, as far as anybody knows: then
        nothing of it is kept, and he doesn't talk over them."""
        while self._repeats or self._not_had or self._mind.looking:
            await asyncio.sleep(SOON)
        self._mind.lesson_over(lesson)

    def too_late(self) -> None:
        """He's stopped, and gets no answer to anybody any more. But whoever has just
        spoken may be in trouble, so his mind still gets what it hasn't had: what was in
        hand when he was stopped, and whatever the interface has."""
        for one in (*self._not_had, *self._repeats.values(), *self._senses.unread()):
            self._gives_up(one)
        self._repeats.clear()

    def _gives_up(self, said: Said) -> None:
        self._has_had(said)
        self._mind.too_late(said)

    def _has_had(self, said: Said) -> None:
        self._not_had = [x for x in self._not_had if x is not said]

    async def _answer(self, said: Said) -> None:
        self._has_had(said)  # `hear` has it in the record before it waits for anything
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
        await self._senses.stop(off=not up)
