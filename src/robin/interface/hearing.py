"""What people say, as words, once they've finished saying it.

    hearing = Hearing(models, home.names)
    for said in hearing.hear(piece):      # each Sound from the Pi, in order
        said.words, said.ended            # `ended` is what Speak.answers wants
    hearing.forget()                      # when no more will come: he's asleep, say

**People stop in the middle, and nobody can always tell that from the end.** So words
come early, and are taken back if they go on: what's said within REJOIN comes together
with what was said before it, marked `again`. Whoever uses this must therefore

    say nothing while `hearing.talking`,
    drop what an utterance started when one with `again` comes, and
    do nothing that can't be undone while `hearing.may_go_on`.

`hear` blocks for about 0.1 s at each pause, so call it from one thread of its own, not
from the program's loop. Pieces that come meanwhile can wait: they lose nothing.
A sound is dropped soon after REJOIN, and never written down. The models themselves are
in hearing_models.py. Design: interface/README.md, "Hearing".
"""

import re
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from statistics import fmean, median

import numpy as np
from numpy.typing import NDArray

from robin.between import Called, spoken
from robin.body.wire import RATE, Sound
from robin.interface.ahead import Ahead
from robin.interface.learnt import Numbers
from robin.interface.whose_voice import ENOUGH, Voice

type Samples = NDArray[np.float32]  # at RATE, from -1 to 1

MODELS = Path("~/.cache/robin/hearing")  # where `pixi run interface-fetch` puts them

STEP = 512  # samples, 32 ms: what Speech takes at a time
VOICE, STILL = 0.5, 0.35  # how sure Speech must be to begin, and to carry on
BEFORE = 0.3  # s kept from before a voice, because the first letter is a quiet one

# Music can fool Speech, but it's seldom sure for long. So a voice counts only if Speech
# is sure enough of it on average, over some stretch of what sounds like one. Not over
# all of it, or a sentence said over music would be lost in the music's doubts.
CLEAR, STRETCH = 0.85, 10  # steps. Somebody seems to be talking
SURE, LONGER = 0.9, 15  # they were, and it's worth turning into words
LEAST = 4  # steps, if it stops before that: "yes". Less was a click or a knock
# Any word begins and ends with a step or two that Speech doubts. In "stop" they were a
# third of it, and it was thrown away. So something short may also pass by its middle.
CERTAIN = 0.94
UNCLEAR = 1.0  # s before a clear voice that may belong to it: a mumbled first word

LOOK = 0.2  # s of quiet. Then the words so far are looked at
UNFINISHED = 1.2  # s to wait if they stop in the middle: "Can you tell me about the"
REJOIN = 1.2  # s after the last word. Whatever comes sooner belongs to it
ENDS = 0.02  # how likely words must be to end there. Set on made-up speech

LONG = 20.0  # s. After this, any quiet will do: the model gets worse at long sounds
LONGEST = 30.0  # s, whether or not it's quiet
LONG_AGO = float("-inf")
PART = 3.0  # s of voice that are compared together
PAUSE = 0.06  # s of quiet. Then he begins to compare it, in case that was all
GAP = 0.05  # s missing between two pieces before it counts as one


@dataclass(frozen=True)
class Models:
    speech: Callable[[Samples], float]  # is there a voice in this STEP? 0 to 1
    forget: Callable[[], None]  # what Speech remembers of the steps before
    text: Callable[[Samples], str]
    whole: Callable[[str], float]  # could a sentence end after these words? 0 to 1
    voice: Callable[[Samples], Numbers] | None = None  # what whose_voice.py compares


@dataclass(frozen=True)
class Utterance:
    words: str  # with the names put right, as far as the people file can
    heard: str  # before that. It may have been right: "two pence" isn't always Tuppence
    began: float  # both in s on the Pi's clock
    ended: float  # the end of the voice, not of the wait
    again: bool  # they hadn't finished: this is the one before and what came after it
    while_speaking: bool  # some of it may be his own voice
    # Degrees, left is +. The middle one of what the chip said in the last part of it,
    # but not while he was speaking: that may be where his loudspeaker is.
    direction: float | None
    over_him: bool = False  # he was speaking when it began
    voices: tuple[Voice, ...] = ()  # part by part, without what was said over him
    # Some words in it may be another's, and `voices` can't tell: they were said over
    # him, or were only a few, before a pause or after it.
    mixed: bool = False


class Names:
    """Puts right what the people file says a name is misheard as."""

    def __init__(self, people: Sequence[Called]) -> None:
        self._names = {spoken(miss): p.name for p in people for miss in p.near_misses}
        longest_first = sorted(self._names, key=len, reverse=True)
        either = "|".join(re.escape(x).replace(r"\ ", r"\s+") for x in longest_first)
        self._any = re.compile(rf"(?<!\w)(?:{either})(?!\w)", re.IGNORECASE)

    def right(self, words: str) -> str:
        if not self._names:
            return words
        return self._any.sub(lambda m: self._names[spoken(m[0])], words)


@dataclass(frozen=True)
class Step:
    sound: Samples
    ends: float  # s on the Pi's clock
    sure: float  # that there's a voice in it
    while_speaking: bool
    direction: float | None

    @property
    def begins(self) -> float:
        return self.ends - STEP / RATE


def _parts(piece: Sequence[Step]) -> list[Sequence[Step]]:
    """From the beginning, so that a part stays as it is when they say more."""
    cuts = [*range(0, len(piece), round(PART * RATE / STEP))]
    if len(cuts) > 1 and (len(piece) - cuts[-1]) * STEP < ENOUGH * RATE:
        cuts.pop()
    return [piece[a:b] for a, b in zip(cuts, [*cuts[1:], None], strict=True)]


def _which(part: Sequence[Step]) -> tuple[float, float, int]:
    return part[0].ends, part[-1].ends, len(part)


def _short_word(sure: Sequence[float]) -> bool:
    """Was it one, going by all but the doubtful steps at either end?"""
    clear = [i for i, x in enumerate(sure) if x >= CLEAR]
    middle = sure[clear[0] : clear[-1] + 1] if clear else ()
    return LEAST <= len(middle) <= len(sure) < LONGER and fmean(middle) >= CERTAIN


def _sound(steps: Sequence[Step]) -> Samples:
    return np.concatenate([x.sound for x in steps])


class Hearing:
    def __init__(self, models: Models, people: Sequence[Called]) -> None:
        self._models = models
        self._names = Names(people)
        # Is there anybody to compare a voice with? If not, no numbers are made of it.
        self.compares = False
        self._ahead = Ahead(models.voice) if models.voice else None
        self.forget()

    def forget(self) -> None:
        """Drop all of it: he has gone to sleep, or been woken afresh."""
        self._models.forget()
        self._rest = np.zeros(0, np.float32)  # less than a step
        self._next: float | None = None  # when the next piece should begin
        self._steps: deque[Step] = deque()
        # The last STRETCH of whatever sounds like a voice just now, clear or not.
        self._run: deque[Step] = deque(maxlen=STRETCH)
        self._run_began = 0.0
        self._ended = LONG_AGO
        self._drop()

    def _drop(self) -> None:
        """The sentence is over. What came after it may be the start of the next one."""
        room = round((UNCLEAR + BEFORE) * RATE / STEP) + STRETCH
        after = (x for x in self._steps if x.ends > self._ended)
        self._steps = deque(after, maxlen=room)
        self._talking = False
        self._began = self._ended = LONG_AGO
        self._wait: float | None = None  # s of quiet to wait for. None: not looked yet
        self._heard = ""
        self._given = ""  # what has been given out of it already
        self._given_until: list[float] = []  # and where each of those ended
        self._compared_to = LONG_AGO  # until where he has begun to compare it

    @property
    def talking(self) -> bool:
        """Is somebody in the middle of saying something, a pause included? It takes up
        to 0.3 s to be sure, and music hardly ever is."""
        return self._talking

    @property
    def may_go_on(self) -> bool:
        """Could what was given out last still come again, with more after it?"""
        return bool(self._given)

    def hear(self, piece: Sound) -> list[Utterance]:
        """What was finished by this piece: nearly always nothing."""
        said: list[Utterance] = []
        if self._next is not None:
            missing = piece.taken - self._next
            if missing < -GAP:  # the Pi's clock went back: it has started again
                self.forget()
            elif missing > GAP:  # it counts as quiet, but no more than ends a sentence
                size = round(min(missing, UNFINISHED + 2 * STEP / RATE) * RATE)
                said += self._take(np.zeros(size, np.float32), Sound(b"", self._next))
        sound = (np.frombuffer(piece.data, "<i2") / 32768).astype(np.float32)
        self._next = piece.taken + len(sound) / RATE
        return said + self._take(sound, piece)

    def _take(self, sound: Samples, piece: Sound) -> list[Utterance]:
        said: list[Utterance] = []
        ends = piece.taken - len(self._rest) / RATE
        self._rest = np.concatenate([self._rest, sound])
        while len(self._rest) >= STEP:
            step, self._rest = self._rest[:STEP], self._rest[STEP:]
            ends += STEP / RATE
            sure = self._models.speech(step)
            if whole := self._step(
                Step(step, ends, sure, piece.while_speaking, piece.direction)
            ):
                said.append(whole)
        return said

    def _step(self, step: Step) -> Utterance | None:
        now = step.ends
        self._steps.append(step)
        if sounds := step.sure >= (STILL if self._run else VOICE):
            if not self._run:
                self._run_began = step.begins
            self._run.append(step)
        over = bool(self._run) and now - self._run[-1].ends >= LOOK
        clear = bool(self._run) and fmean(x.sure for x in self._run) >= CLEAR
        if self._talking:
            if sounds and clear:
                self._ended, self._wait = now, None
        elif clear and len(self._run) >= (LEAST if over else STRETCH):
            self._begin()
        elif self._given and self._too_late(now):
            self._drop()
        if over:
            self._run.clear()
        if not self._talking:
            return None
        quiet = now - self._ended
        if quiet >= PAUSE and self._compared_to < self._ended:
            self._compare(self._split()[0])
        elif self._ended - max(self._compared_to, self._began) > PART + ENOUGH:
            self._compare(self._split()[0][:-1])  # the last one isn't finished
        if self._wait is None and quiet >= LOOK:
            self._wait = self._look()
        if self._wait is not None and quiet >= self._wait:
            return self._finish()
        if now - self._began >= LONGEST:
            self._look()
            return self._finish()
        return None

    def _too_late(self, now: float) -> bool:
        """To go on with the sentence that was given out. Something that began in time
        has a moment to turn out to be a voice."""
        if now - self._ended <= REJOIN:
            return False
        in_time = bool(self._run) and self._run_began - self._ended <= REJOIN
        return not in_time or now - self._run_began > UNCLEAR

    def _begin(self) -> None:
        """There's certainly a voice. From now on every step is kept."""
        self._talking, self._wait = True, None
        self._ended = self._run[-1].ends
        if self._given:
            return
        self._began = self._run[0].begins
        first = next(
            x.begins
            for x in self._steps
            if x.sure >= STILL and x.begins >= self._began - UNCLEAR
        )
        self._steps = deque(x for x in self._steps if x.begins >= first - BEFORE)

    def _voice(self) -> list[Step]:
        """The steps with a voice in them, from the first clear one to the last."""
        began, ended = self._began, self._ended
        return [
            x
            for x in self._steps
            if x.sure >= STILL and x.begins >= began and x.ends <= ended
        ]

    def _look(self) -> float:
        """The words so far, and how much quiet would mean that there are no more."""
        self._heard = ""
        sure = [x.sure for x in self._voice()]
        starts = range(max(1, len(sure) - LONGER + 1))
        best = max(fmean(sure[i : i + LONGER]) for i in starts)
        if best < SURE and not _short_word(sure):
            return UNFINISHED
        self._heard = self._models.text(_sound(self._steps))
        if self._ended - self._began >= LONG:
            return LOOK
        return LOOK if self._models.whole(self._heard) >= ENDS else UNFINISHED

    def _voices(self) -> tuple[tuple[Voice, ...], bool]:
        """`voices` and `mixed`, of an Utterance."""
        parts, mixed = self._split()
        if self._ahead is None or not self.compares:
            return (), True
        self._compare(parts)
        return tuple(
            Voice(self._ahead.numbers(_which(x)), len(x) * STEP / RATE) for x in parts
        ), mixed

    def _compare(self, parts: Sequence[Sequence[Step]]) -> None:
        """Begin to. It's ready sooner than the words, if they only said a little."""
        self._compared_to = self._ended
        if self._ahead and self.compares:
            self._ahead.begin({_which(x): _sound(x) for x in parts})

    def _split(self) -> tuple[list[Sequence[Step]], bool]:
        """What's to be compared, part by part, and `mixed`, of an Utterance."""
        voice = self._voice()
        steps = [x for x in voice if not x.while_speaking]
        if not steps:
            return [], True
        mixed = len(steps) < len(voice)
        each: list[list[Step]] = []
        # After a pause it may be somebody else who goes on.
        for _, more in groupby(steps, self._pauses):
            piece = [*more]
            if each and min(len(piece), len(each[-1])) * STEP < ENOUGH * RATE:
                each[-1] += piece
                mixed = True
            else:
                each.append(piece)
        return [part for piece in each for part in _parts(piece)], mixed

    def _pauses(self, step: Step) -> int:
        """How often had they stopped before it?"""
        return sum(step.ends > x for x in self._given_until)

    def _finish(self) -> Utterance | None:
        heard, before = self._heard, self._given
        until = self._given_until[-1] if self._given_until else LONG_AGO
        voice = self._voice()
        directions = [
            x.direction
            for x in voice
            if x.direction is not None and x.ends > until and not x.while_speaking
        ]
        new = bool(re.search(r"\w", heard)) and heard != before
        voices, mixed = self._voices() if new else ((), False)
        whole = Utterance(
            self._names.right(heard),
            heard,
            self._began,
            self._ended,
            bool(before),
            any(x.while_speaking for x in voice),
            median(directions) if directions else None,
            bool(voice) and voice[0].while_speaking,
            voices,
            mixed,
        )
        if self._ended - self._began >= LONG or not re.search(r"\w", heard):
            self._run.clear()
            self._drop()
        else:  # kept for a moment longer, in case they go on
            self._talking, self._given = False, heard
            self._given_until.append(self._ended)
        return whole if new else None
