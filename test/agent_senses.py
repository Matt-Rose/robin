"""His senses and his mouth, as the mind's own tests have them: nothing of the interface
is in here, only what robin.between says of it. crossing.ASenses holds them to the same
as the real ones.

Each thing that he says takes LETTER s for each letter. What's said to him comes as if
they had just finished.
"""

import asyncio
import re
from collections import deque
from collections.abc import AsyncGenerator, Callable, Collection, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace

from robin.between import (
    CERTAIN,
    PERSON,
    WAYS,
    Clues,
    Fault,
    Gone,
    Health,
    Heard,
    How,
    LessonOver,
    News,
    NoStill,
    Said,
    Signed,
    Signs,
    Speaker,
    Spoken,
    Standing,
    Still,
    TodaysVoice,
    Trouble,
    Unsayable,
    Unsigned,
    Visitor,
    Went,
    Woken,
)

LETTER = 0.05  # s
SLEEPY = 60.0  # s in which nobody speaks, and he falls asleep whatever anybody says
CALLED = 10.0  # s that being called keeps him awake by itself
GOES_ON = 1.5  # s in which what was said may still come again


@dataclass(eq=False)
class _Line:
    sentence: Signed
    answers: int | None
    asked: float = 0  # when they had said what it answers
    since: float | None = None  # when he began it
    heard: Heard | None = None  # None: it isn't over
    by_name: bool = False
    again: bool = False  # his name broke it off once, and it was among his last words

    @property
    def on(self) -> bool:
        return self.since is not None and self.heard is None


def _plain(words: str) -> str:
    return " ".join(re.findall(r"\w+", words.casefold()))


class PretendSenses:
    def __init__(self, body: str = "robin-1") -> None:
        self.body, self.awake, self.talking = body, False, False
        self.here = True  # is his body connected?
        self.refuses = ""  # his voice won't say it
        self.repaired: list[tuple[str, str]] = []  # body and part, by an adult's word
        self.allowed: list[str] = []  # held packages that may go in after all
        self.voiceless = False
        self.forgets = False  # to say what became of a sentence, which it never should
        self.pictures: list[Still | NoStill] = []
        self.turned: list[float | None] = []  # how far his head was, for each
        self.who = Speaker(PERSON, CERTAIN)  # speaks
        self.voice: TodaysVoice | None = None  # and which of today's voices that is
        self.clues: Clues | None = None  # of whether it was meant for him
        self.direction: float | None = None  # where the voice came from
        self.there: tuple[Speaker, ...] = ()  # besides them
        self.faults: list[Fault] = []
        self.lights: list[Health] = []
        self.looked: list[str] = []
        self.out: list[tuple[str, float]] = []  # s of each that came out
        self.began: list[float] = []  # when each did
        self._news: asyncio.Queue[News | None] = asyncio.Queue()
        self._later: list[Said] = []  # what waits until an answer is over
        self._lines: deque[_Line] = deque()
        self._leaving = False  # `stop` is waiting for his last words
        self.off = False  # was he stopped because an adult had turned him off?
        self._signs: Signs = lambda _: False
        self._rule: Callable[[str], bool] = lambda _: False
        self._looks: set[str] = set()
        self._changed = asyncio.Event()
        self._stays, self._awake_until = False, 0.0
        self._may_until = self._quiet_since = 0.0
        self._number, self._asked, self._words = 0, 0.0, ""
        self._begun = False  # is some of the answer being heard?
        self._over = True  # is there no more to come of it?
        self._clock = asyncio.get_running_loop().time
        self._speaking = asyncio.create_task(self._speaks())

    # ---- his mouth ----

    def mouths(self, signs: Signs, looks: Collection[str]) -> PretendSenses:
        self._signs = signs
        self._looks = {*looks, *(f"look: {way}" for way in WAYS)}
        return self

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not isinstance(sentence, Signed) or not self._signs(sentence):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise Unsigned
        if self.refuses and self.refuses in sentence.words:
            raise Unsayable(self.refuses)
        x = _Line(sentence, answers, self._asked)
        self._lines.append(x)
        late = answers is not None and answers != self._number
        if late or not self.here or self.voiceless:
            self._settle([x], Heard.NOT)
        self._changed.set()

    def hush(self) -> None:
        self._stop([*self._lines])

    def look(self, name: str) -> None:
        if name not in self._looks:
            raise KeyError(name)
        self.looked.append(name)

    def ask(self) -> None:
        self._over = True
        self._changed.set()

    def took(self, first: float) -> None: ...

    def trouble(self, trouble: Trouble) -> None: ...

    # ---- his senses ----

    async def news(self) -> AsyncGenerator[News]:
        while (one := await self._news.get()) is not None:
            yield one

    def unread(self) -> Sequence[Said]:
        news = [self._news.get_nowait() for _ in range(self._news.qsize())]
        for one in news:
            if not isinstance(one, Said):
                self._news.put_nowait(one)
        some = [x for x in news if isinstance(x, Said)] + self._later
        self._later.clear()
        return some

    @property
    def may_go_on(self) -> bool:
        return self._clock() < self._may_until

    def stays(self, awake: bool) -> None:
        self._stays, self._awake_until = awake, 0
        self._changed.set()

    async def still(
        self, left_eye: bool = False, to_read: bool = False, turned: float | None = None
    ) -> Still | NoStill:
        if not self.awake:
            return NoStill("he's asleep")
        self.turned.append(turned)
        await asyncio.sleep(0.4)
        kind = b"large" if to_read else b"small"
        return self.pictures.pop(0) if self.pictures else Still(kind, left_eye)

    def wrong(self) -> Sequence[Fault]:
        return [*self.faults]

    def mended(self, body: str, part: str) -> None:
        self.repaired.append((body, part))

    def let_in(self, name: str) -> None:
        self.allowed.append(name)

    def at_once(self, rule: Callable[[str], bool]) -> None:
        self._rule = rule

    def claude(self, health: Health) -> None:
        self.lights.append(health)

    async def stop(self, off: bool = False) -> None:
        self._leaving, self.off = True, off
        async with asyncio.timeout(300):
            while self._lines:
                await asyncio.sleep(0.05)
        self._speaking.cancel()
        self._news.put_nowait(None)

    def over(self) -> None:
        """Not one word more, and nobody hears of it."""
        self._speaking.cancel()

    # ---- how he speaks ----

    @property
    def waiting(self) -> int:
        """Those that he hasn't finished."""
        return len(self._lines)

    @property
    def waits(self) -> list[str]:
        """The words of those."""
        return [x.sentence.words for x in self._lines]

    @property
    def busy(self) -> bool:
        return bool(self._lines) or not self._over

    def _settle(self, which: Sequence[_Line], heard: Heard, name: bool = False) -> None:
        """What became of each is told in order, so one may wait for another."""
        for x in which:
            x.heard, x.by_name = heard, name
        while self._lines and (x := self._lines[0]).heard is not None:
            self._lines.popleft()
            aloud = x.since is not None and x.answers is not None
            after = x.since - x.asked if aloud and x.since else None
            if not self.forgets:
                self._news.put_nowait(
                    Spoken(x.answers, x.sentence, x.heard, x.by_name, after)
                )
        self._changed.set()

    def _stop(
        self,
        which: Sequence[_Line],
        begun: Heard = Heard.PARTLY,
        name: bool = False,
    ) -> None:
        for x in which:
            if x.since is not None:
                self.out.append((x.sentence.words, self._clock() - x.since))
            self._settle([x], Heard.NOT if x.since is None else begun, name)

    async def _speaks(self) -> None:
        while True:
            self._changed.clear()
            if not self._lines:
                left = self._quiet_since + SLEEPY - self._clock()
                if self._over and not self._stays:
                    left = min(left, self._awake_until - self._clock())
                if self.awake and left < 1e-6:
                    self.sleeps()
                with suppress(TimeoutError):
                    async with asyncio.timeout(left if self.awake else None):
                        await self._changed.wait()
                continue
            x = self._lines[0]
            x.since = self._clock()
            self.began.append(x.since)
            if x.answers is not None:
                self._begun, self._may_until = True, 0
            began = x.since
            until = began + len(x.sentence.words) * LETTER
            while x.on and (left := until - self._clock()) > 1e-6:
                self._changed.clear()
                with suppress(TimeoutError):
                    async with asyncio.timeout(left):
                        await self._changed.wait()
            if x.on:
                self.out.append((x.sentence.words, until - began))
                self._quiet_since = until
                self._settle([x], Heard.WHOLE)

    # ---- what happens to him ----

    def calls(self) -> None:
        if self._leaving:
            return self._once_more()
        self._stop([*self._lines], name=True)
        self.here = self.awake = self._over = True
        self._stays, self._awake_until = False, self._clock() + CALLED
        self._begun, self._quiet_since = False, self._clock()
        self._may_until, self._words = 0, ""
        self._number += 1  # what's still to come of an answer is too late
        self._news.put_nowait(Woken(self.body))

    def _once_more(self) -> None:
        """His last words. The one that he's saying begins again, only once."""
        for x in [x for x in self._lines if x.on]:
            if x.again:
                self._stop([x], name=True)
            else:
                self.out.append((x.sentence.words, self._clock() - (x.since or 0)))
                x.since, x.again = None, True
        self._changed.set()

    def _cuts(self, words: str) -> bool:
        his = _plain(" ".join(x.sentence.words for x in self._lines))
        if not self._rule(words) or f" {_plain(words)} " in f" {his} ":
            return False
        self._stop([*self._lines], name=True)
        self._over = True
        return True

    async def hears(
        self,
        words: str,
        again: bool = False,
        first: str = "",  # what they had said of it, that he never got by itself
        named: bool = False,
        repeats: bool = False,  # a sentence of a lesson, more or less
    ) -> None:
        """What's said while an answer is being heard comes after it, and so it does
        after what he says by himself: all that his mouth has of that."""
        if first:
            self._cuts(first)
            await asyncio.sleep(0.1)  # by now he knows how much of it was heard
        cut_off = self._cuts(f"{self._words} {words}" if again else words)
        words = f"{self._words} {words}" if again else words
        where = self.there, self.body
        later = Said(
            *(words, self.who, *where, self._number + 1, again, named, cut_off),
            voice=self.voice,
            repeats=repeats,
            clues=self.clues,
            direction=self.direction,
        )
        self._later.append(later)
        try:
            async with asyncio.timeout(300):
                while self._begun and self.busy:
                    await asyncio.sleep(0.01)
                self._stop([x for x in self._lines if x.answers is not None])
                while self._lines:
                    await asyncio.sleep(0.01)
        finally:
            had = later not in self._later  # because he's being stopped
            if not had:
                self._later.remove(later)
        if had:
            return
        self._words = words
        self._number += 1
        self._asked = self._quiet_since = self._clock()
        self._begun = self._over = False
        self._may_until = self._asked + GOES_ON
        self._news.put_nowait(replace(later, number=self._number))

    def sleeps(self, how: Went = Went.ASLEEP) -> None:
        self._stop([*self._lines], Heard.UNKNOWN)
        self.here = how is Went.ASLEEP
        self.awake = self._stays = self._begun = False
        self._over, self._may_until = True, 0
        self._number += 1
        self._news.put_nowait(Gone(self.body, how))

    def tells(self, news: News) -> None:
        self._news.put_nowait(news)


class Learns(PretendSenses):
    """And he can learn somebody."""

    def __init__(self) -> None:
        super().__init__()
        self.lists: list[dict[str, Standing]] = []
        self.numbers: set[int] = set()  # that he may keep something of
        self.voice = TodaysVoice(1, CERTAIN)
        self.whose = 0  # the voice that the lesson is held to
        self.lesson: int | None = None
        self.begun = 0  # lessons
        self.stops = 0
        self.can = True

    def learn(self, number: int, voice: int | None = None) -> bool:
        assert voice is not None, "then it may be anybody's"
        self.whose = voice
        assert number in self.numbers, "the list comes first"
        if self.can:
            self.lesson, self.begun = number, self.begun + 1
        return self.can

    def learn_no_more(self) -> None:
        self.stops += 1
        self.ends(How.STOPPED)

    def may_know(self, people: Sequence[Visitor]) -> None:
        self.numbers = {x.number for x in people}
        self.lists.append({x.name: x.standing for x in people})

    def ends(self, how: How) -> None:
        number, self.lesson = self.lesson, None
        if number is not None:
            self.tells(LessonOver(number, how))
