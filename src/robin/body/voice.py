"""What he says: when it starts, how far he has got, and stopping at once. No I/O.

The Mac may send a sentence faster than he can say it, or slower. So it waits for a
little of it before he starts, and again if it runs out. The speaker is handed in.
Design: body/README.md, "Delay" and "Hearing".
"""

import math
from array import array
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol as Interface

from robin.body.wire import PIECE, VOICE_RATE, Said, Speaking

READY = 0.06  # s of voice to have before he starts, against hiccups in the Wi-Fi
MOST = 60.0  # s of voice that may wait to be said. More, and he gives it all up
ECHO = 0.3  # s after his own name in which it may still be heard as somebody else's
PAUSE = 0.5  # s. A shorter silence is still part of his talking
FULL = 0.2  # of the loudest that a number can say, on average: his mouth is wide open

_SLICE = round(VOICE_RATE * PIECE)  # samples


class Speaker(Interface):
    """Plays one thing after another, without a gap if it's given in time."""

    def play(self, data: bytes, /) -> None: ...
    def stop(self) -> None: ...  # at once, and played() starts from 0 again
    def played(self) -> int | None: ...  # samples that people have heard. None: gone


def loudness(data: bytes) -> float:
    """0 to 1, of the loudest that there could be. 16 bits, on average."""
    samples = array("h", data)
    if not samples:
        return 0.0
    return math.sqrt(math.sumprod(samples, samples) / len(samples)) / 32768


@dataclass
class _Sentence:
    number: int | None  # None: his own, or the Mac that knew it has gone
    answers: float | None
    named: bool  # his own name is in it
    start: int  # which of the speaker's samples is its first
    length: int = 0  # samples so far
    whole: bool = False
    started: bool = False


class Mouth:
    def __init__(self, speaker: Speaker, clock: Callable[[], float]) -> None:
        self._speaker = speaker
        self._clock = clock
        self._sentences: deque[_Sentence] = deque()
        self._open: _Sentence | None = None  # the one that `add` belongs to
        self._waiting = bytearray()  # not given to the speaker yet
        self._given = 0  # samples
        self._ahead: deque[tuple[int, bytes]] = (
            deque()
        )  # what's to be heard, and its end
        self._played = 0  # the last that the speaker said
        self._news: list[Speaking] = []
        self._from = self._to = -math.inf  # when he last made a sound
        self.said = 0  # sentences that he has been given, ever
        self._naming = (
            -math.inf,
            -math.inf,
        )  # when he last said his own name
        self.loudness = 0.0  # of what's heard now, 0 to 1

    # ---- what the Mac says ----

    @property
    def busy(self) -> bool:
        """Is he talking, or about to?"""
        return bool(self._sentences)

    def say(self, data: bytes) -> bool:
        """One of his recordings, which the Mac never hears of. False if it's empty."""
        if data:
            self.speak(None, None, False)
            self.add(data)
            self.end()
        return bool(data)

    def speak(self, number: int | None, answers: float | None, named: bool) -> None:
        self.end()
        start = self._given + len(self._waiting) // 2
        self._open = _Sentence(number, answers, named, start)
        self._sentences.append(self._open)
        self.said += 1

    def add(self, data: bytes) -> None:
        if self._open is None:  # the rest of something that was stopped
            return
        at = self._given + len(self._waiting) // 2
        if at + len(data) // 2 - self._played > MOST * VOICE_RATE:
            self.hush()
            return
        for i in range(0, len(data), 2 * _SLICE):
            part = data[i : i + 2 * _SLICE]
            self._ahead.append((at + (i + len(part)) // 2, part))
        self._waiting += data
        self._open.length += len(data) // 2

    def end(self) -> None:
        if self._open:
            self._open.whole = True
            self._open = None

    def alone(self) -> None:
        """The Mac has gone. He finishes what has come, and tells nobody: the next one
        to call may count from the same number."""
        self.end()
        self._news.clear()
        for s in self._sentences:
            s.number = None

    def hush(self) -> None:
        """At once. The rest of an unfinished sentence is ignored when it comes."""
        if not self._sentences:
            return
        played = self._speaker.played()
        self._played = self._played if played is None else played
        for s in self._sentences:
            self._follow(s)
            self._tell(s, Said.STOPPED)
        self._speaker.stop()
        self._sentences.clear()
        self._ahead.clear()
        self._waiting.clear()
        self._open, self._given, self._played = None, 0, 0
        self.loudness = 0.0

    # ---- every tick ----

    def tick(self) -> None:
        if not self._sentences:
            return
        played = self._speaker.played()
        if played is None:
            self.hush()
            return
        self._played = played
        if n := self._may_go(played):
            self._speaker.play(bytes(self._waiting[: 2 * n]))
            self._given += n
            del self._waiting[: 2 * n]
        while self._ahead and self._ahead[0][0] <= played:
            self._ahead.popleft()
        self.loudness = 0.0
        now = self._clock()
        heard = 0 < played < self._given
        if heard:
            if now - self._to > PAUSE:
                self._from = now
            self._to = now
            self.loudness = min(1, loudness(self._ahead[0][1]) / FULL)
        while self._sentences:
            s = self._sentences[0]
            self._follow(s)
            if s.named and s.started and heard:  # not while it waits for the rest
                begun, until = self._naming
                self._naming = (begun if now - until < PAUSE else now - ECHO), now
            if not s.whole or played < s.start + s.length:
                break
            self._tell(s, Said.ENDED)
            self._sentences.popleft()

    def _may_go(self, played: int) -> int:
        """How many of the waiting samples to give to the speaker now."""
        waiting = len(self._waiting) // 2
        if waiting >= READY * VOICE_RATE or played < self._given:
            return waiting
        # Too few to start with, unless no more of that sentence is coming.
        ends = [s.start + s.length for s in self._sentences if s.whole]
        return max(0, max(ends, default=0) - self._given)

    def _follow(self, s: _Sentence) -> None:
        if not s.started and s.length and self._played > s.start:
            s.started = True
            if s.number is None:
                return
            began = self._clock() - (self._played - s.start) / VOICE_RATE
            delay = None if s.answers is None else began - s.answers
            self._news.append(Speaking(s.number, Said.STARTED, 0, delay))

    def _tell(self, s: _Sentence, what: Said) -> None:
        if s.number is None:
            return
        heard = min(max(self._played - s.start, 0), s.length) / VOICE_RATE
        self._news.append(Speaking(s.number, what, heard, None))

    def news(self) -> list[Speaking]:
        found, self._news = self._news, []
        return found

    def during(self, taken: float) -> bool:
        """Might a piece of sound taken then have his own voice in it?"""
        return self._from - PIECE <= taken <= self._to

    def naming(self, at: float) -> bool:
        """If his name was heard then, was it his own voice that said it?"""
        begun, until = self._naming
        return begun <= at <= until + ECHO
