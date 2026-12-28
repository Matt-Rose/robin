"""He says how to hold the chart while an eye is measured. For measure_lens.py.

    coach = Coach(eye, taking)
    line = coach.look(seen, kept, at)       # after every picture. None: nothing to say
    mouth = Mouth(body, made, tell)
    if line and not mouth.busy(at): mouth.say(line, at)

Whoever holds the chart faces him and can't see a screen. So each line is short, and
left and right are theirs, not his. He says one thing, waits until it's been said, and
then goes by what he sees by that time: a line is never kept for later.
"""

import asyncio
from collections import Counter
from collections.abc import AsyncIterable, Callable, Mapping
from contextlib import suppress
from enum import StrEnum
from typing import Protocol

import numpy as np

from robin.body.wire import Eye, Said, Speak, SpeakEnd, Speaking, Voice, Wish
from robin.interface import chart
from robin.interface.chart import Seen, Taking
from robin.interface.lens import Array
from robin.interface.lines import Made

LOST = 2.0  # s without the chart, before he says so
AGAIN = 5.0  # s until he says the same thing again
AWAKE = 40.0  # s. He falls asleep after 60 in which nobody has spoken, by his own ears
TOO_LONG = 10.0  # s. If he hasn't said by then that a line is over, go on without it
TIPPED = 12.0  # degrees that count as tilted
FEW = 0.2, 0.33  # of his view, across and down. Less than that is "a bit"
WIDER = np.array([16 / 9, 1])  # than it's high
AWAY = {Eye.RIGHT: (220, 700), Eye.LEFT: (900, 2000)}  # mm, about: README, step 3 and 5
PIECE = 1 << 15  # bytes of sound in one message


class Line(StrEnum):
    """All that he can say here. LEFT is the left of the one who holds the chart."""

    START = "Hold the chart up in front of me."
    LOST = "I can't see the chart."
    LEFT = "To your left."
    LEFT_A_BIT = "A bit to your left."
    RIGHT = "To your right."
    RIGHT_A_BIT = "A bit to your right."
    UP = "Higher."
    UP_A_BIT = "A bit higher."
    DOWN = "Lower."
    DOWN_A_BIT = "A bit lower."
    CLOSER = "Closer to me."
    BACK = "Further away from me."
    TOP = "Tip the top towards me."
    BOTTOM = "Tip the bottom towards me."
    LEFT_SIDE = "Turn the left side towards me."
    RIGHT_SIDE = "Turn the right side towards me."
    STILL = "Now hold it still."
    OTHER = "I have that one. Tilt it another way."
    GOT = "Got it."
    HALF = "Got it. That's half of them."
    TALK = "Say something, or I'll fall asleep."
    THINK = "Let me work that out."
    MORE = "A few more, please."
    DONE = "That's all I need. Thank you."
    BAD = "Those pictures don't agree. Is the chart quite flat?"
    STAND = "Stand the chart up, about a metre away, and leave it there."
    TURN = "Turn my head a little, and let go."


class Body(Protocol):
    def say(self, m: Wish, /) -> None: ...


def tilt(seen: Seen, eye: Eye) -> tuple[Array, Line | None]:
    """Where the chart is, in mm: ahead, left and up. And which edge is nearer to him,
    if one is. The lens isn't known yet, so it goes by what the maker says of it."""
    middle, normal = chart.stands(seen, chart.guess(eye, seen.size))
    ahead = middle / np.linalg.norm(middle)
    # How much each edge comes towards him, as it's held: it may be upside down.
    lean: dict[Line, float] = {}
    for way, more, less in (
        (np.array([0.0, 0, 1]), Line.TOP, Line.BOTTOM),
        # His left is on the right of the one who faces him.
        (np.array([0.0, 1, 0]), Line.RIGHT_SIDE, Line.LEFT_SIDE),
    ):
        across = way - (way @ ahead) * ahead
        across /= np.linalg.norm(across)
        angle = float(np.degrees(np.arctan2(normal @ across, normal @ ahead)))
        lean[more], lean[less] = angle, -angle
    most = max(lean, key=lambda x: lean[x])
    return middle, most if lean[most] >= TIPPED else None


def _far(off: Array) -> float:
    return float(np.linalg.norm(off * WIDER))


class Coach:
    def __init__(self, eye: Eye, taking: Taking, anywhere: bool = False) -> None:
        self._eye, self._taking = eye, taking
        self._anywhere = anywhere  # any distance will do: that's what's being tried
        self._goal: tuple[int, int] | None = None
        self._tilts: Counter[Line] = Counter()
        self._saw: float | None = None  # when the chart was last seen

    def look(self, seen: Seen | None, kept: bool, at: float) -> Line | None:
        """`kept`: this picture was worth keeping."""
        if self._saw is None:
            self._saw = at
        if seen is None:
            if at - self._saw < LOST:
                return None
            return Line.LOST if self._taking.kept else Line.START
        self._saw = at
        middle, tipped = tilt(seen, self._eye)
        if kept:
            self._goal = None
            if tipped:
                self._tilts[tipped] += 1
            half = len(self._taking.kept) == chart.ENOUGH // 2
            return Line.HALF if half else Line.GOT
        near, far = AWAY[self._eye]
        mm = float(np.linalg.norm(middle))
        if not self._anywhere and not near <= mm <= far:
            return Line.CLOSER if mm > far else Line.BACK
        return self._place(seen) or self._tip(tipped) or self._hold(seen)

    def _aim(self, seen: Seen) -> tuple[int, int]:
        """The part that's still missing and nearest, until there's a picture of it."""
        if self._goal is None:
            have = self._taking.cells()
            every = [
                (x, y) for y in range(chart.CELLS[1]) for x in range(chart.CELLS[0])
            ]
            fewest = min(have[c] for c in every)
            some = self._taking.missing or [c for c in every if have[c] == fewest]
            now = seen.spots.mean(axis=0) / seen.size
            self._goal = min(some, key=lambda c: _far(chart.middle(c) - now))
        return self._goal

    def _place(self, seen: Seen) -> Line | None:
        """It counts as there as soon as any corner is, as it does in Taking."""
        goal = self._aim(seen)
        if (chart.parts(seen) == goal).all(axis=1).any():
            return None
        off = chart.middle(goal) - seen.spots / seen.size
        x, y = off[np.linalg.norm(off * WIDER, axis=1).argmin()].tolist()
        if abs(x) * WIDER[0] >= abs(y):  # the left of the picture is their right
            few = Line.RIGHT_A_BIT, Line.LEFT_A_BIT
            return (few if abs(x) < FEW[0] else (Line.RIGHT, Line.LEFT))[x > 0]
        few = Line.UP_A_BIT, Line.DOWN_A_BIT
        return (few if abs(y) < FEW[1] else (Line.UP, Line.DOWN))[y > 0]

    def _tip(self, tipped: Line | None) -> Line | None:
        """The first picture in each part may be held anyhow. The next should be tilted,
        in whichever way there's been least of: that tells most about a lens."""
        if not self._goal or not self._taking.cells()[self._goal]:
            return None
        ways = Line.TOP, Line.LEFT_SIDE, Line.BOTTOM, Line.RIGHT_SIDE
        least = min(self._tilts[w] for w in ways)
        if tipped and self._tilts[tipped] == least:
            return None
        return next(w for w in ways if self._tilts[w] == least)

    def _hold(self, seen: Seen) -> Line:
        return Line.OTHER if self._taking.have(seen) else Line.STILL


class Mouth:
    """Prints each line, and says it too if there's sound for it."""

    def __init__(
        self, body: Body, made: Mapping[Line, Made], tell: Callable[[str], None]
    ) -> None:
        self._body, self._made, self._tell = body, made, tell
        self._number = 0
        self._since: float | None = None  # he's been saying something since then
        self._last: tuple[Line, float] | None = None
        self._asked: float | None = None  # when somebody was last asked to speak

    @property
    def speaking(self) -> bool:
        return self._since is not None

    def busy(self, at: float) -> bool:
        return self._since is not None and 0 <= at - self._since < TOO_LONG

    def hear(self, m: Speaking) -> None:
        if m.number == self._number and m.what is not Said.STARTED:
            self._since = None

    def guide(self, line: Line | None, at: float) -> None:
        """Says it, unless he's still speaking or has only just said it."""
        got = Line.GOT, Line.HALF
        if self.busy(at) and (
            line not in got or (self._last and self._last[0] in got)
        ):  # only that is worth waiting for: it's said after what he's saying now
            return
        if self._asked is None:
            self._asked = at
        if self._made and at - self._asked >= AWAKE:
            self._asked = at
            self.say(Line.TALK, at)
        elif line and not (
            self._last and self._last[0] is line and 0 <= at - self._last[1] < AGAIN
        ):
            self.say(line, at)

    async def finish(self, body: AsyncIterable[object]) -> None:
        """Until he has said it all, or has gone."""
        with suppress(TimeoutError):
            async with asyncio.timeout(TOO_LONG):
                if self.speaking:
                    async for e in body:
                        if isinstance(e, Speaking):
                            self.hear(e)
                        if not self.speaking:
                            return

    def say(self, line: Line, at: float) -> None:
        self._last = line, at
        self._tell(line.value)
        if made := self._made.get(line):
            self._number += 1
            self._since = at
            self._body.say(Speak(self._number, None, made.named))
            for i in range(0, len(made.sound), PIECE):
                self._body.say(Voice(made.sound[i : i + PIECE]))
            self._body.say(SpeakEnd())
