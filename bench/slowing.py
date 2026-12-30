"""Finds steady braking in measurements that are noisy: when it began, how hard it was
and how long it lasted. From where he was, or from what a sensor on him felt."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Numbers = NDArray[np.float64]


@dataclass(frozen=True)
class Fit:
    height: float
    begins: float  # s
    lasts: float  # s


def fit_places(times: Numbers, places: Numbers) -> Fit:
    """The steady speed, its height, and then the even braking to nothing, that come
    nearest to where he was at each moment."""

    def shape(t: Numbers, s: Numbers, d: Numbers) -> Numbers:
        slowing = np.clip(t - s, 0, d)
        gone = np.minimum(t, s) + slowing - slowing**2 / (2 * d)
        return gone - gone.mean(axis=2, keepdims=True)

    return _fit(times, places - places.mean(), shape)


@dataclass(frozen=True)
class Slowing:
    """In one stage, or in two if one wheel stops before the other."""

    begins: float  # s
    stages: list[tuple[float, float]]  # mm/s^2, and s

    @property
    def lost(self) -> float:  # mm/s
        return sum(rate * lasts for rate, lasts in self.stages)

    def carries(self, speed: float) -> float:
        """mm from when it began. Scaled to that speed, so an error in the sensor's own
        scale doesn't matter."""
        scale, gone = speed / self.lost, 0.0
        for rate, lasts in self.stages:
            gone += speed * lasts - scale * rate * lasts**2 / 2
            speed -= scale * rate * lasts
        return gone


def fit_slowing(times: Numbers, slowing: Numbers) -> Slowing:
    """The braking that comes nearest to what the sensor felt. Adding its readings up
    into speeds or distances would add up their noise as well."""
    every = float(np.median(np.diff(times)))

    def share(t: Numbers, s: Numbers, d: Numbers) -> Numbers:
        """Of each reading's 10 ms, that lies between s and s + d."""
        return np.clip(np.minimum(t, s + d) - np.maximum(t - every, s), 0, None) / every

    one = _fit(times, slowing, share)
    left = slowing - one.height * share(
        times, np.array(one.begins), np.array(one.lasts)
    )
    alone = best = float((left**2).sum())
    begins, stages = one.begins, [(one.height, one.lasts)]
    # The second can be far longer: one wheel stops, and the other slides on.
    firsts = np.geomspace(0.01, one.lasts * 1.5, 25)
    seconds = np.geomspace(0.01, 0.8, 30)
    for _ in range(2):
        for s in begins + np.linspace(-0.01, 0.01, 5):
            for first in firsts:
                a = share(times, np.array(s), np.array(first))
                b = share(times, np.array(s + first), seconds[:, None])
                aa, ab, bb = float(a @ a), b @ a, (b**2).sum(axis=1)
                ya, yb = float(a @ slowing), b @ slowing
                whole = np.maximum(aa * bb - ab**2, 1e-9)
                h, k = (ya * bb - yb * ab) / whole, (yb * aa - ya * ab) / whole
                rest = float(slowing @ slowing) - h * ya - k * yb
                rest = np.where((h > 0) & (k > 0), rest, np.inf)
                if rest[i := int(rest.argmin())] < best:
                    best, begins = float(rest[i]), float(s)
                    stages = [
                        (float(h[i]), float(first)),
                        (float(k[i]), float(seconds[i])),
                    ]
        near = np.linspace(0.85, 1.15, 13)
        firsts, seconds = stages[0][1] * near, stages[-1][1] * near
    if alone - best < 25 * best / (len(times) - 5):  # as likely to be noise
        return Slowing(one.begins, [(one.height, one.lasts)])
    return Slowing(begins, stages)


def _fit(
    times: Numbers,
    values: Numbers,
    shape: Callable[[Numbers, Numbers, Numbers], Numbers],
) -> Fit:
    t0 = float(times[0])
    t, span = times - t0, float(times[-1]) - t0
    begins, lasts = (0.0, span), (0.004, min(0.8, span))
    best = Fit(0, 0, 0)
    for _ in range(5):
        s = np.linspace(*begins, 61)[:, None, None]
        d = np.linspace(*lasts, 61)[None, :, None]
        shapes = shape(t, s, d)
        size = np.maximum((shapes**2).sum(axis=2), 1e-12)
        height = (shapes * values).sum(axis=2) / size
        explained = np.where(height > 0, height**2 * size, 0)
        i, j = np.unravel_index(int(explained.argmax()), explained.shape)
        best = Fit(float(height[i, j]), float(s[i, 0, 0]), float(d[0, j, 0]))
        ds, dd = (begins[1] - begins[0]) / 10, (lasts[1] - lasts[0]) / 10
        begins = max(0.0, best.begins - ds), min(span, best.begins + ds)
        lasts = max(0.002, best.lasts - dd), best.lasts + dd
    return Fit(best.height, t0 + best.begins, best.lasts)
