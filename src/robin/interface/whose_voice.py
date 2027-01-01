"""Whose voice is it like? For together.py, which says who it is.

    shelf = Shelf(record, {"marigold": "Marigold"})     # the adults, by their ids
    shelf.likes(utterance.voices)           # {"Marigold": 0.61}, or None: too short

A model turns a few seconds of a voice into 256 numbers that are much alike for the same
person. They're compared with the average of what each adult said when he learnt theirs.

This file can't keep a voice or a number, and only `forget` can delete one.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from robin.interface.learnt import Learnt, Likened, Numbers, Several
from robin.interface.unlearn import unlearn

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
FOLDER = "voices"  # beside his record
MODEL = "resnet293"  # numbers from another one mean something else
ENOUGH = 1.5  # s of voice. The shortest that it was measured on. 3 did little better


@dataclass(frozen=True)
class Voice:
    """Some seconds of somebody speaking, as numbers."""

    numbers: Numbers = field(repr=False)
    seconds: float


def whole(voice: Voice) -> bool:
    """Long enough to go by, and numbers at all?"""
    return voice.seconds >= ENOUGH and bool(np.all(np.isfinite(voice.numbers)))


def place(record: Path) -> Path:
    return record / FOLDER / MODEL


def file(record: Path, person: str) -> Path:
    if not ID.fullmatch(person):
        raise ValueError("an id has only small letters, figures and hyphens")
    return place(record) / f"{person}.npy"


def learnt(record: Path, person: str) -> datetime | None:
    """When he learnt theirs. None: he hasn't."""
    try:
        return datetime.fromtimestamp(file(record, person).stat().st_mtime, UTC)
    except FileNotFoundError:
        return None


def forget(record: Path, person: str) -> None:
    """From every model, not only today's."""
    unlearn(file(record, person).parent.parent, person)


class Shelf:
    """All that he has learnt, as it is on the disk at that moment."""

    def __init__(
        self,
        record: Path,
        adults: Mapping[str, str],
        *more: Callable[[], Likened],  # visitors
    ) -> None:
        household = Learnt(place(record), adults)
        self._learnt = Several(lambda: household, *more)

    def likes(self, voices: Sequence[Voice]) -> dict[str, float] | None:
        """Of one utterance, in parts: somebody else may have said the end of it. So the
        part that's least like somebody counts."""
        if not voices or not all(map(whole, voices)):
            return None
        each = [self._learnt.likes(x.numbers) for x in voices]
        return {name: min(x[name] for x in each) for name in each[0]}

    @property
    def empty(self) -> bool:
        return self._learnt.empty
