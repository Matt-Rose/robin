"""Which of today's voices is it, if it's nobody whom he has learnt?

    today = Today(day)              # `day` says which day of his it is
    today.which(utterance.voices)   # TodaysVoice(2, 0.95), or None: he can't say

So somebody has to say their name only once: the mind sees that later lines have the
same number, and puts the name to it. This file never knows a name.

**A number may cover only one person, and one person may have two.** The first would put
words in the wrong mouth, and the second only has him ask again. So a voice joins an
earlier one only if it's much like it, it's a new one only if it's like none, and in
between it gets no number. The limits come from public recordings of children and
adults: interface/README.md, "Which voice is which today". **None of them were
related.**

**It's all in memory, and gone when the day is over.** This file can't keep anything.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from robin.between import TodaysVoice
from robin.interface.learnt import Numbers, average
from robin.interface.whose_voice import Voice, whole as enough

SAME = 0.6  # as much alike as this, or he doesn't say that it's one person
NEW = 0.2  # less like all of them than this, or he doesn't say that it's another
AHEAD = 0.1  # more like one of them than like the next, or he can't say which
PARTS = 0.4  # of one utterance. Less alike, and two people may have said it
# How often each was right on the recordings: 99 and 93 to 96 times in 100. A little
# less here, because those were made for it to be easy.
JOINED, FIRST = 0.95, 0.9
MOST = 20  # voices at once. A television has many


@dataclass
class _One:
    number: int
    total: Numbers = field(repr=False)  # of all that was said with it

    def like(self, voice: Numbers) -> float:
        return float(self.total @ voice / np.linalg.norm(self.total))


def _whole(voices: Sequence[Voice]) -> Numbers | None:
    """What one person said, as one. None: it's too short, or perhaps two people's."""
    if not voices or not all(map(enough, voices)):
        return None
    each = np.stack([x.numbers for x in voices])
    return average(each) if float((each @ each.T).min()) >= PARTS else None


class Today:
    def __init__(self, day: Callable[[], date]) -> None:
        self._day, self._was = day, day()
        self._last = 0
        self._each: list[_One] = []  # whoever spoke last is at the end

    def tidy(self) -> None:
        """Call it now and then, so that nothing outlasts its day."""
        if (day := self._day()) != self._was:
            self._was, self._last = day, 0
            self._each.clear()

    def which(self, voices: Sequence[Voice]) -> TodaysVoice | None:
        self.tidy()
        voice = _whole(voices)
        if voice is None:
            return None
        found = sorted(((x.like(voice), x) for x in self._each), key=lambda x: -x[0])
        likes = [like for like, _ in found]
        if not likes or likes[0] < NEW:
            return self._begin(voice)
        if likes[0] < SAME or (len(likes) > 1 and likes[0] - likes[1] < AHEAD):
            return None
        one = found[0][1]
        one.total = one.total + voice
        self._each.remove(one)
        self._each.append(one)
        return TodaysVoice(one.number, JOINED)

    def like(self, number: int) -> Numbers | None:
        """How that one sounds, as far as he has heard. None: there's no such voice, or
        too many have come since."""
        self.tidy()
        each = (x.total for x in self._each if x.number == number)
        return next((x / np.linalg.norm(x) for x in each), None)

    def _begin(self, voice: Numbers) -> TodaysVoice:
        self._last += 1
        self._each = [*self._each, _One(self._last, voice)][-MOST:]
        return TodaysVoice(self._last, FIRST)
