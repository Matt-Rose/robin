"""What people say, as words, once they've finished saying it.

    hearing = Hearing(models, home.people)
    for said in hearing.hear(piece):      # each Sound from the Pi, in order
        said.words, said.ended            # `ended` is what Speak.answers wants
    hearing.forget()                      # when no more will come: he's asleep, say

**People stop in the middle, and nobody can always tell that from the end.** So words
come early, and are taken back if they go on: what's said within REJOIN comes together
with what was said before it, marked `again`. Whoever uses this must therefore

    say nothing while `hearing.talking`, and
    drop what an utterance started when one with `again` comes.

`hear` blocks for about 0.1 s at each pause, so call it from one thread of its own, not
from the program's loop. Pieces that come meanwhile can wait: they lose nothing.
A sound is dropped REJOIN after its last word, and never written down. The models
themselves are in hearing_models.py. Design: agent/README.md, "Hearing".
"""

import re
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, median

import numpy as np
from numpy.typing import NDArray

from robin.agent.private import Person
from robin.body.wire import RATE, Sound

type Samples = NDArray[np.float32]  # at RATE, from -1 to 1

MODELS = Path("~/.cache/robin/hearing")  # where `pixi run agent-fetch` puts them

STEP = 512  # samples, 32 ms: what Speech takes at a time
VOICE, STILL = 0.5, 0.35  # how sure Speech must be to begin, and to carry on
BEFORE = 0.3  # s kept from before a voice, because the first letter is a quiet one
LEAST = 0.1  # s of voice. Less was a click or a knock
CLEAR = 0.8  # how sure Speech must be, on average. Music that fools it gets 0.5 to 0.7

LOOK = 0.2  # s of quiet. Then the words so far are looked at
UNFINISHED = 1.2  # s to wait if they stop in the middle: "Can you tell me about the"
REJOIN = 1.2  # s after the last word. Whatever comes sooner belongs to it
ENDS = 0.02  # how likely words must be to end there. Set on made-up speech

LONG = 20.0  # s. After this, any quiet will do: the model gets worse at long sounds
LONGEST = 30.0  # s, whether or not it's quiet
GAP = 0.05  # s missing between two pieces before it counts as one


@dataclass(frozen=True)
class Models:
    speech: Callable[[Samples], float]  # is there a voice in this STEP? 0 to 1
    forget: Callable[[], None]  # what Speech remembers of the steps before
    text: Callable[[Samples], str]
    whole: Callable[[str], float]  # could a sentence end after these words? 0 to 1


@dataclass(frozen=True)
class Utterance:
    words: str  # with the names put right, as far as the people file can
    heard: str  # before that. It may have been right: "two pence" isn't always Tuppence
    began: float  # both in s on the Pi's clock
    ended: float  # the end of the voice, not of the wait
    again: bool  # they hadn't finished: this is the one before and what came after it
    while_speaking: bool  # some of it may be his own voice
    direction: float | None  # degrees, left is +. The middle one of what the chip said


class Names:
    """Puts right what the people file says a name is misheard as."""

    def __init__(self, people: Sequence[Person]) -> None:
        self._names = {
            " ".join(miss.lower().split()): p.name
            for p in people
            for miss in p.near_misses
        }
        longest_first = sorted(self._names, key=len, reverse=True)
        either = "|".join(re.escape(x).replace(r"\ ", r"\s+") for x in longest_first)
        self._any = re.compile(rf"(?<!\w)(?:{either})(?!\w)", re.IGNORECASE)

    def right(self, words: str) -> str:
        if not self._names:
            return words
        return self._any.sub(
            lambda m: self._names[" ".join(m[0].lower().split())], words
        )


class Hearing:
    def __init__(self, models: Models, people: Sequence[Person]) -> None:
        self._models = models
        self._names = Names(people)
        self.forget()

    def forget(self) -> None:
        """Drop all of it: he has gone to sleep, or been woken afresh."""
        self._models.forget()
        self._rest = np.zeros(0, np.float32)  # less than a step
        self._next: float | None = None  # when the next piece should begin
        self._drop()

    def _drop(self) -> None:
        self._steps: deque[Samples] = deque(maxlen=round(BEFORE * RATE / STEP))
        self._talking = False
        self._voiced: list[float] = []  # how sure Speech was of each step with a voice
        self._began = self._ended = 0.0
        self._wait: float | None = None  # s of quiet to wait for. None: not looked yet
        self._heard = ""
        self._given = ""  # what has been given out of it already
        self._while_speaking = False
        self._directions: list[float] = []

    @property
    def talking(self) -> bool:
        """Is somebody in the middle of saying something, a pause included?"""
        return self._talking

    def hear(self, piece: Sound) -> list[Utterance]:
        """What was finished by this piece: nearly always nothing."""
        said: list[Utterance] = []
        if self._next is not None:
            missing = piece.taken - self._next
            if missing < -GAP:  # the Pi's clock went back: it has started again
                self.forget()
            elif missing > GAP:
                said += self._quiet(piece.taken, missing)
        sound = (np.frombuffer(piece.data, "<i2") / 32768).astype(np.float32)
        self._next = piece.taken + len(sound) / RATE
        return said + self._take(sound, piece, self._next)

    def _quiet(self, until: float, missing: float) -> list[Utterance]:
        """Sound that never came counts as quiet. No more of it than ends a sentence."""
        size = round(min(missing, UNFINISHED + 2 * STEP / RATE) * RATE)
        nobody = Sound(b"", until)
        # When it's cut short, the times in it are late, but nobody says anything then.
        return self._take(np.zeros(size, np.float32), nobody, until)

    def _take(self, sound: Samples, piece: Sound, end: float) -> list[Utterance]:
        said: list[Utterance] = []
        self._rest = np.concatenate([self._rest, sound])
        while len(self._rest) >= STEP:
            step, self._rest = self._rest[:STEP], self._rest[STEP:]
            if whole := self._step(step, piece, end - len(self._rest) / RATE):
                said.append(whole)
        return said

    def _step(self, step: Samples, piece: Sound, now: float) -> Utterance | None:
        sure = self._models.speech(step)
        voice = sure >= (STILL if self._talking else VOICE)
        if self._given and not self._talking and now - self._ended > REJOIN:
            self._drop()
        if voice and not self._talking:
            self._talking = True
            if not self._given:
                self._began = now - STEP / RATE
                self._steps = deque(self._steps)  # from now on it keeps everything
        self._steps.append(step)
        if not self._talking:
            return None
        if voice:
            self._voiced.append(sure)
            self._ended = now
            self._wait = None
            self._while_speaking |= piece.while_speaking
            if piece.direction is not None:
                self._directions.append(piece.direction)
        quiet = now - self._ended
        if self._wait is None and quiet >= LOOK:
            self._wait = self._look()
        if self._wait is not None and quiet >= self._wait:
            return self._finish()
        if now - self._began >= LONGEST:
            self._look()
            return self._finish()
        return None

    def _look(self) -> float:
        """The words so far, and how much quiet would mean that there are no more."""
        self._heard = ""
        if len(self._voiced) * STEP / RATE < LEAST or fmean(self._voiced) < CLEAR:
            return UNFINISHED
        sound = np.concatenate(self._steps)
        self._heard = self._models.text(sound)
        if self._ended - self._began >= LONG:
            return LOOK
        return LOOK if self._models.whole(self._heard) >= ENDS else UNFINISHED

    def _finish(self) -> Utterance | None:
        heard, before = self._heard, self._given
        whole = Utterance(
            self._names.right(heard),
            heard,
            self._began,
            self._ended,
            bool(before),
            self._while_speaking,
            median(self._directions) if self._directions else None,
        )
        if self._ended - self._began >= LONG or not re.search(r"\w", heard):
            self._drop()
        else:  # kept for a moment longer, in case they go on
            self._talking, self._given = False, heard
        return whole if re.search(r"\w", heard) and heard != before else None
