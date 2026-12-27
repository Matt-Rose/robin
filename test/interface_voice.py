"""A pretend maker of sound, for the tests of his voice."""

from collections.abc import Iterator

import numpy as np

from robin.interface.sounds import Sounds
from robin.interface.voice import Samples

RATE = 24000
_ALL = "good night hello robin it's time to sleep is quiet and said he so"
WORDS = {x: "bˈɑː" for x in _ALL.split()}


class Hum:
    """A tenth of a second of one note for each sound, in as many pieces."""

    rate = RATE

    def __init__(self) -> None:
        self.asked: list[tuple[str, float]] = []

    def make(self, sounds: str, steady: float) -> Iterator[Samples]:
        self.asked.append((sounds, steady))
        t = np.arange(len(sounds) * RATE // 10) / RATE
        sound = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        yield from np.split(sound, len(sounds))


def sounds(names: dict[str, str] | None = None) -> Sounds:
    """That can't guess at all."""
    return Sounds(WORDS, lambda _: "", names)
