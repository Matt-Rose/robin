"""The chart that an eye's lens is measured with, and the measuring. No camera here.

It's a chessboard with a small mark in each white square, so that any part of it says
which part it is. Then it can hang over the edge of a picture, where a lens bends most.

    draw()                      # a page to print
    seen = find(picture)        # the corners that are in it, or None
    taking.offer(seen)          # is it worth keeping?
    fit(taking.kept, ...)       # the lens
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from robin.body.wire import Eye
from robin.interface.lens import Array, Lens

ACROSS, DOWN = 8, 5  # squares
SQUARE, MARK = 35.0, 26.0  # mm, on A4. Only distances need the size, not the lens
PAGE = 297.0, 210.0  # mm
DPI = 300
FINE = 700  # pixels across a square, before the page is made smaller
WIDE = {Eye.RIGHT: 125.0, Eye.LEFT: 60.0}  # degrees across. The makers' figures

FEWEST = 8  # corners in a picture, of 28
ENOUGH, MOST = 20, 40  # pictures
# Where the parts of his view meet, across and down, as shares of it. Those at the rim
# are narrow: a lens bends most there, so the chart has to come that close to the edge.
ACROSS_AT, DOWN_AT = (0.1, 0.35, 0.65, 0.9), (0.15, 0.85)
CELLS = len(ACROSS_AT) + 1, len(DOWN_AT) + 1
EACH = 2  # pictures of the chart in each part
STILL = 2.0  # pixels between two pictures, or it's being moved
OTHER = 0.02  # of the width. Corners closer than this to one that we have: the same one
TURNED = 10.0  # degrees. Unless it's tilted otherwise, which hardly moves its corners
WORSE = 3.0  # times the usual error, and a picture is left out
ENDS = cv2.TERM_CRITERIA_COUNT + cv2.TERM_CRITERIA_EPS, 40, 1e-7  # of the search

type Image = NDArray[np.uint8]


def _board() -> Any:
    marks = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return cv2.aruco.CharucoBoard((ACROSS, DOWN), SQUARE, MARK, marks)


BOARD = _board()


def draw(dpi: float = DPI) -> Image:
    """The whole page, white round the edge."""
    page = np.full([round(x / 25.4 * dpi) for x in PAGE[::-1]], 255, np.uint8)
    size = [round(n * SQUARE / 25.4 * dpi) for n in (ACROSS, DOWN)]
    left, top = ((a - b) // 2 for a, b in zip(page.shape[::-1], size, strict=True))
    fine = BOARD.generateImage((ACROSS * FINE, DOWN * FINE))
    squares = cv2.resize(fine, size, interpolation=cv2.INTER_AREA)
    page[top : top + size[1], left : left + size[0]] = squares
    return page


@dataclass(frozen=True)
class Seen:
    """Corners of the chart in one picture."""

    ids: NDArray[np.int32]
    spots: Array  # pixels
    size: tuple[int, int]  # of the picture

    @property
    def corners(self) -> Array:
        """Where they are on the chart, in mm."""
        return np.asarray(BOARD.getChessboardCorners(), float)[self.ids]


def read(jpeg: bytes) -> Image:
    """A picture of his, in grey. Empty if it can't be read."""
    found: Any = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    return np.zeros((1, 1), np.uint8) if found is None else found


def find(picture: Image) -> Seen | None:
    spots, ids, *_ = cv2.aruco.CharucoDetector(BOARD).detectBoard(picture)
    if ids is None or len(ids) < FEWEST:  # pyright: ignore[reportUnnecessaryComparison]
        return None
    flat = ids.ravel().astype(np.int32)
    if len({*(flat // (ACROSS - 1))}) < 2:  # all in one line, which says too little
        return None
    high, wide = picture.shape[:2]
    return Seen(flat, spots.reshape(-1, 2).astype(float), (wide, high))


def parts(seen: Seen) -> NDArray[np.int64]:
    """In which part of his view each corner is: how many across, and how many down."""
    at = seen.spots / seen.size
    x = np.searchsorted(ACROSS_AT, at[:, 0])
    return np.stack([x, np.searchsorted(DOWN_AT, at[:, 1])], axis=1)


def middle(part: tuple[int, int]) -> Array:
    """Of that part, as a share of his view."""
    edges = (0, *ACROSS_AT, 1), (0, *DOWN_AT, 1)
    return np.array([(e[i] + e[i + 1]) / 2 for e, i in zip(edges, part, strict=True)])


class Taking:
    """Chooses the pictures, and says what's still missing."""

    def __init__(self, eye: Eye) -> None:
        self._eye = eye
        self.kept: list[Seen] = []
        self._last: Seen | None = None

    def offer(self, seen: Seen | None) -> bool:
        """Kept, if the chart was still and this isn't one that we have."""
        last, self._last = self._last, seen
        if seen is None or last is None or moved(seen, last):
            return False
        if len(self.kept) == MOST or self.have(seen):
            return False
        self.kept.append(seen)
        return True

    def have(self, seen: Seen) -> bool:
        """There's one already that's nearly the same."""
        near = OTHER * seen.size[0]
        return any(
            _apart(seen, k) < near and not self._turned(seen, k) for k in self.kept
        )

    def _turned(self, a: Seen, b: Seen) -> bool:
        one = guess(self._eye, a.size)
        cos = stands(a, one)[1] @ stands(b, one)[1]
        return float(np.degrees(np.arccos(np.clip(cos, -1, 1)))) >= TURNED

    def cells(self) -> Counter[tuple[int, int]]:
        """How many pictures have the chart in each part of the view."""
        found: Counter[tuple[int, int]] = Counter()
        for k in self.kept:
            found.update({(x, y) for x, y in parts(k).tolist()})
        return found

    @property
    def missing(self) -> list[tuple[int, int]]:
        have = self.cells()
        every = [(x, y) for y in range(CELLS[1]) for x in range(CELLS[0])]
        return [c for c in every if have[c] < EACH]

    @property
    def done(self) -> bool:
        return len(self.kept) == MOST or (len(self.kept) >= ENOUGH and not self.missing)


def moved(a: Seen, b: Seen) -> bool:
    return _apart(a, b) > STILL


def _apart(a: Seen, b: Seen) -> float:
    """How far the corners that both have are from each other, in pixels."""
    _, i, j = np.intersect1d(a.ids, b.ids, return_indices=True)
    if not len(i):
        return float("inf")
    return float(np.linalg.norm(a.spots[i] - b.spots[j], axis=1).mean())


def guess(eye: Eye, size: tuple[int, int]) -> Lens:
    """What the maker says of it, until it's measured: a few degrees out."""
    wide, high = size
    curved, half = eye is Eye.RIGHT, np.radians(WIDE[eye] / 2)
    f = float(wide / 2 / (half if curved else np.tan(half)))
    return Lens(
        size, curved, (f, f), (wide / 2, high / 2), (0.0,) * (4 if curved else 5), 0
    )


def _solve(kept: Sequence[Seen], eye: Eye) -> tuple[Lens, Array]:
    """The lens that fits best, and how far each picture is from fitting, in pixels."""
    size = kept[0].size
    first = guess(eye, size)
    curved, (f, _), (x, y) = first.curved, first.focal, first.middle
    k = np.array([[f, 0, x], [0, f, y], [0, 0, 1]])
    chart: Any = [s.corners.reshape(1, -1, 3) for s in kept]
    spots: Any = [s.spots.reshape(1, -1, 2) for s in kept]
    if curved:
        how = cv2.fisheye
        flags = cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_RECOMPUTE_EXTRINSIC
        flags |= cv2.CALIB_FIX_SKEW
        bend = np.zeros((4, 1))
        _, k, bend, turns, moves = how.calibrate(
            chart, spots, size, k, bend, flags=flags, criteria=ENDS
        )
        put: list[Any] = [
            how.projectPoints(c, r, t, k, bend)[0]
            for c, r, t in zip(chart, turns, moves, strict=True)
        ]
    else:
        chart = [c.astype(np.float32) for c in chart]
        spots = [s.astype(np.float32) for s in spots]
        flags = cv2.CALIB_USE_INTRINSIC_GUESS
        _, k, bend, turns, moves = cv2.calibrateCamera(
            chart, spots, size, k, np.zeros(5), flags=flags, criteria=ENDS
        )
        put = [
            cv2.projectPoints(c, r, t, k, bend)[0]
            for c, r, t in zip(chart, turns, moves, strict=True)
        ]
    off: list[float] = [
        float(np.sqrt(((a.reshape(b.shape) - b) ** 2).sum(axis=2).mean()))
        for a, b in zip(put, spots, strict=True)
    ]
    focal, middle = (k[0, 0], k[1, 1]), (k[0, 2], k[1, 2])
    numbers = tuple(float(x) for x in np.ravel(bend)[: 4 if curved else 5])
    lens = Lens(
        size,
        curved,
        (float(focal[0]), float(focal[1])),
        (float(middle[0]), float(middle[1])),
        numbers,
        0.0,
    )
    return lens, np.array(off)


def fit(kept: Sequence[Seen], eye: Eye) -> Lens:
    """Measured from all of them. Its error is how much two lenses differ, each measured
    from half of the pictures: more than the whole one is out, if anything."""
    _, off = _solve(kept, eye)
    good = [k for k, o in zip(kept, off, strict=True) if o <= WORSE * np.median(off)]
    whole, _ = _solve(good, eye)
    halves = [_solve(good[i::2], eye)[0] for i in (0, 1)]
    return replace(whole, error=apart(*halves)[1])


def apart(a: Lens, b: Lens) -> tuple[float, float]:
    """How many degrees two lenses differ: at most in the middle half of the picture,
    and at most anywhere."""
    wide, high = a.size
    x, y = np.meshgrid(np.linspace(0, wide, 33), np.linspace(0, high, 19))
    spots = np.stack([x.ravel(), y.ravel()], axis=1)
    cos = np.clip((a.rays(spots) * b.rays(spots)).sum(axis=1), -1, 1)
    off = np.degrees(np.arccos(cos))
    near = (np.abs(spots / a.size - 0.5) <= 0.25).all(axis=1)
    return float(off[near].max()), float(off.max())


def stands(seen: Seen, lens: Lens) -> tuple[Array, Array]:
    """Where the middle of the chart is, in mm, as that camera sees it: forwards, left
    and up. The chart has to be printed at its real size. And which way its back faces,
    1 long."""
    rays = lens.rays(seen.spots)
    ahead = rays[:, 0] > 0.1  # the maths can't take one that's beside him
    flat = np.stack([-rays[:, 1], -rays[:, 2]], axis=1) / rays[:, :1]
    ok, r, t = cv2.solvePnP(seen.corners[ahead], flat[ahead], np.eye(3), np.zeros(5))
    if not ok:
        raise ValueError("the chart can't be placed")
    middle = np.array([ACROSS * SQUARE / 2, DOWN * SQUARE / 2, 0])
    how = cv2.Rodrigues(r)[0]

    def ours(x: Any) -> Array:
        right, down, on = x.tolist()
        return np.array([on, -right, -down])

    back = ours(how[:, 2])
    at = ours(how @ middle + t.ravel())
    return at, back if back @ at > 0 else -back
