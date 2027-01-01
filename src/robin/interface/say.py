"""His mouth: the only way out for his words. Printed, for whoever types to him, or in
his own voice through one of his bodies.

    say = Say(signed, looks)     # what tells it that a sentence may be said
    say.say(sentence)            # Unsigned, if it mayn't

    aloud = Aloud(...)           # the same, with a voice. senses.py runs it

A test reads every other file here, to be sure that none of them can print, open
anything that could carry his words, or send a body something to say.
"""

import asyncio
import math
import re
from collections import deque
from collections.abc import Awaitable, Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from robin.between import (
    WAYS,
    Heard,
    Mouth,
    Part,
    Signed,
    Signs,
    Spoken,
    Trouble,
    Unsayable,
    Unsigned,
    Unwell,
)
from robin.body.wire import (
    VOICE_RATE,
    EyeLook,
    Hush,
    Look,
    Move,
    Said,
    Speak,
    SpeakEnd,
    Speaking,
    Voice,
    Wish,
)
from robin.interface.lines import Made
from robin.interface.repeating import FIXED
from robin.interface.voice import Saying

LOOKING = {
    "look: speaker": "looks at you",
    "look: left": "looks to his left",
    "look: right": "looks to his right",
    "look: up": "looks up",
    "look: down": "looks down",
}


class Screen(Protocol):
    def out(self, text: str) -> None: ...


class Terminal:
    def out(self, text: str) -> None:
        print(text, end="", flush=True)


class Say:
    def __init__(
        self,
        signed: Signs,
        looks: Collection[str],
        screen: Screen | None = None,
    ) -> None:
        self._signed = signed
        self._looks = {name: name for name in looks} | LOOKING
        self._screen = screen or Terminal()
        self._midline = False

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not isinstance(sentence, Signed) or not self._signed(sentence):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise Unsigned
        self._put(sentence.words)

    def hush(self) -> None:
        """What's printed is printed."""

    def look(self, name: str) -> None:
        self._put(f"[{self._looks[name]}]")

    def ask(self) -> None:
        """Somebody else's turn to type."""
        self._screen.out(f"{'\n' * self._midline}you: ")
        self._midline = False

    def took(self, first: float) -> None:
        self._put(f" ({first:.1f} s)")

    def trouble(self, trouble: Trouble) -> None:
        self._put(f"({trouble.value})")

    def _put(self, text: str) -> None:
        self._screen.out(f"{' ' * self._midline}{text}")
        self._midline = True


# ---- in his own voice ----

AHEAD = 2  # sentences that a body may have at once. More would be a lot to take back
LOST = 3.0  # s after a sentence should have ended, if his body never says that it has
LATELY = 3.0  # s after a sentence in which his own ears may still give its words
ANSWERS = 1.0  # s that a body has to say how far it got, when it has been stopped
AGAIN = 1.0, 60.0  # s before a voice that crashed is started again: at first, at most
TURN = 30.0  # degrees, for "look: left"
UP, DOWN = 20.0, -10.0
LEVEL = 5.0  # he's small, so he looks up a little to whoever is there
PART = VOICE_RATE // 5 * 2  # bytes in a message: 0.2 s
PACE = (40.0, 40.0, 40.0)  # degrees a second

SLEEPY = Look(right=EyeLook(upper=0.6), left=EyeLook(upper=0.6), pace=1.0)

# Does something slow in a thread of its own, one thing after another.
type Apart = Callable[[Callable[[], Any]], Awaitable[Any]]


class Speaks(Protocol):
    """robin.interface.voice.Voice, or a pretend one."""

    def say(self, words: str, before: str = "") -> Saying: ...


class Body(Protocol):
    """One of his, that's here now: robin.body.mac.Connected."""

    def say(self, m: Wish, /) -> None: ...


@dataclass(eq=False)
class _Line:
    sentence: Signed
    answers: int | None
    ended: float | None  # the words that it answers, on the body's clock
    named: bool = False  # what wakes him is in it
    pieces: Iterator[bytes] = field(default_factory=lambda: iter(()))
    first: bytes | None = None  # made while it waits
    looks: Sequence[str] = ()  # as it begins
    number: int = 0  # as in Speak. 0: his body hasn't been given it
    length: float = 0.0  # s of it that his body has been given
    until: float = math.inf  # if his body still says nothing of its end, it won't
    began: bool = False
    cut: bool = False  # his voice crashed in the middle of it
    after: float | None = None
    by_name: bool = False
    # When his body stopped this one of his last words, and how much of it was heard. If
    # it was for his name, it's said again.
    stopped: tuple[float, Heard] | None = None
    again: bool = False  # it's the second time
    heard: Heard | None = None  # None: that isn't settled
    # It's one of a lesson's. This hears whether all of it was, and the mind doesn't.
    lesson: Callable[[bool], None] | None = None


def _parts(sound: bytes) -> Iterator[bytes]:
    return (sound[i : i + PART] for i in range(0, len(sound), PART))


def _plain(words: str) -> str:
    return " ".join(re.findall(r"[\w']+", words.lower()))


def _some(pieces: Iterator[bytes]) -> bytes:
    """The next one with anything in it. b"": there are no more."""
    return next((x for x in pieces if x), b"")


class Aloud(Mouth):
    """Each sentence that's taken goes through `_lines`, in order, and comes out of it
    as a Spoken. senses.py says who's there, and what the body has told."""

    def __init__(
        self,
        signed: Signs,
        looks: Mapping[str, Look],
        load: Callable[[], Speaks],
        made: Mapping[str, Made],  # by their words. They need no voice
        apart: Apart,
        clock: Callable[[], float],
        talking: Callable[[], bool],
        tell: Callable[[Spoken | Unwell], None],
        free: Callable[[], None],  # he may have nothing more to say just now
        crashed: Callable[[BaseException], None],
    ) -> None:
        self._signed, self._looks = signed, looks
        self._load, self._made, self._apart = load, made, apart
        self._clock, self._talking = clock, talking
        self._tell, self._free, self._crashed = tell, free, crashed
        self._voice: Speaks | None = None
        self._body: Body | None = None
        self._lines: deque[_Line] = deque()
        self._next = 0
        self._sleepy: frozenset[Part] = frozenset()  # what's being started again
        self._pending: list[str] = []  # looks for the sentence that comes next
        self._before = ""  # what he said last, or his name might be in two halves
        self._current: int | None = None  # what may be answered now
        self._ended: float | None = None
        self._direction: float | None = None  # where whoever spoke last is
        self._moved = False  # somebody has turned his head by hand
        self._away = False  # he's taking a picture, so his head stays as it is
        self._quiet = 0.0  # when all that his body has been given ought to be over
        self._stopping: float | None = None  # since when his body owes an answer
        # When each of the last few was over, and its words.
        self._lately: deque[tuple[float, str]] = deque(maxlen=4)
        self._poked = asyncio.Event()
        self._gone_wrong = asyncio.Event()
        self.ready = asyncio.Event()  # his voice has been well at least once
        self.begun = False  # some of the answer is on its way to being heard
        self.over = True  # that was all of the answer
        self._leaving = False
        self._named: float | None = None  # when his name broke off his last words

    # ---- for the mind ----

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not isinstance(sentence, Signed) or not self._signed(sentence):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise Unsigned
        self.gives_way()
        line = _Line(sentence, answers, None if answers is None else self._ended)
        stale = answers is not None and answers != self._current
        if self._body is None or stale or not self._spell(line):
            line.heard = Heard.NOT
        else:
            line.looks, self._pending = tuple(self._pending), []
            self._before = sentence.words
        self._lines.append(line)
        self._settle()
        self.poke()

    def teach(self, words: str, done: Callable[[bool], None]) -> None:
        """A sentence of a lesson. Nobody signs those, so it has to be one that people
        have read: repeating.FIXED, word for word."""
        if words not in FIXED:
            raise Unsigned
        line = _Line(Signed(words, b""), None, None, lesson=done)
        if self._body is None or not self._spell(line):
            line.heard = Heard.NOT
        self._lines.append(line)
        self._settle()
        self.poke()

    def gives_way(self) -> None:
        """A lesson is silent at once if there's anything else to say, or to hear. What
        the mind has said since isn't the lesson's, and waits until he has stopped."""
        lesson = [x for x in self._unsettled() if x.lesson]
        for x in lesson:
            if not x.number:
                x.heard = Heard.NOT
        if self._body and self._stopping is None and any(x.number for x in lesson):
            self._body.say(Hush())
            self._stopping = self._clock()
        self._settle()

    def _spell(self, line: _Line) -> bool:
        """Its sounds. False: his voice is unwell. Unsayable, before it's a line."""
        words = line.sentence.words
        if made := self._made.get(words):
            line.named, line.pieces = made.named, iter((made.sound,))
            return True
        if self._voice is None:
            return False
        try:
            saying = self._voice.say(words, self._before)
        except Unsayable:
            raise
        except Exception as e:
            self._crash(e)
            return False
        line.named, line.pieces = saying.named, saying.pieces
        return True

    def hush(self) -> None:
        """What the mind says after this about the same words is still said."""
        for x in self._unsettled():
            if not x.number:
                x.heard = Heard.NOT  # his body hasn't got it, and never will
        if self._body and self._unsettled() and self._stopping is None:
            self._body.say(Hush())  # and it will tell how much was heard
            self._stopping = self._clock()
        self._pending, self._before = [], ""
        self._settle()

    def look(self, name: str) -> None:
        if name not in self._looks and name not in LOOKING:
            raise KeyError(name)
        self._pending.append(name)

    def ask(self) -> None:
        self.over = True
        if not self._lines:
            self._rest()
            self._free()

    def took(self, first: float) -> None:
        """Spoken says it better."""

    def trouble(self, trouble: Trouble) -> None:
        """The light on his back says it: Senses.claude."""

    # ---- for senses.py ----

    @property
    def busy(self) -> bool:
        """Is there a sentence that nobody knows the end of?"""
        return bool(self._lines)

    def here(self, body: Body | None) -> None:
        """Whose mouth this is now. Nobody knows how much was heard of what the last
        one had."""
        if body is self._body:
            return
        for x in self._unsettled():
            x.heard = Heard.UNKNOWN if x.number else Heard.NOT
        self._body, self._moved, self._stopping = body, False, None
        self._quiet = 0.0
        self._pending, self._before = [], ""
        self.finish()

    def answering(self, number: int, ended: float, direction: float | None) -> None:
        """The mind has been given this, and may answer it. Nothing older."""
        self._current, self._ended = number, ended
        self._direction = direction
        self.begun = self.over = False
        self.show("thinking")

    def called(self, direction: float | None) -> None:
        """By name. His body has stopped already, but a sentence may be on its way."""
        self.cut_off()
        self._direction = direction
        self.show("listening")

    def cut_off(self) -> None:
        """Somebody has, and nothing more is heard of any of it."""
        for x in self._unsettled():
            x.by_name = True
        self.hush()
        self.finish()

    def leaving(self) -> None:
        """What he has now are his last words, and his name doesn't end them."""
        self._leaving = True

    def once_more(self) -> None:
        """His body has stopped at his name. It may tell before that or after it what it
        had, and a sentence may be on its way."""
        self._named = self._clock()
        if self._body:
            self._body.say(Hush())
        self._say_again()

    def _say_again(self) -> None:
        if self._named is None or self._clock() - self._named >= ANSWERS:
            return
        for i, x in enumerate(self._lines):
            if x.stopped is None or x.heard is not None:
                continue
            _, heard = x.stopped
            line = _Line(x.sentence, x.answers, x.ended, looks=x.looks)
            line.lesson = x.lesson
            line.again = x.again or heard is not Heard.NOT
            if (x.again and heard is not Heard.NOT) or not self._spell(line):
                x.heard, x.by_name = heard, True
                continue
            x.heard = heard  # so that nothing more of it is sent
            self._lines[i] = line
        self._settle()
        self.poke()

    def says(self, words: str) -> bool:
        """Are they in what he's saying, or was just now? Then it may have been him."""
        now = self._clock()
        said = [w for at, w in self._lately if now - at < LATELY]
        said += [x.sentence.words for x in self._unsettled() if x.number]
        return f" {_plain(words)} " in f" {_plain(' '.join(said))} "

    def take_back(self) -> None:
        """They went on, so nothing more is heard of the answer. What he says unasked
        is left alone, if it isn't mixed up with it."""
        if self.begun:
            self.hush()
        self.finish()

    def finish(self) -> None:
        """He says what his body has already, and no more of the answer."""
        for x in self._unsettled():
            if not x.number and x.answers is not None:
                x.heard = Heard.NOT
        self._current = None
        self.begun, self.over = False, True
        self._settle()

    def given(self, number: int) -> tuple[str, int | None] | None:
        """The words of a sentence that his body has, and what they answer."""
        for x in self._unsettled():
            if x.number == number:
                return x.sentence.words, x.answers
        return None

    def speaking(self, m: Speaking) -> None:
        """What his body says about a sentence that it was given."""
        for x in self._unsettled():
            if x.number != m.number:
                continue
            match m.what:
                case Said.STARTED:
                    x.began, x.after = True, m.delay
                    self._begins(x)
                case Said.ENDED:
                    x.heard = Heard.PARTLY if x.cut else Heard.WHOLE
                case Said.STOPPED:
                    heard = Heard.PARTLY if m.played > 0 else Heard.NOT
                    if self._leaving:
                        x.stopped = self._clock(), heard
                    else:
                        x.heard = heard
        self._say_again()
        self._settle()
        self.poke()

    def sleepy(self, part: Part, yes: bool) -> None:
        """While something of his is being started again he looks it, whatever else he
        would show."""
        before = bool(self._sleepy)
        self._sleepy = self._sleepy | {part} if yes else self._sleepy - {part}
        if before != bool(self._sleepy):
            self.show("listening")

    def moved(self, by_hand: bool) -> None:
        self._moved = by_hand

    @property
    def led(self) -> bool:
        """Has somebody just turned his head by hand?"""
        return self._moved

    def looks_away(self, yes: bool) -> None:
        """While he takes a picture, his looks don't move his head."""
        self._away = yes

    def show(self, name: str) -> None:
        """At once, if his looks have one of that name."""
        if self._body is None:
            return
        if self._sleepy:
            self._body.say(SLEEPY)
        elif look := self._looks.get(name):
            self._body.say(look)
        elif name in LOOKING and not self._moved and not self._away:
            self._body.say(Move(self._towards(name.removeprefix("look: ")), PACE))

    def poke(self) -> None:
        """Something has changed, so a sentence that waited may be able to go."""
        self._poked.set()

    async def run(self) -> None:
        """For as long as the program runs."""
        async with asyncio.TaskGroup() as both:
            both.create_task(self._keep_well())
            both.create_task(self._send_all())

    def tick(self) -> None:
        """A few times a second. A body that never says how far it got holds nothing
        up for long."""
        now = self._clock()
        given_up = self._stopping is not None and now - self._stopping >= ANSWERS
        for x in self._unsettled():
            if x.stopped and now - x.stopped[0] >= ANSWERS:
                x.heard = x.stopped[1]  # it wasn't for his name
        self._settle()
        lost = [x for x in self._unsettled() if x.number and now >= x.until]
        if not given_up and not lost:
            return
        for x in lost:
            x.heard = Heard.UNKNOWN
        for x in self._unsettled():
            if given_up and x.number:
                x.heard = Heard.PARTLY if x.began else Heard.NOT
        self._settle()
        self.poke()

    # ---- inside ----

    def _unsettled(self) -> list[_Line]:
        return [x for x in self._lines if x.heard is None]

    def _settle(self) -> None:
        while self._lines and (heard := self._lines[0].heard) is not None:
            x = self._lines.popleft()
            after = x.after if x.began and heard is not Heard.NOT else None
            if x.lesson:
                x.lesson(heard is Heard.WHOLE)
            else:
                self._tell(Spoken(x.answers, x.sentence, heard, x.by_name, after))
            if x.number:
                self._lately.append((self._clock(), x.sentence.words))
            if not self._lines and self.over:
                self._rest()
        if not any(x.number for x in self._lines):
            self._stopping = None
        if not self._lines:
            self._free()

    def _rest(self) -> None:
        """He has said it all. A look that came last is how he stays."""
        looks, self._pending = self._pending, []
        for name in looks or ["listening"]:
            self.show(name)

    def _begins(self, x: _Line) -> None:
        for name in x.looks or ["speaking"]:
            self.show(name)

    def _towards(self, way: str) -> tuple[float, float, float]:
        assert way in WAYS
        turn = self._direction or 0.0
        nod = {"up": UP, "down": DOWN}.get(way, LEVEL)
        return nod, 0.0, {"left": TURN, "right": -TURN}.get(way, turn)

    # ---- sending ----

    def _may_go(self, x: _Line) -> bool:
        if x.answers is not None and not self.begun and self._talking():
            return False  # they're saying something. Perhaps they hadn't finished
        if self._stopping is not None or any(y.stopped for y in self._unsettled()):
            return False
        return sum(bool(y.number) for y in self._unsettled()) < AHEAD

    async def _send_all(self) -> None:
        while True:
            await self._poked.wait()
            self._poked.clear()
            while x := next((x for x in self._unsettled() if not x.number), None):
                try:
                    if not await self._send(x):
                        break
                except Exception as e:
                    self._broke(x, e)

    async def _send(self, x: _Line) -> bool:
        """False: it can't go yet. Its first piece is made meanwhile."""
        if x.first is None:
            x.first = await self._apart(lambda: _some(x.pieces))
        if x.heard is not None:
            return True  # dropped meanwhile
        if not self._may_go(x) or self._body is None:
            return False
        self._next += 1
        body, x.number = self._body, self._next
        if x.answers is not None:
            self.begun = True
        body.say(Speak(x.number, x.ended, x.named))
        piece = x.first
        while piece:
            for part in _parts(piece):  # all of it may be too much for one message
                body.say(Voice(part))
            x.length += len(piece) / 2 / VOICE_RATE
            piece = await self._apart(lambda: _some(x.pieces))
            if x.heard is not None or x.stopped or self._stopping is not None:
                return True  # he was stopped, and his body wants no more of it
        self._ends(x, body)
        return True

    def _ends(self, x: _Line, body: Body) -> None:
        body.say(SpeakEnd())
        self._quiet = max(self._quiet, self._clock()) + x.length
        x.until = self._quiet + LOST

    # ---- when his voice crashes ----

    def _broke(self, x: _Line, e: Exception) -> None:
        if x.heard is None:
            if x.number and self._body:
                x.cut = True
                self._ends(x, self._body)  # he ends with what he has
            else:
                x.heard = Heard.NOT
        for y in self._unsettled():
            if not y.number:
                y.heard = Heard.NOT  # it's from the same voice
        self._crash(e)
        self._settle()

    def _crash(self, e: Exception) -> None:
        self._crashed(e)
        if self._voice is not None:
            self._voice = None
            self._unwell()
            self._gone_wrong.set()

    def _unwell(self) -> None:
        self.sleepy(Part.VOICE, True)
        self._tell(Unwell(Part.VOICE, well=False))

    async def _keep_well(self) -> None:
        wait, most = AGAIN
        told = False
        while True:
            self._gone_wrong.clear()
            try:
                self._voice = await self._apart(self._load)
            except Exception as e:
                self._crashed(e)
                if not told:
                    self._unwell()
                    told = True
                await asyncio.sleep(wait)
                wait = min(2 * wait, most)
                continue
            if told:
                self.sleepy(Part.VOICE, False)
                self._tell(Unwell(Part.VOICE, well=True))
            wait, _ = AGAIN
            self.ready.set()
            await self._gone_wrong.wait()
            told = True
            await asyncio.sleep(wait)
