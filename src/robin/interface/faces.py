"""Whose face is it? Or he doesn't know.

    known = load(folder)                    # who has been enrolled: enrol.py
    for face in faces_models.load(models)(picture):
        known.whose(face.numbers)           # Whose("marigold", 0.99), or Whose(None, 0)

A model turns a face into 512 numbers that are much alike for two pictures of the same
person. A face is compared with the average of each person's enrolled pictures. It has
to be enough like one of them, and clearly less like all the others.

**Only the trials on photos ask `Known`.** He himself weighs a face together with a
voice: company.py. Neither ever proves who it is: a photo that's held up would pass for
the person. This file can't keep a face or a number, and what it's given about somebody
who isn't enrolled is gone when it has answered.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from robin.interface.learnt import Numbers, average

KNOWN = "faces/known"  # beside his record
FOLDER = Path("~/Library/Application Support/robin") / KNOWN
MODEL = "auraface-v1"  # numbers from another one mean something else
LIKE = 0.43  # at least this much like them. From the trial: interface/README.md
AHEAD = 0.05  # and by this much more than like anybody else
SURE = 0.99  # how often it was right on photos. Nobody has measured his own eyes yet
SMALLEST = 40  # pixels across. A smaller face isn't worth asking about
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


@dataclass(frozen=True)
class Whose:
    person: str | None = field(repr=False)  # their id. None: he doesn't know
    sure: float


NOBODY = Whose(None, 0.0)


@dataclass(frozen=True)
class Look:
    """One look at a face, as numbers."""

    numbers: Numbers = field(repr=False)
    # How long they were before they were made 1 long. It's the model's own word for how
    # much of a face it got: 22 is usual in a photo, and 16 from afar in poor light.
    strength: float


class Known:
    def __init__(self, people: Mapping[str, Numbers]) -> None:
        self._ids = sorted(people)
        self._each = [average(people[x]) for x in self._ids]

    def whose(self, face: Numbers) -> Whose:
        if not self._ids:
            return NOBODY
        like = np.array([float(x @ face) for x in self._each])
        best = int(like.argmax())
        others = np.delete(like, best)
        # The other way round, a number that isn't one would pass.
        if not like[best] >= LIKE:
            return NOBODY
        if others.size and not like[best] - others.max() >= AHEAD:
            return NOBODY
        return Whose(self._ids[best], SURE)


def place(folder: Path) -> Path:
    return folder.expanduser() / MODEL


def load(folder: Path = FOLDER) -> Known:
    files = sorted(place(folder).glob("*.npy"))
    return Known({p.stem: np.load(p, allow_pickle=False) for p in files})
