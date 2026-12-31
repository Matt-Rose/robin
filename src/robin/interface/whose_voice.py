"""Whose voice is it, and how likely is that? Or he doesn't know.

    shelf = Shelf(record, {"marigold": "Marigold"})     # the adults, by their ids
    shelf.whose(utterance.voices)           # Whose("Marigold", 0.93), or NOBODY

A model turns a few seconds of a voice into 192 numbers that are much alike for the same
person. They're compared with the average of what each adult said when he learnt theirs.

**`sure` is how likely it is to be right, with everybody in mind who was never learnt.**
That's the error that matters: a child who's taken for an adult. So it isn't about which
adult it's more like, but how often a voice as much like theirs is really somebody
else's. It was worked out from public recordings of children and adults. On people whom
it hadn't been fitted on, it was right about as often as it said: interface/README.md.
It assumes that only MINE of all that he hears is said by somebody whom he has learnt.

**Nobody has measured a child who's related to the adult.** They may well sound more
alike than strangers do. So it's never more than MOST.

This file can't keep a voice or a number. What it's given about somebody whom he hasn't
learnt is gone when it has answered.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

type Numbers = np.ndarray[Any, np.dtype[np.float32]]  # their length is 1

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
FOLDER = "voices"  # beside his record
MODEL = "titanet-large"  # numbers from another one mean something else
ENOUGH = 1.5  # s of voice. The shortest that it was measured on. 3 did little better
# From the recordings, when half of what's said is by the adult: at a likeness of MIDDLE
# it's as likely as not, and STEEP says how soon that changes.
MIDDLE, STEEP = 0.359, 22.86
MINE = 0.25  # A guess
MOST = 0.98
AHEAD = 0.05  # more like one of them than like the next, or he can't say which


@dataclass(frozen=True)
class Voice:
    """Some seconds of somebody speaking, as numbers."""

    numbers: Numbers = field(repr=False)
    seconds: float


@dataclass(frozen=True)
class Whose:
    person: str | None = field(repr=False)  # None: he doesn't know
    sure: float  # from 0 to 1


NOBODY = Whose(None, 0.0)


def average(each: Numbers) -> Numbers:
    middle = each.mean(axis=0)
    return middle / np.linalg.norm(middle)


def likely(like: float) -> float:
    odds = STEEP * (like - MIDDLE) + math.log(MINE / (1 - MINE))
    return min(1 / (1 + math.exp(-odds)), MOST)


class Known:
    def __init__(self, people: Mapping[str, Numbers]) -> None:
        self._ids = self.people = sorted(people)
        self._each = [average(people[x]) for x in self._ids]

    def whose(self, voice: Numbers, seconds: float) -> Whose:
        if not self._ids or seconds < ENOUGH or not np.all(np.isfinite(voice)):
            return NOBODY
        like = np.array([float(x @ voice) for x in self._each])
        best = int(like.argmax())
        others = np.delete(like, best)
        if others.size and like[best] - others.max() < AHEAD:
            return NOBODY
        return Whose(self._ids[best], likely(float(like[best])))

    def all_of(self, voices: Sequence[Voice]) -> Whose:
        """Of one utterance, in parts: somebody else may have said the end of it. So all
        have to be the same person's, and the least sure of them counts."""
        each = [self.whose(x.numbers, x.seconds) for x in voices]
        if len({x.person for x in each}) != 1:
            return NOBODY
        return min(each, key=lambda x: x.sure)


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
    file(record, person).unlink(missing_ok=True)


class Shelf:
    """All that he has learnt, as it is on the disk at that moment: the pages, which are
    another program, may have deleted one."""

    def __init__(self, record: Path, adults: Mapping[str, str]) -> None:
        self._record, self._adults = record, adults
        self._was: list[tuple[str, int]] = []
        self._known = Known({})

    def _now(self) -> Known:
        found = [(x, file(self._record, x)) for x in sorted(self._adults)]
        now = [(x, f.stat().st_mtime_ns) for x, f in found if f.exists()]
        if now != self._was:
            self._known = Known(
                {
                    self._adults[x]: np.load(file(self._record, x), allow_pickle=False)
                    for x, _ in now
                }
            )
            self._was = now
        return self._known

    def whose(self, voices: Sequence[Voice]) -> Whose:
        return self._now().all_of(voices)

    @property
    def empty(self) -> bool:
        return not self._now().people
