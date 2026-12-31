"""Was it meant for him? What the Mac can tell, for his mind to weigh up.

    turns = Turns()
    turns.called(woken.direction)           # his name
    turns.sound(sound.taken)                # each piece, so that it knows the Pi's time
    turns.speaks(speaking, words, answers)  # how far he has got with a sentence
    turns.his_own(utterance)                # True: it was his own voice. Drop it
    turns.clues(utterance, number)          # Clues, to go with the words

It only collects evidence, and Claude decides. The one thing that it settles by itself
is what his microphones heard of his own voice, and there it's strict: a sentence that's
dropped is never looked at for whether somebody is in trouble. So all of it has to be
what he was saying, in that order and at that time, and it has to be FEWEST words. Any
other goes to the mind, which is told that it came while he was speaking.

**Where a voice comes from is weak evidence.** It's measured from his body, and a voice
behind him sounds like one in front of him. So `same_place` can be True of two people.
It's forgotten when his wheels have turned, because then every direction is another one.
Nobody has tried it with the real microphones yet: the numbers are guesses.

No I/O and no clock: all times are the Pi's, in s.
"""

import re
from collections import deque
from typing import NamedTuple

from robin.between import Clues
from robin.body.wire import Said, Speaking, Wheels
from robin.interface.hearing import Utterance

SAME = 20.0  # degrees between two voices from one place, at most. A guess
ROLLED = 20.0  # mm that one of his wheels has turned, and he isn't where he was
FEWEST = 3  # words. Fewer may be somebody who says the same thing as he does
NEAR = 0.7  # s that his own words may seem to be from where they ought to be. A guess
KEPT = 20  # sentences of his, and of theirs


class _Own(NamedTuple):
    """A sentence of his that people heard, or some of one."""

    words: str
    began: float
    ended: float
    whole: bool


class _Begun(NamedTuple):
    words: str
    at: float


def _plain(words: str) -> list[str]:
    return re.findall(r"[\w']+", words.lower())


class Turns:
    def __init__(self) -> None:
        self.forget()

    def forget(self) -> None:
        """He's asleep, or has just been woken."""
        self._now: float | None = None
        self._begun: dict[int, _Begun] = {}
        self._own: deque[_Own] = deque(maxlen=KEPT)
        self._rolled: tuple[int, float, float] | None = None
        self.moved()

    def moved(self) -> None:
        """He isn't where he was, so every direction is another one."""
        self._places: deque[tuple[int, float]] = deque(
            maxlen=KEPT
        )  # whose words, where
        self._with: float | None = None  # where whoever he's talking to is

    # ---- what happens ----

    def called(self, direction: float | None) -> None:
        self._with = direction

    def sound(self, taken: float) -> None:
        self._now = taken

    def speaks(self, m: Speaking, words: str, answers: int | None) -> None:
        """`answers`: the number of what it's an answer to. So he's talking to whoever
        said that, and not to a television that he let pass."""
        if self._now is None:
            return
        if m.what is Said.STARTED:
            self._begun[m.number] = _Begun(words, self._now)
            for number, place in self._places:
                if number == answers:
                    self._with = place
        elif (x := self._begun.pop(m.number, None)) and m.played > 0:
            whole = m.what is Said.ENDED
            self._own.append(_Own(x.words, x.at, x.at + m.played, whole))

    def drives(self, m: Wheels) -> bool:
        """True: he has rolled."""
        now = m.boot, *m.odometer
        if self._rolled is None:
            self._rolled = now
        boot, left, right = self._rolled
        if boot != m.boot or max(abs(now[1] - left), abs(now[2] - right)) > ROLLED:
            self._rolled = now
            self.moved()
            return True
        return False

    # ---- what it says ----

    def clues(self, u: Utterance, number: int) -> Clues:
        same = None
        if u.direction is not None:
            if self._with is not None:
                same = abs(u.direction - self._with) <= SAME
            self._places.append((number, u.direction))
        return Clues(same_place=same, over_him=u.over_him, since=self._since(u))

    def _since(self, u: Utterance) -> float | None:
        if u.over_him or not self._own:
            return None
        return max(u.began - self._own[-1].ended, 0.0)

    def his_own(self, u: Utterance) -> bool:
        heard = _plain(u.words)
        if not u.over_him or len(heard) < FEWEST:
            return False
        said = [x for own in self._own if own.whole for x in _spread(own)]
        for i in range(len(said) - len(heard) + 1):
            part = said[i : i + len(heard)]
            if (
                [word for word, _, _ in part] == heard
                and abs(part[0][1] - u.began) <= NEAR
                and abs(part[-1][2] - u.ended) <= NEAR
            ):
                return True
        return False


def _spread(own: _Own) -> list[tuple[str, float, float]]:
    """Each of its words, and about when it began and ended: by its letters."""
    words = _plain(own.words)
    each = (own.ended - own.began) / max(sum(len(w) + 1 for w in words), 1)
    out: list[tuple[str, float, float]] = []
    at = own.began
    for w in words:
        end = at + (len(w) + 1) * each
        out.append((w, at, end))
        at = end
    return out
