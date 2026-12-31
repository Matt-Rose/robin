"""Has he room for what he's about to do, beside him and behind? The safety controller
only looks ahead. So nothing may take his sides or his tail to where the lidar has just
seen something, neither the finder nor he himself, looking round.

    sides.sees(scan, then, worst.beside(where))
    share = sides.room(now, speed, turn)      # 1: all of it. 0: none

`then` and `now` are where he was at the scan and where he is, by his own reckoning. The
lidar doesn't see what's higher or lower than it is. So worst.py adds what it knows of,
a table's edge, say, and whatever nobody has looked at.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from robin.body.shape import BUMPER, OUTLINE
from robin.interface.way import Place, Scan, eye

AHEAD = 0.5  # s. He may go on as he's asked for that long before he hears otherwise:
# a break in the connection (0.3), there and back (0.06), a round of either program
# (0.05), and as if he still went that fast while he brakes (0.08)
MARGIN = 0.02  # m to each side, for what the lidar and his reckoning are out by
WORSE = 0.002  # m. Nearer than that he may still slip by, losing this much at most
LEAST = 0.01  # m. And nearer than this he may only move away
HAIR = 1e-5  # m. Or straight along it, whatever the last decimal says
SHARES = 1.0, 0.5, 0.25
JOINED = 0.15  # m between two readings of one thing
UNSEEN = 0.04  # m of it, at most, that lie between two beams
OLD = 1.0  # s. An older scan says nothing
CLOSE = 1.0  # m that he remembers what a strut hides
KEEPS = 30.0  # s that he does
INSIDE = 0.03  # m within his outline. He stands there, so whatever was there is gone

AWAY, TURNED = 0.10, 0.3  # m or radians from where he pushed on something
LEVER = 0.25  # m from his middle, about where his sides are
ALIKE = 0.5  # the cosine between two ways of moving
TRIES = 2  # how often he may ask for what the safety controller doesn't let him do
OVER = 0.5  # s that he isn't held for, and then that try is over

type Points = NDArray[np.float64]


@dataclass
class _Held:
    there: Place  # and when it last was
    speed: float
    turn: float
    tries: int = 1


class Sides:
    def __init__(self) -> None:
        self._held: list[_Held] = []
        self._at = -math.inf  # of the last scan
        self.seen: Points = np.empty((0, 3))  # x, y, and when it was seen
        self._by_lidar: Points = self.seen  # that part of it
        # Where he pushed on something, and how he was moving.
        self._met: tuple[Place, float, float] | None = None

    def sees(
        self, scan: Scan, then: Place, more: Sequence[tuple[float, float]] = ()
    ) -> None:
        """`more`: what the lidar doesn't see, as Worst.beside gives it.

        One of his struts may hide a chair's leg, and that just while his tail swings
        towards it. So what isn't seen now because he's in the way of it himself is
        taken to be where it was. Not `more`: that's all there is each time, and what
        was only guessed from where he stood before would hem him in."""
        old = self._by_lidar
        x, y = eye(then)
        dx, dy = old[:, 0] - x, old[:, 1] - y
        n = len(scan.far)
        turned = np.arctan2(dy, dx) - then.heading + math.pi
        beam = np.rint(turned / math.tau * n).astype(int) % n
        hides = np.array([r is None for r in scan.far])[beam]
        kept = (
            (_clear(old, then) > -INSIDE)
            & hides
            & (np.hypot(dx, dy) < CLOSE)
            & (scan.at - old[:, 2] < KEEPS)
        )
        self._by_lidar = np.concatenate([_points(scan, then), old[kept]])
        self.seen = np.concatenate([self._by_lidar, _placed(more, then)])
        self._at = scan.at

    def begin(self) -> None:
        """A new trip. What held him on the last may have gone."""
        self._held = []

    def held(self, now: Place, speed: float, turn: float) -> None:
        """The safety controller doesn't let him do that. It remembers people after
        they've gone, so he may ask once more. After that, he'd only creep up to the
        same table over and over."""
        for h in self._held:
            if _near(now, h.there) and _alike((speed, turn), (h.speed, h.turn)):
                h.tries += now.at - h.there.at > OVER
                at = h.there
                h.there = Place(now.at, at.x, at.y, at.heading)
                return
        self._held.append(_Held(now, speed, turn))

    def _held_again(self, now: Place, speed: float, turn: float) -> bool:
        return any(
            h.tries >= TRIES
            and now.at - h.there.at > OVER
            and _near(now, h.there)
            and _alike((speed, turn), (h.speed, h.turn))
            for h in self._held
        )

    def met(self, now: Place, speed: float, turn: float) -> None:
        """He was stopped for pushing on something as he did that. None of his senses
        may know of it, and sent again he'd only do the same."""
        self._met = now, speed, turn

    def _again(self, now: Place, speed: float, turn: float) -> bool:
        if self._met is None:
            return False
        there, s, t = self._met
        if not _near(now, there):
            self._met = None
            return False
        return _alike((speed, turn), (s, t))

    def room(self, now: Place, speed: float, turn: float) -> float:
        """How much of that, in m/s and rad/s, he may do."""
        if now.at - self._at > OLD or self._again(now, speed, turn):
            return 0.0
        if self._held_again(now, speed, turn):
            return 0.0
        here = _clear(self.seen, now)
        # For each thing by itself: close to one, he may still not get close to another.
        # And never a little nearer each time.
        least = np.where(here > LEAST, np.maximum(here - WORSE, LEAST), here - HAIR)
        least = np.minimum(MARGIN, least)
        for share in SHARES:
            ways = (
                _moved(now, speed * share, turn * share, t) for t in (AHEAD / 2, AHEAD)
            )
            if all((_clear(self.seen, p) >= least).all() for p in ways):
                return share
        return 0.0


def _near(now: Place, there: Place) -> bool:
    turned = abs(math.remainder(now.heading - there.heading, math.tau))
    return math.hypot(now.x - there.x, now.y - there.y) <= AWAY and turned <= TURNED


def _alike(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Speed and turn, much the same? Slantwise forwards may well get him past what
    straight on doesn't."""
    (v, w), (s, t) = a, b
    one, other = (v, w * LEVER), (s, t * LEVER)
    along = one[0] * other[0] + one[1] * other[1]
    return along > ALIKE * math.hypot(*one) * math.hypot(*other)


def _placed(more: Sequence[tuple[float, float]], then: Place) -> Points:
    ahead, left = np.array(more, float).reshape(-1, 2).T
    c, s = math.cos(then.heading), math.sin(then.heading)
    x, y = then.x + ahead * c - left * s, then.y + ahead * s + left * c
    return np.column_stack([x, y, np.full(len(x), then.at)])


def _points(scan: Scan, then: Place) -> Points:
    far = np.array([math.inf if r is None else r for r in scan.far])
    n, (x, y) = len(far), eye(then)
    at = then.heading - math.pi + np.arange(n) * math.tau / n
    some = np.flatnonzero(np.isfinite(far))
    there = np.full((n, 2), math.inf)
    there[some, 0] = x + far[some] * np.cos(at[some])
    there[some, 1] = y + far[some] * np.sin(at[some])
    ends = [_goes_on(there, at, (x, y), way) for way in (1, -1)]
    points = np.concatenate([there[some], *ends])
    return np.column_stack([points, np.full(len(points), scan.at)])


def _goes_on(there: Points, at: Points, eye: tuple[float, float], way: int) -> Points:
    """An open door, say, seen nearly along it: its readings are far apart, so it may go
    on past the last one, almost to where the next beam would have met it."""
    before, after = np.roll(there, way, 0), np.roll(there, -way, 0)
    with np.errstate(invalid="ignore"):
        along = there - before
        gap = np.hypot(*along.T)
        last = (gap > 0) & (gap < JOINED) & ~(np.hypot(*(after - there).T) < JOINED)
    here, along = there[last], along[last] / gap[last, None]
    beam = np.roll(at, -way)[last]
    # How far along it from the last reading to that beam.
    c, s = np.cos(beam), np.sin(beam)
    across = along[:, 0] * s - along[:, 1] * c
    off = (eye[0] - here[:, 0]) * s - (eye[1] - here[:, 1]) * c
    with np.errstate(divide="ignore", invalid="ignore"):
        more = off / across
    more = np.where((more >= 0) & (more < UNSEEN), more, UNSEEN)
    return here + along * more[:, None]


def _moved(p: Place, speed: float, turn: float, t: float) -> Place:
    middle = p.heading + turn * t / 2
    x, y = p.x + speed * t * math.cos(middle), p.y + speed * t * math.sin(middle)
    return Place(p.at, x, y, p.heading + turn * t)


def _clear(seen: Points, p: Place) -> NDArray[np.float64]:
    """m from his outline to each of them. Less than 0: it's inside."""
    dx, dy = seen[:, 0] - p.x, seen[:, 1] - p.y
    c, s = math.cos(p.heading), math.sin(p.heading)
    ahead, left = dx * c + dy * s, np.abs(dy * c - dx * s)
    nearest = np.full(len(seen), math.inf)
    for back, side in OUTLINE:
        along = np.maximum(ahead - BUMPER / 1000, -back / 1000 - ahead)
        beside = left - side / 1000
        out = np.hypot(np.maximum(along, 0), np.maximum(beside, 0))
        within = np.minimum(np.maximum(along, beside), 0)
        nearest = np.minimum(nearest, out + within)
    return nearest
