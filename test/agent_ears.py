"""Made-up models for his hearing, and speech for them that's only numbers.

Each word is WORD s at a loudness of its own, so the pretend Text can tell what was said
from the sound it's given, and a test can see exactly which sound that was."""

from collections.abc import Sequence

import numpy as np

from robin.agent.hearing import STEP, Hearing, Models, Samples, Utterance
from robin.agent.private import Person
from robin.body.wire import PIECE, RATE, Sound

WORD = 0.32  # s: ten steps
FAINT = 0.01  # louder than nothing, and not a voice
UNSURE = 0.5  # louder than this isn't a word: Speech hears it, but isn't sure
NEARLY = 0.95  # louder than this neither, though Speech is nearly sure


class Ears:
    def __init__(self, ends: Sequence[str] = ()) -> None:
        self.ends = set(ends)  # after which a sentence could be over
        self.vocabulary: list[str] = []
        self.given: list[Samples] = []  # every sound that was to become text
        self.forgot = 0

    # ---- the models ----

    def speech(self, step: Samples) -> float:
        assert len(step) == STEP
        level = float(np.median(step))
        if level > UNSURE:
            return 0.87 if level > NEARLY else 0.6
        return 0 if level <= FAINT else 1

    def forget(self) -> None:
        self.forgot += 1

    def text(self, sound: Samples) -> str:
        self.given.append(sound)
        found: list[int] = []
        last = 0
        for x in np.rint(sound[:: STEP // 4] * 1000).astype(int):
            if x != last and 20 <= x < 500:
                found.append(int(x) // 10 - 2)
            last = x
        return " ".join(self.vocabulary[i] for i in found)

    def whole(self, words: str) -> float:
        return 1 if words.split()[-1:] and words.split()[-1] in self.ends else 0

    @property
    def models(self) -> Models:
        return Models(self.speech, self.forget, self.text, self.whole)

    # ---- the sounds ----

    def say(self, words: str) -> Samples:
        out: list[Samples] = []
        for word in words.split():
            if word not in self.vocabulary:
                self.vocabulary.append(word)
            level = (self.vocabulary.index(word) * 10 + 20) / 1000
            out.append(np.full(round(WORD * RATE), level, np.float32))
        return np.concatenate(out)


def quiet(seconds: float) -> Samples:
    return np.full(round(seconds * RATE), 0, np.float32)


class Listening:
    """Feeds him pieces, and keeps what he heard and when."""

    def __init__(self, ears: Ears, people: Sequence[Person] = ()) -> None:
        self.hearing = Hearing(ears.models, people)
        self.now = 100.0  # on the Pi's clock
        self.said: list[Utterance] = []
        self.when: list[float] = []

    def hear(
        self,
        *sounds: Samples,
        piece: float = PIECE,
        direction: float | None = None,
        while_speaking: bool = False,
    ) -> list[Utterance]:
        data = (np.concatenate(sounds) * 32768).astype("<i2")
        size, new = round(piece * RATE), len(self.said)
        for i in range(0, len(data), size):
            part = data[i : i + size]
            got = self.hearing.hear(
                Sound(part.tobytes(), self.now, while_speaking, None, direction)
            )
            self.now += len(part) / RATE
            self.said += got
            self.when += [self.now] * len(got)
        return self.said[new:]
