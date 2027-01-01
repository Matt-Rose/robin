"""One look at a picture of his video: where are faces, and what has changed since?

    look = Looking(finder, know)    # faces_models.Finder, and Knower
    look(jpeg, True)                # a Glance, or None if it can't be read
    look.forget()                   # the next picture is of something else

The faces are found here, and never compared with anybody's. Numbers are made of them
only if somebody asks for that. The picture isn't kept: only 64 x 36 greys of it, until
the next one.

**A cut on a television changes a whole rectangle at once.** People, arms and curtains
change in other shapes, and a lamp changes nearly everything.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image

from robin.interface.faces import SMALLEST, Look
from robin.interface.faces_models import Box, Found

GRID = 64, 36  # squares, over the whole picture
CHANGED = 8.0  # greys of 255
FULL = 0.8  # of a rectangle has to change
LEAST = 4, 3  # squares, across and down
MOST = 0.6  # of the picture. More is a lamp, or he has been moved
PARTS = 8, 6  # of the picture, across and down. Each says whether it has shifted
SAYS = 1.5  # greys, on average. Under this it's a bare wall, and says nothing
ENOUGH = 0.5  # of the parts have to say something
AGREE = 0.8  # of those that do. Somebody close by is in fewer of them than that
ANOTHER = 0.9  # as different from the last one as that is from plain grey
type Greys = np.ndarray[Any, np.dtype[np.float32]]


@dataclass(frozen=True)
class Glance:
    size: tuple[int, int]  # of the picture, in pixels
    faces: tuple[Box, ...]
    changed: Box | None  # a rectangle that did, all at once
    shifted: float  # pixels that all of the picture has moved. inf: it's another view
    looks: tuple[Look | None, ...] = ()  # one for each of `faces`, if asked for


class Looking:
    def __init__(
        self,
        find: Callable[[Image.Image], Sequence[Found]],
        know: Callable[[Image.Image, Found], Look] | None = None,
    ) -> None:
        self._find, self._know = find, know
        self._last: tuple[tuple[int, int], Greys] | None = None

    def forget(self) -> None:
        self._last = None

    def __call__(self, jpeg: bytes, knows: bool = False) -> Glance | None:
        """`knows`: are numbers wanted, to tell whose faces they are?"""
        read = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR_RGB)
        if read is None:  # pyright: ignore[reportUnnecessaryComparison]
            self.forget()
            return None
        picture = Image.fromarray(read)
        greys = _greys(picture)
        last, self._last = self._last, (picture.size, greys)
        changed, shifted = None, 0.0
        if last and last[0] == picture.size:
            square = picture.width / GRID[0]
            changed = _changed(last[1], greys, square)
            shifted = _shifted(last[1], greys) * square
        found = self._find(picture)
        looks: list[Look | None] = []
        if self._know and knows:
            big = [x.box.width >= SMALLEST for x in found]
            looks = [
                self._know(picture, x) if y else None
                for x, y in zip(found, big, strict=True)
            ]
        faces = tuple(x.box for x in found)
        return Glance(picture.size, faces, changed, shifted, tuple(looks))


def _greys(picture: Image.Image) -> Greys:
    grey = np.asarray(picture.convert("L"))
    return cv2.resize(grey, GRID, interpolation=cv2.INTER_AREA).astype(np.float32)


def _changed(old: Greys, new: Greys, square: float) -> Box | None:
    differs = (np.abs(new - old) > CHANGED).astype(np.uint8)
    filled = cv2.morphologyEx(differs, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _, each, _ = cv2.connectedComponentsWithStats(filled, connectivity=4)
    if n < 2:
        return None
    x, y, wide, high, area = max(each[1:].tolist(), key=lambda one: one[4])
    if wide < LEAST[0] or high < LEAST[1] or area < FULL * wide * high:
        return None
    if wide * high > MOST * GRID[0] * GRID[1]:
        return None
    return Box(x * square, y * square, wide * square, high * square)


def _shifted(old: Greys, new: Greys) -> float:
    """In squares. 0: it's the same view, or nobody can say.

    The usual way to find a shift follows whatever has the clearest edges, and that may
    be somebody who walks past. So each part of the picture is asked whether it fits
    better with that shift."""
    edges = cv2.createHanningWindow(GRID, cv2.CV_32F)
    (x, y), _ = cv2.phaseCorrelate(old, new, edges)
    move = np.array([[1, 0, x], [0, 1, y]], np.float32)
    there = cv2.warpAffine(old, move, GRID, borderMode=cv2.BORDER_REPLICATE)
    before, after = _each(new - old), _each(new - there)
    says = np.maximum(before, after) >= SAYS
    if np.mean(says) < ENOUGH:
        return 0.0
    if np.median(np.minimum(before, after)) > ANOTHER * np.median(_each(old)):
        return math.inf
    return math.hypot(x, y) if np.mean(after[says] < before[says]) >= AGREE else 0.0


def _each(difference: Greys) -> Greys:
    """How much each part of it differs, without a change of the light."""
    across, down = GRID[0] // PARTS[0], GRID[1] // PARTS[1]
    parts = difference.reshape(PARTS[1], down, PARTS[0], across)
    apart = np.abs(parts - parts.mean(axis=(1, 3), keepdims=True))
    return apart.mean(axis=(1, 3)).astype(np.float32)
