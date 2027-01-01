"""Those whom he has learnt, by voice or by face: how much is somebody like each?

    learnt = Learnt(folder, {"marigold": "Marigold"})   # a file for each, by their ids
    learnt.likes(numbers)                               # {"Marigold": 0.61}

It's read again whenever a file changes, because the pages and the commands, which are
other programs, may have deleted one. What the likeness means is for together.py.

This file can only read. What it's given about somebody whom he hasn't learnt is gone
when it has answered.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

import numpy as np

type Numbers = np.ndarray[Any, np.dtype[np.float32]]  # their length is 1


def average(each: Numbers) -> Numbers:
    middle = each.mean(axis=0)
    return middle / np.linalg.norm(middle)


class Likened(Protocol):
    """Some whom he has learnt, or several lots of them together."""

    def likes(self, numbers: Numbers) -> dict[str, float]: ...

    @property
    def empty(self) -> bool: ...


class Several:
    """Nobody is in two of them, by the same name."""

    def __init__(self, *lots: Callable[[], Likened]) -> None:
        self._lots = lots

    def likes(self, numbers: Numbers) -> dict[str, float]:
        return {x: y for lot in self._lots for x, y in lot().likes(numbers).items()}

    @property
    def empty(self) -> bool:
        return all(lot().empty for lot in self._lots)


class Learnt:
    def __init__(self, folder: Path, names: Mapping[str, str]) -> None:
        self._folder, self._names = folder, names
        self._was: list[tuple[str, int]] = []
        self._each: dict[str, Numbers] = {}

    def _now(self) -> Mapping[str, Numbers]:
        found = [(x, self._folder / f"{x}.npy") for x in sorted(self._names)]
        now = [(x, f.stat().st_mtime_ns) for x, f in found if f.exists()]
        if now != self._was:
            self._each = {
                self._names[x]: average(np.load(f, allow_pickle=False))
                for x, f in found
                if f.exists()
            }
            self._was = now
        return self._each

    def likes(self, numbers: Numbers) -> dict[str, float]:
        """Numbers that aren't any are like nobody's."""
        if not np.all(np.isfinite(numbers)):
            return {}
        return {name: float(x @ numbers) for name, x in self._now().items()}

    @property
    def empty(self) -> bool:
        return not self._now()
