"""His ears, voice and eyes, for his mind to use: what `Senses` in between.py says.

    senses = HisSenses(parts, files, bodies, looks, made, post)
    mouth = senses.mouth(signed, names)         # what the mind says things through
    async with asyncio.TaskGroup() as g:
        g.create_task(senses.run(mac.next))     # until senses.stop()
        async for news in senses.news(): ...    # the mind

Everything comes from outside: the clock, the folder, the models, the bodies. So another
program can start all of it, and a test can run it in no time.

**What it does by itself,** whether or not there's a conversation: answers each body's
updates and battery, keeps the list of what's wrong with them, and times the connection.
If he has legs (legs.py), whatever a body says of its wheels goes to them, and his name
stops them before anybody else hears of it. A stop in words goes to the mind's rule
(`at_once`) as soon as it's understood, also in the middle of an answer.

**What it promises the mind,** about order, is in `Senses.news`. What was heard waits in
`_later` until all that he was saying has been settled, and then goes on.

It decides nothing about what's said. No sound and no picture is written down, and the
only picture that leaves here is a still that the mind asked for. His video is looked at
here, for who is where (eyes.py), and dropped.
"""

import asyncio
import math
import re
from collections import deque
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Collection,
    Mapping,
    Sequence,
)
from contextlib import AsyncExitStack, asynccontextmanager, closing, nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Protocol

from robin.between import (
    PERSON,
    QUIET,
    Battery,
    Fault,
    Gone,
    Health,
    How,
    Lately,
    Learning,
    LessonOver,
    News,
    NoStill,
    Part,
    Post,
    Said,
    Senses,
    Signs,
    Speaker,
    Step,
    Still,
    TodaysVoice,
    Unwell,
    Visitor,
    Went,
    Why,
    Woken,
)
from robin.body import wire
from robin.body.gate import Picture
from robin.body.mac import Connected
from robin.interface.asked import Stills
from robin.interface.company import NOW, Company, Talk
from robin.interface.eyes import Eyes
from robin.interface.glance import Glance
from robin.interface.hearing import Utterance
from robin.interface.kept import open_kept
from robin.interface.learnt import Likened, Numbers
from robin.interface.legs import STEP, HisLegs
from robin.interface.lens import Lens
from robin.interface.lessons import Lessons, Read, sounds_like
from robin.interface.lines import Made
from robin.interface.link import EVERY, Link
from robin.interface.reins import Reins
from robin.interface.repeating import THANKS, Repeating
from robin.interface.say import AGAIN, PACE, Aloud, Apart, Speaks
from robin.interface.stills import size
from robin.interface.todays_voices import Today
from robin.interface.together import Likes, Who, judge
from robin.interface.turns import Turns
from robin.interface.visitors import Kept
from robin.interface.whose_voice import ENOUGH, Shelf, Voice

STAY, STAYS = 10.0, 30.0  # s between two, and what each one buys: the most that it can
HEALTHY = 540.0  # s between two of Claude's health. A body believes one for 15 minutes
LOOK = 60.0  # s between two looks at his updates
PATIENCE = 10.0  # s that the mind may take over one piece of news
LONGEST = 30.0  # s that `stop` waits for him to finish
ARRIVES = 0.3  # s. Hanging up throws away what's still on its way
NECK = 120.0  # degrees that it turns to each side
LEVEL = -10.0  # of nod. His eyes are tipped up by as much, and the floor matters here
# Degrees of nod, tilt and turn from where his head should be. Its weight pulls the nod
# 2 down in simulation, and on a real neck it may be more.
THERE = 4.0, 4.0, 2.0
STUCK = 1.0  # s without any movement, and his head comes no nearer
LOOKS_BACK = 4.0  # s after a picture, unless he takes another
SAME_SHAPE = 0.01  # of how wide a picture is for its height
NAME = re.compile(r"\brob[iy]n\b", re.IGNORECASE)


class Hears(Protocol):
    """robin.interface.hearing.Hearing, or a pretend one."""

    @property
    def talking(self) -> bool: ...
    @property
    def may_go_on(self) -> bool: ...

    compares: bool  # is there anybody to compare a voice with?

    def hear(self, piece: wire.Sound) -> list[Utterance]: ...
    def forget(self) -> None: ...


@dataclass(frozen=True)
class Sight:
    """What looks at his video, and how each body's eyes see."""

    # glance.Looking. True: it's to make numbers of each face too
    load: Callable[[], Callable[[bytes, bool], Glance | None]]
    apart: Apart
    lenses: Callable[[str], Mapping[wire.Eye, Lens]]  # by the name of a body


@dataclass(frozen=True)
class Parts:
    """What may crash, or take a while, and how it's done."""

    ears: Callable[[], Hears]  # makes one. It takes seconds
    voice: Callable[[], Speaks]
    shrink: Callable[[bytes, bool], bytes]  # a still, and whether it's to be read
    apart_ears: Apart  # each in a thread of its own
    apart_voice: Apart
    apart_eyes: Apart
    clock: Callable[[], float]  # s, from anywhere. It never goes back
    now: Callable[[], datetime]
    crashed: Callable[[BaseException], None]  # for the log
    sight: Sight | None = None  # None: nobody looks at his video


@dataclass
class _Heard:
    """Words that the mind hasn't been given yet."""

    said: Said
    ended: float
    direction: float | None


def _speaker(who: Who) -> Speaker:
    """Whoever he doesn't know is somebody, and that's certain."""
    if who.person is None:
        return Speaker(PERSON, 1.0)
    return Speaker(who.person, who.sure, who.both)


class HisSenses(Senses, Learning):
    def __init__(
        self,
        parts: Parts,
        folder: Path,  # where the record is
        bodies: Collection[str],  # all that may call
        looks: Mapping[str, wire.Look],
        made: Mapping[str, Made],  # his fixed lines, by their words
        post: Post,
        legs: HisLegs | None = None,
        lessons: Lessons | None = None,  # for the adults' voices
        known: Shelf | None = None,  # None: the mind isn't told whose voice it was
        today: Today | None = None,  # None: nor which of today's voices
        faces: Likened | None = None,  # None: nor whose face he sees
        children: Collection[str] = (),  # the names of those in the household
        visitors: Kept | None = None,  # None: he learns no visitor
    ) -> None:
        self._parts, self._folder = parts, folder
        self._lessons, self._known, self._today = lessons, known, today
        self._visitors = visitors
        # Whom he's learning now: a visitor's number, or None for whoever began it on
        # the page.
        self._lesson: tuple[int | None, Repeating] | None = None
        self._children = frozenset(children)
        self._company = Company(faces, self._young) if faces else None
        self._names, self._looks, self._made = sorted(bodies), looks, made
        self._post = post
        self._files = open_kept(folder, parts.now)
        self._links = {
            n: Link(n, folder / "link", parts.clock, parts.now) for n in self._names
        }
        self._bodies: dict[str, Connected] = {}  # those that are connected
        self._here: Connected | None = None  # the one that's awake
        self._speaks: Connected | None = None  # the one that he speaks through
        self._news: asyncio.Queue[News | None] = asyncio.Queue()
        self._later: deque[_Heard | Gone] = deque()
        self._waits, self._left = False, float("-inf")  # the mind, for news
        self._stays = self._sleep = False  # a conversation, and one that's just over
        self._stayed = self._told_health = float("-inf")
        self._health: Health | None = None
        self._ears: Hears | None = None
        self._sounds: asyncio.Queue[tuple[Connected, wire.Sound] | None] = (
            asyncio.Queue()
        )
        self._ears_talking = self._ears_go_on = False
        self._number = 0
        self._turns = Turns()
        self._eyes: dict[str, Eyes] = {}  # of those that are connected
        self._video = asyncio.Event()  # there may be a picture to look at
        self._dropped = False  # the last thing that he heard was his own voice
        self._stills = Stills(self._shrunk, parts.crashed)
        self._mouth: Aloud | None = None
        self._leaving = False  # `stop` is waiting for his last words
        self._off = False  # has an adult turned him off?
        self._rule: Callable[[str], bool] = lambda _: False
        self._looks_back = float("-inf")  # when, after a picture to one side
        self._legs, self._reins = legs, Reins(legs) if legs else None
        self._over = asyncio.Event()
        self._ready = asyncio.Event()

    # ---- for the mind ----

    def mouth(self, signed: Signs, looks: Collection[str]) -> Aloud:
        """His one way out. `looks` are the names of those that he was started with."""
        missing = {*looks} - {*self._looks}
        if missing or self._mouth is not None:
            raise ValueError("those aren't his looks" if missing else "he has a mouth")
        p = self._parts
        self._mouth = Aloud(
            signed,
            self._looks,
            p.voice,
            self._made,
            p.apart_voice,
            p.clock,
            lambda: self.talking,
            self._news.put_nowait,
            lambda: asyncio.get_running_loop().call_soon(self._flush) and None,
            p.crashed,
        )
        return self._mouth

    async def news(self) -> AsyncGenerator[News]:
        try:
            while True:
                self._waits = True
                one = await self._news.get()
                self._waits, self._left = False, self._parts.clock()
                if one is None:
                    return
                yield one
        finally:
            self._waits, self._left = False, float("-inf")

    def unread(self) -> list[Said]:
        """Each Said that the mind hasn't had, in order, also those that wait until he
        has finished an answer. They don't come in `news` any more. For when he's
        stopped: somebody may just have said that they're hurt. It waits for nothing,
        and may be called more than once. What's still in his ears isn't in it."""
        found: list[Said] = []
        for one in [self._news.get_nowait() for _ in range(self._news.qsize())]:
            if isinstance(one, Said):
                found.append(one)
            else:
                self._news.put_nowait(one)
        found += [x.said for x in self._later if isinstance(x, _Heard)]
        self._later = deque(x for x in self._later if isinstance(x, Gone))
        return found

    @property
    def talking(self) -> bool:
        return self._ears_talking

    @property
    def may_go_on(self) -> bool:
        return self._ears_go_on

    def stays(self, awake: bool) -> None:
        if self._here is None:
            return
        self._stays, self._sleep = awake, not awake
        if not awake:
            self.learn_no_more()
            self._with_legs(HisLegs.forget_stills)
        if awake:
            self._stay()
        self._flush()

    def learn(self, number: int, voice: int | None = None) -> bool:
        busy = self._lesson is not None or (self._lessons and self._lessons.on)
        known = self._visitors is not None and self._visitors.given(number)
        if busy or not known or self._here is None:
            return False
        yes = None
        if voice is not None:
            yes = self._today.like(voice) if self._today else None
            if yes is None:
                return False
        sees = self._parts.sight is not None and self._company is not None
        theirs = partial(self._theirs, number, yes)
        self._lesson = number, Repeating(self._parts.clock, sees, theirs=theirs)
        return True

    def _theirs(self, number: int, yes: Numbers | None, each: Numbers) -> bool:
        """Does a visitor's lesson sound like whoever said yes, and mostly like nobody
        else whom he has learnt? They themselves may be taught once more."""
        if yes is not None and not sounds_like(yes, each):
            return False
        if self._known is None or self._visitors is None:
            return True
        own, others = self._visitors.name(number), 0
        for x in each:
            likes = self._known.likes([Voice(x, ENOUGH)]) or {}
            rest = {name: much for name, much in likes.items() if name != own}
            others += judge(rest, None, self._young()).person is not None
        return others * 2 < len(each)

    def learn_no_more(self) -> None:
        if self._lesson:
            self._lesson[1].stop()
            self._teach()

    def may_know(self, people: Sequence[Visitor]) -> None:
        if self._visitors is None:
            return
        try:
            self._visitors.may_know(people)
        except Exception as e:  # a file that won't go. They aren't known any more
            self._parts.crashed(e)
        number = self._lesson[0] if self._lesson else None
        if number is not None and not self._visitors.given(number):
            self.learn_no_more()

    async def still(
        self, left_eye: bool = False, to_read: bool = False, turned: float | None = None
    ) -> Still | NoStill:
        if (body := self._here) is None:
            return NoStill("he's asleep")
        mouth = self._voice()
        if turned is not None and not abs(turned) <= NECK:
            return NoStill(f"his neck only turns {NECK:.0f} degrees to each side")
        if turned is not None and mouth.led:
            return NoStill("somebody has just moved his head by hand")

        async def turns() -> None:
            if turned is not None:
                mouth.looks_away(True)
                self._looks_back = math.inf
                await self._turn_head(body, turned)

        try:
            notes = partial(self._note, body)
            return await self._stills.take(body, left_eye, to_read, turns, notes)
        finally:
            if self._looks_back == math.inf and not self._stills.busy:
                mouth.looks_away(False)
                self._looks_back = self._parts.clock() + LOOKS_BACK

    async def _turn_head(self, body: Connected, turned: float) -> None:
        """Until it's there, level too, or ought to be. In a picture that's taken while
        it still nods nothing can be placed. Something may hold it, and then the still
        says how far it came."""
        to = LEVEL, 0.0, turned
        body.say(wire.Move(to, PACE))
        clock = self._parts.clock
        until = clock() + 2 * NECK / PACE[2]
        last, since = None, clock()
        while (eyes := self._eyes.get(body.name)) and clock() < until:
            now = eyes.angle
            if now != last:
                last, since = now, clock()
            if now is None:
                until = min(until, clock() + NECK / PACE[2])
            elif all(abs(a - b) < c for a, b, c in zip(now, to, THERE, strict=True)):
                return
            elif clock() - since > STUCK:
                return
            await asyncio.sleep(0.05)

    def _note(
        self, body: Connected, picture: Picture, small: bytes
    ) -> tuple[int, float | None, tuple[int, int]]:
        """Keeps what it takes to go to something in it, for a while."""
        was, is_ = size(picture.jpeg), size(small) or (0, 0)
        eyes = self._eyes.get(body.name)
        if eyes is None:
            return 0, None, is_
        known = eyes.held(picture)
        if known is None or was is None or not all(is_):
            return 0, eyes.angle and eyes.angle[2], is_
        head, lens = known
        numbers = [0]
        # Measured on his video. A still of the same shape shows the same, only larger.
        if abs(was[0] / was[1] - lens.size[0] / lens.size[1]) < SAME_SHAPE:
            taken = picture.eye, head, lens, is_, picture.taken
            self._with_legs(lambda x: numbers.append(x.took(*taken)))
        return numbers[-1], head.angle[2], is_

    async def _shrunk(self, jpeg: bytes, to_read: bool) -> bytes:
        p = self._parts
        return await p.apart_eyes(lambda: p.shrink(jpeg, to_read))

    def wrong(self) -> list[Fault]:
        zone = self._parts.now().tzinfo
        return [
            Fault(
                name,
                w.part,
                w.side,
                w.seen,
                w.sure.value,
                datetime.fromtimestamp(w.since, zone),
                w.times,
                w.cannot,
            )
            for name in self._names
            for w in self._files.faults.wrong(name)
        ]

    def mended(self, body: str, part: str) -> None:
        self._files.faults.mended(body, part)

    def let_in(self, name: str) -> None:
        if self._files.versions:
            self._files.versions.lift(name)

    def at_once(self, rule: Callable[[str], bool]) -> None:
        self._rule = rule

    def claude(self, health: Health) -> None:
        self._health = health
        self._tell_health()

    async def stop(self, off: bool = False) -> None:
        """What he's saying is finished first, if that's ever to be."""
        self._off |= off
        until = self._parts.clock() + LONGEST
        self._voice().leaving()
        self._leaving = True
        while self._voice().busy and self._parts.clock() < until:
            await asyncio.sleep(EVERY)
        self._over.set()

    @property
    def awake(self) -> bool:
        """Is one of his bodies?"""
        return self._here is not None

    # ---- running ----

    async def run(self, call: Callable[[], Awaitable[Connected]]) -> None:
        """`call` waits for the next body to call in. Until `stop`."""
        mouth = self._voice()
        for name, words in self._files.lost:
            self._post.news(self._parts.now(), name, words, QUIET)
        page = self._reins.listening(self._folder) if self._reins else nullcontext()
        with closing(self._files.writer):
            async with page, self._teachable(), asyncio.TaskGroup() as g:
                tasks = [
                    g.create_task(self._answer(call, g)),
                    g.create_task(self._hear_all()),
                    g.create_task(mouth.run()),
                    g.create_task(self._now_and_then()),
                    g.create_task(self._walk()),
                    g.create_task(self._look_all()),
                ]
                await self._over.wait()
                self._with_legs(HisLegs.close)
                for body in list(self._bodies.values()):
                    if self._off:
                        body.say(wire.Rest())
                    elif body is self._here:
                        body.say(wire.Sleep())
                await asyncio.sleep(ARRIVES)
                for body in list(self._bodies.values()):
                    body.close("he's stopping")
                for t in tasks:
                    t.cancel()
        for link in self._links.values():
            link.close()
        self._news.put_nowait(None)

    async def ready(self) -> None:
        """Until he can hear and speak."""
        await self._ready.wait()
        await self._voice().ready.wait()

    def _voice(self) -> Aloud:
        if self._mouth is None:
            raise RuntimeError("he has no mouth yet")
        return self._mouth

    async def _answer(
        self, call: Callable[[], Awaitable[Connected]], g: asyncio.TaskGroup
    ) -> None:
        while True:
            body = await call()
            if body.name in self._links:
                g.create_task(self._follow(body))

    def _mouth_of(self, body: Connected | None) -> None:
        self._speaks = body
        self._voice().here(body)

    # ---- his legs ----

    def _with_legs(self, what: Callable[[HisLegs], None]) -> None:
        """If they break, he stands still, and all the rest of him goes on."""
        legs = self._legs
        if legs is None:
            return
        try:
            what(legs)
        except Exception as e:
            self._parts.crashed(e)
            body = legs.body
            legs.here(None, Why.BROKEN)
            legs.here(body)

    async def _walk(self) -> None:
        while self._legs:
            self._with_legs(HisLegs.tick)
            await asyncio.sleep(STEP if self._legs.busy else EVERY)

    @property
    def _going(self) -> bool:
        return self._legs is not None and self._legs.going

    def _was_moved(self) -> None:
        """The view has shifted, and his head hadn't turned."""
        self._turns.moved()
        self._with_legs(HisLegs.was_moved)

    # ---- his bodies ----

    async def _follow(self, body: Connected) -> None:
        if old := self._bodies.get(body.name):
            self._lost(old)
        self._bodies[body.name] = body
        self._links[body.name].here(body.say)
        self._eyes[body.name] = Eyes(self._lenses(body.name), self._was_moved)
        if self._speaks is None:
            self._mouth_of(body)  # so that he can say something unasked
        self._with_legs(lambda x: x.here(body) if x.body is None else None)
        self._tell_health(body)
        try:
            async for e in body:
                self._happens(body, e)
        finally:
            if self._bodies.get(body.name) is body:
                self._lost(body)

    def _lost(self, body: Connected) -> None:
        del self._bodies[body.name]
        del self._eyes[body.name]
        self._links[body.name].gone()
        if self._speaks is body:
            self._mouth_of(next(iter(self._bodies.values()), None))
        if body is self._here:
            self._asleep(Went.AWAY)
        if self._legs and self._legs.body is body:
            other = next(iter(self._bodies.values()), None)
            self._with_legs(lambda x: x.here(other))
        self._flush()

    async def _now_and_then(self) -> None:
        look = 0.0
        while True:
            clock = self._parts.clock()
            for link in self._links.values():
                link.tick()
            self._voice().tick()
            self._teach()
            if 0 < self._looks_back <= clock:
                self._looks_back = float("-inf")
                self._voice().show("look: speaker")
            if self._stays and not self._attended:
                self.stays(False)  # the mind may have died
            if (self._stays or self._lesson) and clock - self._stayed >= STAY:
                self._stay()
            if clock - self._told_health >= HEALTHY:
                self._tell_health()
            if self._today:
                self._today.tidy()
            if clock >= look and self._files.versions:
                look = clock + LOOK
                for words in self._files.versions.look():
                    self._post.news(self._parts.now(), words, words, QUIET)
            self._flush()
            await asyncio.sleep(EVERY)

    @property
    def _attended(self) -> bool:
        """Is anybody reading the news?"""
        return self._waits or self._parts.clock() - self._left < PATIENCE

    def _stay(self) -> None:
        if self._here and self._attended:
            self._here.say(wire.Stay(STAYS))
            self._stayed = self._parts.clock()

    def _tell_health(self, only: Connected | None = None) -> None:
        if self._health is None or not self._attended:
            return
        for body in [only] if only else self._bodies.values():
            body.say(wire.Claude(wire.Health(self._health.value)))
        if only is None:
            self._told_health = self._parts.clock()

    # ---- what a body says ----

    def _happens(self, body: Connected, e: object) -> None:
        match e:
            case wire.Woken():
                self._woken(body, e)
            case wire.Asleep() if body is self._here:
                self._asleep(Went.ASLEEP)
            case wire.Wheels() | wire.Gyro() | wire.Slice() | wire.InFront():
                here = body is self._here
                if isinstance(e, wire.Wheels) and here and self._turns.drives(e):
                    self._eyes[body.name].forget()
                if self._legs and self._legs.body is body:
                    self._with_legs(lambda x: x.hear(e))
            case wire.Sound() if body is self._here:
                self._turns.sound(e.taken)
                self._sounds.put_nowait((body, e))
            case wire.Speaking():
                if body is self._here and (line := self._voice().given(e.number)):
                    self._turns.speaks(e, *line)
                self._voice().speaking(e)
                self._flush()
            case wire.Pose():
                self._eyes[body.name].hear(e)
                if body is self._here:
                    self._voice().moved(e.moved)
            case wire.NoStill() if body is self._here:
                self._stills.came(e.eye, e.why)
            case wire.Trouble():
                self._files.faults.hear(body.name, e)
            case wire.Update():
                if self._files.versions:
                    body.say(self._files.versions.hear(body.name, e))
            case wire.Charge():
                self._charge(body, e)
            case wire.Pong():
                self._links[body.name].hear(e)
            case Picture() if e.still and body is self._here:
                self._stills.came(e.eye, e)
            case Picture() if not e.still and body is self._here:
                self._eyes[body.name].came(e)
                self._video.set()
            case _:
                pass

    def _woken(self, body: Connected, e: wire.Woken) -> None:
        # Before anything else, and whoever's name it was.
        self._with_legs(lambda x: x.stopped(Why.CALLED))
        mouth = self._voice()
        if self._leaving:
            if body is self._speaks:
                mouth.once_more()
            return
        self._with_legs(lambda x: x.here(body))
        if body is self._here:
            mouth.called(e.direction)
        else:
            if self._here:
                self._here.say(wire.Sleep())
                self._asleep(Went.ASLEEP)
            self._mouth_of(None)  # that settles what he was saying, so Gone goes first
            self._flush()
            self._mouth_of(body)
            self._here = body
            self._stays = self._sleep = False
            self._sounds.put_nowait(None)
            body.say(wire.Eyes(wire.Eye.RIGHT))
            mouth.called(e.direction)
            self._turns.forget()
        self._turns.called(e.direction)
        self._news.put_nowait(Woken(body.name))
        self._flush()

    def _asleep(self, how: Went) -> None:
        if self._here is None:
            return
        body, self._here = self._here, None
        self._stays = self._sleep = False
        self.learn_no_more()
        self._sounds.put_nowait(None)
        if eyes := self._eyes.get(body.name):
            eyes.forget()
        if self._company is not None:
            self._company.forget()
        self._stills.none("he fell asleep")
        self._with_legs(HisLegs.forget_stills)
        self._voice().finish()
        self._later.append(Gone(body.name, how))
        self._flush()

    def _charge(self, body: Connected, e: wire.Charge) -> None:
        if answer := self._files.battery.hear(body.name, e):
            body.say(answer)
        if self._here is None and not self._voice().busy:
            self._mouth_of(body)  # what the mind says about it is for whoever is there
        step = Step(e.step.value)
        self._news.put_nowait(Battery(step, e.left, e.charging, body.name))

    # ---- in order ----

    def _flush(self) -> None:
        """Whatever may go to the mind now, does."""
        mouth = self._voice()
        while self._later:
            first = self._later[0]
            if isinstance(first, _Heard):
                if first.said.again or not mouth.begun:
                    mouth.take_back()
                elif not mouth.over:
                    return  # he's in the middle of an answer that people are hearing
            if mouth.busy:
                return
            self._later.popleft()
            if isinstance(first, Gone):
                self._news.put_nowait(first)
                continue
            self._news.put_nowait(first.said)
            if self._here and first.said.body == self._here.name:
                mouth.answering(first.said.number, first.ended, first.direction)
        # On the Pi a `sleep` ends his being out too, and so would stop him on his way.
        # Meanwhile his ears shut by themselves, because nobody asks him to stay.
        if self._sleep and self._here and not mouth.busy and not self._going:
            self._sleep = False
            self._here.say(wire.Sleep())

    # ---- hearing ----

    async def _hear_all(self) -> None:
        apart = self._parts.apart_ears
        wait, most = AGAIN
        told = False
        while True:
            try:
                self._ears = ears = await apart(self._parts.ears)
                self._ready.set()
                if told:
                    self._voice().sleepy(Part.HEARING, False)
                    self._news.put_nowait(Unwell(Part.HEARING, well=True))
                    told = False
                while True:
                    await self._hear(ears)
                    wait, _ = AGAIN
            except Exception as e:
                self._parts.crashed(e)
                self._ears_talking = self._ears_go_on = False
                if not told:
                    self._voice().sleepy(Part.HEARING, True)
                    self._news.put_nowait(Unwell(Part.HEARING, well=False))
                    told = True
                await asyncio.sleep(wait)
                wait = min(2 * wait, most)
                while not self._sounds.empty():
                    self._sounds.get_nowait()

    async def _hear(self, ears: Hears) -> None:
        one = await self._sounds.get()
        if one is None:
            await self._parts.apart_ears(ears.forget)
            self._ears_talking = self._ears_go_on = False
            return
        body, piece = one
        ears.compares = self._compares()
        said: list[Utterance] = await self._parts.apart_ears(lambda: ears.hear(piece))
        if body is not self._here:
            return  # he has gone meanwhile, and what he heard with him
        self._ears_talking, self._ears_go_on = ears.talking, ears.may_go_on
        for u in said:
            self._heard(body, u)
        self._voice().poke()

    # ---- seeing ----

    def _lenses(self, body: str) -> Mapping[wire.Eye, Lens]:
        try:
            return self._parts.sight.lenses(body) if self._parts.sight else {}
        except Exception as e:
            self._parts.crashed(e)
            return {}

    async def _look_all(self) -> None:
        """At his video, for who is where. If that breaks he manages without it, so
        nobody is told but the log."""
        sight = self._parts.sight
        if sight is None:
            return
        wait, most = AGAIN
        while True:
            try:
                look = await sight.apart(sight.load)
                while True:
                    await self._video.wait()
                    self._video.clear()
                    body = self._here
                    if body is None or not (one := self._eyes[body.name].next()):
                        continue
                    glance = await sight.apart(partial(look, one.jpeg, self._knows()))
                    if body is self._here:
                        self._eyes[body.name].saw(one, glance)
                        self._sees(body, one.taken)
                    wait, _ = AGAIN
            except Exception as e:
                self._parts.crashed(e)
                await asyncio.sleep(wait)
                wait = min(2 * wait, most)

    # ---- whose voice it is ----

    @asynccontextmanager
    async def _teachable(self) -> AsyncGenerator[None]:
        """If the page can't reach him he learns no voice, and is as well as ever."""
        async with AsyncExitStack() as open_:
            if self._lessons is not None:
                try:
                    await open_.enter_async_context(self._lessons.listening())
                except OSError as e:
                    self._parts.crashed(e)
            yield

    def _compares(self) -> bool:
        """No numbers are made of anybody's voice unless there's a use for them."""
        try:
            learns = self._lesson or (self._lessons is not None and self._lessons.on)
            knows = self._known is not None and not self._known.empty
            return bool(learns or knows or self._today is not None)
        except Exception as e:
            self._parts.crashed(e)
            return False

    def _knows(self) -> bool:
        """Nor of their faces."""
        try:
            looks = self._lesson is not None and self._lesson[1].looking
            knows = self._company is not None and not self._company.nobody_learnt
            return looks or knows
        except Exception as e:
            self._parts.crashed(e)
            return False

    def _young(self) -> frozenset[str]:
        return self._children | (self._visitors.children if self._visitors else set())

    def _sees(self, body: Connected, at: float) -> None:
        if self._company is None:
            return
        try:
            people = self._eyes[body.name].people(at, at)
            if self._lesson and len(people) == 1:
                self._lesson[1].saw(people[0].looks)
            self._company.saw(at, people)
        except Exception as e:
            self._parts.crashed(e)

    def _talk(self, body: Connected, u: Utterance) -> Talk:
        """Who said it, and who was there. If a part of that breaks, he goes by the
        rest."""
        likes: Likes | None = None
        try:
            likes = self._known.likes(u.voices) if self._known else None
        except Exception as e:
            self._parts.crashed(e)
        try:
            if self._company is not None:
                when = u.began - NOW, u.ended + NOW
                people = self._eyes[body.name].people(*when)
                words = u.began, u.ended
                return self._company.spoke(likes, u.direction, words, people)
        except Exception as e:
            self._parts.crashed(e)
        return Talk(judge(likes, None, self._young()))

    def _which(self, u: Utterance, who: Speaker) -> TodaysVoice | None:
        """Only of somebody whom he can't name."""
        try:
            if self._today is None or who.label != PERSON:
                return None
            return self._today.which(u.voices)
        except Exception as e:
            self._parts.crashed(e)
            return None

    def _teach(self) -> None:
        """He says the next sentence once everybody is quiet, and tells the mind when
        it's over."""
        page = self._lessons if self._lessons and self._lessons.aloud else None
        if self._lesson is None and page and self._here:
            self._lesson = None, Repeating(self._parts.clock, faces=False)
        if self._lesson is None:
            return
        number, lesson = self._lesson
        if number is None:
            if page is None:
                lesson.stop()  # on the page
            else:
                page.goes_on(lesson.done)
        mouth = self._voice()
        quiet = not (self.talking or self._later or mouth.busy) and mouth.over
        if quiet and (words := lesson.next()):
            mouth.teach(words, lesson.spoke)
        if (how := lesson.over) is None:
            return
        self._lesson = None
        mouth.gives_way()
        if number is None:
            self._page_over(how, lesson)
            return
        if how is How.DONE:
            try:
                assert self._visitors is not None and lesson.voice is not None
                self._visitors.keep(number, lesson.voice, lesson.face)
            except Exception as e:
                self._parts.crashed(e)
                how = How.COULDNT
        self._news.put_nowait(LessonOver(number, how))

    def _page_over(self, how: How, lesson: Repeating) -> None:
        """The mind had no part in it, so the page says how it went."""
        if self._lessons is None or not self._lessons.aloud:
            return  # stopped there
        try:
            if self._lessons.over(how, lesson.voice):
                self._voice().teach(THANKS, lambda _: None)
        except Exception as e:  # it can't be kept
            self._parts.crashed(e)
            self._lessons.broke()

    def _read(self, u: Utterance) -> Read | None:
        if self._lesson:
            try:
                return self._lesson[1].heard(u)
            except Exception as e:
                self._parts.crashed(e)
                self._lesson[1].over = How.COULDNT
                return None
        if self._lessons is None:
            return None
        read = self._lessons.read(u.words)
        try:
            self._lessons.heard(u)
        except Exception as e:  # it can't be kept, say
            self._parts.crashed(e)
            self._lessons.broke()
        return read

    # ---- what he hears ----

    def _ruled(self, words: str) -> bool | None:
        """The mind's rule sees to his wheels itself, whoever's voice it was. None: it
        broke, so nobody knows."""
        try:
            return self._rule(words)
        except Exception as e:
            self._parts.crashed(e)
            self._with_legs(lambda x: x.stopped(Why.TOLD))
            return None

    def _heard(self, body: Connected, u: Utterance) -> None:
        ruled = self._ruled(u.words)
        own = ruled is False and self._turns.his_own(u)
        read = self._read(u) if ruled is False and not own else None
        # Whatever is dropped here is never looked at for somebody in trouble. So it has
        # to be that and nothing more.
        if own or read is Read.EXACTLY:
            self._dropped = True
            return
        if self._lesson:
            self._voice().gives_way()
        dropped, self._dropped = self._dropped, False
        if cut_off := bool(ruled) and not self._voice().says(u.words):
            self._voice().cut_off()
        self._number += 1
        clues = self._turns.clues(u, self._number)
        seen = self._eyes[body.name].seen(u.direction, u.began, u.ended)
        talk = self._talk(body, u)
        # With `both` he may repeat a confidence, so all of it has to be them.
        unsaid = self._visitors.unsaid if self._visitors else ()
        both = talk.who.both and not u.mixed and talk.who.person not in unsaid
        talk = replace(talk, who=replace(talk.who, both=both))
        said = Said(
            u.words,
            who := _speaker(talk.who),
            there=tuple(map(_speaker, talk.there)),
            body=body.name,
            number=self._number,
            again=u.again and not dropped,  # or the mind never had the first half
            named=bool(NAME.search(u.words)),
            cut_off=cut_off,
            clues=replace(clues, seen=seen),
            voice=self._which(u, who),
            repeats=read is Read.NEARLY,
            lately=tuple(Lately(_speaker(x), ago) for x, ago in talk.lately),
            direction=u.direction,
        )
        last = self._later[-1] if self._later else None
        if said.again and isinstance(last, _Heard):  # the mind never had the first half
            self._later.pop()
            said = replace(said, again=last.said.again)
        self._later.append(_Heard(said, u.ended, u.direction))
        self._flush()
