"""Pretend cameras for his eyes: pictures of the chart, as a lens that we know would
take them. For the tests of the lens and of measuring it."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

import cv2
import numpy as np
from numpy.typing import NDArray

from robin.body.wire import Eye
from robin.interface import chart
from robin.interface.chart import Seen
from robin.interface.lens import Array, Lens

SIZE = 1920, 1080
# Like the makers' figures, and then not quite: off the middle, and bent.
LENSES = {
    Eye.RIGHT: Lens(
        SIZE, True, (872, 869), (978, 527), (0.021, -0.012, 0.004, -0.001), 0
    ),
    Eye.LEFT: Lens(
        SIZE, False, (1668, 1665), (941, 556), (0.09, -0.21, 0.001, -0.002, 0.08), 0
    ),
}
FINER = (
    1.3  # times the picture's own pixels: the chart that it looks at. More, and thin
)
# lines fall between its pixels


def turn(about: Array) -> Array:
    """Radians round each axis, as OpenCV has it."""
    return cv2.Rodrigues(about)[0].astype(np.float64)


@dataclass(frozen=True)
class Camera:
    lens: Lens

    @cached_property
    def _rays(self) -> NDArray[np.float32]:
        """Which way each pixel looks: right, down and ahead."""
        wide, high = self.lens.size
        x, y = np.meshgrid(np.arange(wide), np.arange(high))
        ray = self.lens.rays(np.stack([x.ravel(), y.ravel()], axis=1).astype(float))
        way = np.stack([-ray[:, 1], -ray[:, 2], ray[:, 0]], axis=1)
        return way.astype(np.float32)

    def picture(self, how: Array, middle: Array, seed: int = 0) -> chart.Image:
        """The chart, turned like that, with its middle there: mm to the right, down and
        ahead of the lens."""
        dpi = FINER * self.lens.focal[0] / float(np.linalg.norm(middle)) * 25.4
        page = chart.draw(dpi)
        there = self._rays @ how.astype(np.float32)  # in the chart's own directions
        start = (-middle @ how).astype(np.float32)
        with np.errstate(divide="ignore", invalid="ignore"):
            far = -start[2] / there[:, 2]
            on = (start[:2] + there[:, :2] * far[:, None]) * (dpi / 25.4)
        on += np.array(page.shape[::-1], np.float32) / 2
        on[~((far > 0) & (np.abs(on) < 1e4).all(axis=1))] = -9  # nothing there
        x, y = (v.reshape(self.lens.size[::-1]) for v in on.T)
        grey = cv2.remap(page, x, y, cv2.INTER_LINEAR, borderValue=(90,))
        noise = np.random.default_rng(seed).normal(0, 3, grey.shape).astype(np.float32)
        soft = cv2.GaussianBlur(grey, (0, 0), 0.8) + noise
        return np.clip(soft, 0, 255).astype(np.uint8)


def held_about(
    lens: Lens, seed: int, near: float, far: float
) -> Iterator[tuple[Array, Array]]:
    """Somebody holds the chart in every part of the view, a little askew each time. How
    it's turned, and where its middle is."""
    rng = np.random.default_rng(seed)
    wide, high = lens.size
    while True:
        for y in (0.15, 0.5, 0.85):
            for x in (0.08, 0.3, 0.5, 0.7, 0.92):
                spot = np.array([x, y]) + rng.uniform(-0.05, 0.05, 2)
                ray = lens.rays([(spot[0] * wide, spot[1] * high)])[0]
                right, down, ahead = -ray[1], -ray[2], ray[0]
                # Towards him, and then up to 35 degrees off it.
                facing = np.array([np.arcsin(down) * -1, np.arctan2(right, ahead), 0])
                how = turn(np.array([0, facing[1], 0])) @ turn(
                    np.array([facing[0], 0, 0])
                )
                askew = np.radians(rng.uniform(-35, 35, 3) * (1, 1, 0.5))
                yield (
                    how @ turn(askew),
                    np.array([right, down, ahead]) * rng.uniform(near, far),
                )


def _matrix(one: Lens) -> Array:
    (fx, fy), (cx, cy) = one.focal, one.middle
    return np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])


def there(one: Lens, points: Array) -> Array:
    """Where OpenCV puts these in the picture: right, down and ahead."""
    how, none = cv2.fisheye if one.curved else cv2, np.zeros(3)
    at = points.reshape(1, -1, 3)
    spots = how.projectPoints(at, none, none, _matrix(one), np.array(one.bend, float))[
        0
    ]
    return spots.reshape(-1, 2).astype(np.float64)


def looked_at(
    one: Lens, how: Array, middle: Array, off: float = 0.0, seed: int = 0
) -> Seen | None:
    """What `find` would say of the chart held like that, without the picture."""
    every = np.asarray(chart.BOARD.getChessboardCorners(), float)
    half = np.array([chart.ACROSS, chart.DOWN, 0]) * chart.SQUARE / 2
    points = (every - half) @ how.T + middle
    spots = there(one, points)
    spots += np.random.default_rng(seed).normal(0, 0.1 + off, spots.shape)
    inside = ((spots > 0) & (spots < one.size)).all(axis=1) & (points[:, 2] > 0)
    ids = np.flatnonzero(inside).astype(np.int32)
    return Seen(ids, spots[inside], one.size) if len(ids) >= chart.FEWEST else None
