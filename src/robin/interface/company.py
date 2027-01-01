"""Who is there, and which of them spoke?

    company = Company(learnt)                       # the faces that he has learnt
    company.saw(at, people)                         # after each look
    company.spoke(likes, direction, words, people)  # a Talk: who, there, and lately

A face counts for what was said only if it's the only one where the voice came from.
With two there, or no direction, the faces say who may be there, and not who spoke.

**`there` is who was seen while it was being said,** give or take NOW. His mind may let
them hear again what was told in confidence then, so somebody who went out a minute
before mustn't be in it. They're in `lately`, which is for games and such.

**It never says that somebody is alone with him.** He sees only what's in front of him.
And a voice behind him sounds like one in front, so the face there may be another's.

Only for as long as he's awake, and in memory. No I/O and no clock: all times are the
Pi's, in s.
"""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, replace

import numpy as np

from robin.interface.around import NEAR, Somebody
from robin.interface.learnt import Likened, average
from robin.interface.together import Face, Likes, Who, judge

STRONG = 14.5  # faces.Look.strength. Two thirds of what's weaker looks like nobody
NOW = 2.0  # s before the words or after them
LATELY = 300.0  # s. Longer ago than that, and it says nothing about who's there


@dataclass(frozen=True)
class Talk:
    who: Who
    there: tuple[Who, ...] = ()  # the surest first. One who's nobody is somebody else
    lately: tuple[tuple[Who, float], ...] = ()  # and how many s ago. The last first


class Company:
    def __init__(
        self,
        learnt: Likened,
        children: Callable[[], Collection[str]] = tuple,  # their names, just now
    ) -> None:
        self._learnt, self._children = learnt, children
        self.forget()

    def forget(self) -> None:
        self._last: dict[str, tuple[float, Who]] = {}

    @property
    def nobody_learnt(self) -> bool:
        return self._learnt.empty

    def saw(self, at: float, people: Sequence[Somebody]) -> None:
        for x in people:
            self._note(self._judge(None, x), at)

    def spoke(
        self,
        voice: Likes | None,
        direction: float | None,
        words: tuple[float, float],  # when they began and ended
        people: Sequence[Somebody],  # seen then, give or take NOW
    ) -> Talk:
        where = [
            x
            for x in people
            if direction is not None and abs(x.left - direction) <= NEAR
        ]
        speaker = where[0] if len(where) == 1 else None
        who = self._judge(voice, speaker)
        there = [self._judge(None, x) for x in people if x is not speaker]
        self._note(who, words[1])
        here = {x.person for x in (who, *there)}
        others = (x for x in there if x.person is None or x.person != who.person)
        before = sorted(self._last.values(), key=lambda one: -one[0])
        return Talk(
            who,
            tuple(_each_once(others)),
            tuple(
                (x, words[1] - at)
                for at, x in before
                if x.person not in here and words[1] - at <= LATELY
            ),
        )

    def _note(self, who: Who, at: float) -> None:
        if who.person is not None:
            self._last[who.person] = at, replace(who, both=False)

    def _judge(self, voice: Likes | None, x: Somebody | None) -> Who:
        return judge(voice, self._face(x) if x else None, self._children())

    def _face(self, x: Somebody) -> Face | None:
        """By all of the looks at them together: each has something of its own."""
        if not x.looks:
            return None
        middle = average(np.stack([y.numbers * y.strength for y in x.looks]))
        clear = max(y.strength for y in x.looks) >= STRONG
        return Face(self._learnt.likes(middle), clear)


def _each_once(people: Iterable[Who]) -> list[Who]:
    """Nobody is in two places. Whoever he doesn't know may be several."""
    out: list[Who] = []
    for x in sorted(people, key=lambda x: -x.sure):
        if x.person is None or x.person not in {y.person for y in out}:
            out.append(x)
    return out
