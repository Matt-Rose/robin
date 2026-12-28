"""One of his eyes' lenses: which way does a place in its picture look?

    lenses = load(FOLDER, "robin-1")        # those that have been measured
    lenses[Eye.RIGHT].rays([(960, 540)])    # [[1, 0, 0]], or nearly: straight ahead

A ray is a direction as three numbers whose length is 1: forwards, to his left and up,
as that camera sees it. where.py goes on from there to the room.

measure_lens.py measures one and writes it down. It belongs to that one camera, so it's
kept with his other settings on this Mac and not in here.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from robin.body.wire import Eye

FOLDER = Path("~/.config/robin/lenses")
STEPS = 30  # of getting closer. It takes 5 in the middle, and up to 20 at the edges

type Array = NDArray[np.float64]


class BadLens(Exception):
    """Its text is for whoever started the program."""


@dataclass(frozen=True)
class Lens:
    """OpenCV's figures: its fisheye model for a strongly curved lens, or its usual
    one."""

    size: tuple[int, int]  # pixels, across and down. Other pictures need another lens
    curved: bool
    focal: tuple[float, float]  # pixels
    middle: tuple[float, float]
    bend: tuple[float, ...]  # 4 for a curved one, and 5 for the other
    error: float  # degrees that it may be out at the edges, from measuring it twice

    def __post_init__(self) -> None:
        if len(self.bend) != (4 if self.curved else 5) or min(self.focal) <= 0:
            raise ValueError("these figures aren't a lens")

    def rays(self, spots: Sequence[tuple[float, float]] | Array) -> Array:
        """Which way each place looks, given in pixels from the top left."""
        x, y = ((np.asarray(spots, float) - self.middle) / self.focal).T
        right, down, ahead = (self._curved if self.curved else self._flat)(x, y)
        ray = np.stack([ahead, -right, -down], axis=1)
        return ray / np.linalg.norm(ray, axis=1, keepdims=True)

    def _curved(self, x: Array, y: Array) -> tuple[Array, Array, Array]:
        out = np.hypot(x, y)
        a, b, c, d = self.bend
        angle = out.copy()
        for _ in range(STEPS):  # Newton's way to undo the bend
            s = angle**2
            bent = angle * (1 + s * (a + s * (b + s * (c + s * d))))
            slope = 1 + s * (3 * a + s * (5 * b + s * (7 * c + s * 9 * d)))
            angle -= (bent - out) / slope
        k = np.sinc(angle / np.pi) * angle / np.where(out > 0, out, 1)
        return x * k, y * k, np.cos(angle)

    def _flat(self, x0: Array, y0: Array) -> tuple[Array, Array, Array]:
        a, b, p, q, c = self.bend
        x, y = x0, y0
        for _ in range(STEPS):
            s = x**2 + y**2
            k = 1 + s * (a + s * (b + s * c))
            across = 2 * p * x * y + q * (s + 2 * x**2)
            along = p * (s + 2 * y**2) + 2 * q * x * y
            x, y = (x0 - across) / k, (y0 - along) / k
        return x, y, np.ones_like(x)


def file(folder: Path, body: str, eye: Eye) -> Path:
    return folder.expanduser() / body / f"{eye}.json"


def parse(text: str) -> Lens:
    data: dict[str, Any] = json.loads(text)
    if data.keys() != {f.name for f in fields(Lens)}:
        raise ValueError("wrong fields")
    if data["curved"] not in (True, False):
        raise ValueError("curved has to be true or false")
    wide, high = data["size"]
    (fx, fy), (cx, cy), bend = data["focal"], data["middle"], data["bend"]
    if not np.isfinite([wide, high, fx, fy, cx, cy, *bend, data["error"]]).all():
        raise ValueError("not a number")
    return Lens(
        (wide, high), data["curved"], (fx, fy), (cx, cy), tuple(bend), data["error"]
    )


def load(folder: Path, body: str) -> dict[Eye, Lens]:
    """Those that have been measured. An eye that hasn't can't say where anything is."""
    found: dict[Eye, Lens] = {}
    for eye in Eye:
        path = file(folder, body, eye)
        try:
            found[eye] = parse(path.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, AttributeError) as e:
            raise BadLens(f"{path} can't be used. Measure that eye again.") from e
    return found
