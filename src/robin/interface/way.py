"""What his body senses, as whatever finds his way wants it: where his wheels and gyro
say that he is, and what his lidar saw in one whole turn, as if all at once. ROS 2 is
told both by interface/way/, which is a program of its own. Nothing here needs it.

In m and radians, as ROS 2 has them. x is ahead of where he began, and y to his left.
Times are the Pi's.
"""

import math
from bisect import bisect_right
from collections import deque
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from robin.body.shape import LIDAR, TRACK
from robin.body.wire import HIMSELF, NOTHING, Gyro, Slice, Wheels

BEAMS = 500  # in a scan. The lidar takes that many in a turn
GAP = 0.1  # s between two of the gyro's. Over a longer one it may have started afresh
FITS = 0.05  # m. What he sees may be this far from what's on the map, or twice that
KNOWS = 0.87  # the share of what he sees that fits, when he's where he thinks he is
SOME = 0.5  # of it is enough, with furniture beside him, where his wheels have him too,
NEARBY = 0.3, 0.2  # which is within so many m and radians,
BEYOND = 0.08  # if no more than this share of it lies on the far side of a wall
PAST = 0.15  # m behind it, or it may be the wall itself
AROUND = (-1, 0, 1)
LARGE = 0.25  # m. A table's leg is less, on the map too
ROUND = 0.5, 0.35  # m and radians to each side that he looks for a better place
FINE = 0.03  # m. The squares in which it's kept how far off the nearest mark is
SOFT = 0.04  # m from a mark, and a reading still counts for 1/e
# Every how many readings, and in m and radians: how far to each side, and by how much.
CLOSER = (
    (3, 0.12, 0.04, 0.09, 0.03),
    (2, 0.03, 0.015, 0.03, 0.01),
    (1, 0.01, 0.005, 0.008, 0.004),
)
LEANS = 0.02  # of the fit, that 0.1 m from where he thought he was costs
KEPT = 2.0  # s of where he was, for readings that come late


@dataclass(frozen=True)
class Place:
    at: float  # s
    x: float
    y: float
    heading: float  # it goes on counting, past a whole turn


@dataclass(frozen=True)
class Scan:
    """As if all taken `at` one time, from the lidar's middle. The first is towards his
    back, and they go round to his left's opposite: counterclockwise, as in ROS 2."""

    at: float
    far: tuple[float | None, ...]  # m. None: himself, or nothing known. inf: no echo


def _between(a: float, b: float, share: float) -> float:
    return a + (b - a) * share


class Odometry:
    """Where he is, from where he began. It drifts, and a map corrects that.

    How far he went is his wheels', and how much he turned is the gyro's: wheels slip,
    and more so as he turns."""

    def __init__(self) -> None:
        self._places: deque[Place] = deque()
        self._turned: deque[tuple[float, float]] = deque()  # when, and how far in all
        self._yaw: tuple[float, float] | None = None  # the gyro's last, as it said it
        self._wheels: Wheels | None = None
        self._used: float | None = None  # how much of the gyro's turning is counted

    def gyro(self, m: Gyro) -> None:
        was, self._yaw = self._yaw, (m.at, math.radians(m.yaw))
        if was is None or not 0 < m.at - was[0] <= GAP:
            # Whatever it says now is a new start. It goes on from where he was.
            self._turned.clear()
            self._turned.append((m.at, 0.0))
            self._used = None
            return
        by = math.remainder(self._yaw[1] - was[1], math.tau)
        self._turned.append((m.at, self._turned[-1][1] + by))
        while m.at - self._turned[0][0] > KEPT:
            self._turned.popleft()

    @property
    def heading(self) -> float:
        return self._places[-1].heading if self._places else 0.0

    @property
    def newest(self) -> float:
        """When the wheels last said something."""
        return self._places[-1].at if self._places else 0.0

    def wheels(self, m: Wheels) -> Place:
        was, self._wheels = self._wheels, m
        old = self._places[-1] if self._places else Place(m.at, 0, 0, 0)
        went = by = 0.0
        if was and was.boot == m.boot and m.at > was.at:
            left = (m.odometer[0] - was.odometer[0]) / 1000
            right = (m.odometer[1] - was.odometer[1]) / 1000
            went, by = (left + right) / 2, (right - left) * 1000 / TRACK
        # The gyro's newest may not have come yet. By counting from what was used,
        # what's missing now is in the next.
        said = self._said(m.at)
        if said is not None and self._used is not None:
            by = said - self._used
        self._used = said
        middle = old.heading + by / 2
        new = Place(
            m.at,
            old.x + went * math.cos(middle),
            old.y + went * math.sin(middle),
            old.heading + by,
        )
        self._places.append(new)
        while new.at - self._places[0].at > KEPT:
            self._places.popleft()
        return new

    def _said(self, at: float) -> float | None:
        t = self._turned
        if not t or at < t[0][0] - GAP or at > t[-1][0] + GAP:
            return None
        i = bisect_right(t, at, key=lambda x: x[0])
        if i == 0:
            return t[0][1]
        if i == len(t):
            return t[-1][1]
        (t0, a), (t1, b) = t[i - 1], t[i]
        return _between(a, b, (at - t0) / (t1 - t0))

    def after(self, at: float) -> bool:
        """Is that before all that's kept? Then nobody will ever know."""
        return bool(self._places) and at < self._places[0].at

    def place(self, at: float) -> Place | None:
        """Where he was then. None: before what's kept, or he hasn't said yet."""
        p = self._places
        if not p or not p[0].at <= at <= p[-1].at:
            return None
        i = min(bisect_right(p, at, key=lambda x: x.at), len(p) - 1)
        if i == 0:
            return p[0]
        a, b = p[i - 1], p[i]
        share = (at - a.at) / (b.at - a.at) if b.at > a.at else 1.0
        heading = _between(a.heading, b.heading, share)
        # Between two of the wheels' he may have turned unevenly, and the gyro knows.
        begin, now, end = self._said(a.at), self._said(at), self._said(b.at)
        if begin is not None and now is not None and end is not None:
            heading = a.heading + now - begin
        return Place(at, _between(a.x, b.x, share), _between(a.y, b.y, share), heading)


class Turns:
    """Puts whole turns of the lidar together. He moves meanwhile, so each reading is
    put where he was when it was taken, and then seen from where he was at the end."""

    def __init__(self, odometry: Odometry) -> None:
        self._odometry = odometry
        self._readings: list[tuple[float, float, int]] = []  # when, where to, mm
        self._waiting: deque[list[tuple[float, float, int]]] = deque()
        self._last: float | None = None  # degrees, of the newest reading

    def add(self, m: Slice) -> None:
        for i, mm in enumerate(m.mm):
            bearing = math.remainder(m.start + i * m.step, 360)
            # It turns to the right, so behind him it goes from -180 to 180.
            if self._last is not None and bearing - self._last > 180:
                if self._readings:
                    self._waiting.append(self._readings)
                self._readings = []
            self._last = bearing
            self._readings.append((m.at + i * m.each, bearing, mm))

    def ready(self) -> list[Scan]:
        """Ask after each Wheels: a turn waits for the wheels' figures of its end."""
        scans: list[Scan] = []
        while self._waiting:
            end = self._odometry.place(self._waiting[0][-1][0])
            if end is None:
                if self._odometry.after(self._waiting[0][-1][0]):
                    self._waiting.popleft()  # from before what's kept
                    continue
                break
            scans.append(self._scan(self._waiting.popleft(), end))
        return scans

    def _scan(self, readings: Sequence[tuple[float, float, int]], end: Place) -> Scan:
        far: list[float | None] = [None] * BEAMS
        x0, y0 = eye(end)
        for at, bearing, mm in readings:
            then = self._odometry.place(at)
            if mm == HIMSELF or then is None:
                continue
            towards = then.heading + math.radians(bearing)
            if mm == NOTHING:
                i = _beam(towards - end.heading)
                if far[i] is None:
                    far[i] = math.inf
                continue
            x, y = eye(then)
            dx = x + mm / 1000 * math.cos(towards) - x0
            dy = y + mm / 1000 * math.sin(towards) - y0
            i = _beam(math.atan2(dy, dx) - end.heading)
            was = far[i]
            far[i] = min(math.inf if was is None else was, math.hypot(dx, dy))
        return Scan(end.at, tuple(far))


def _beam(angle: float) -> int:
    share = (math.remainder(angle, math.tau) + math.pi) / math.tau
    return round(share * BEAMS) % BEAMS


def eye(place: Place) -> tuple[float, float]:
    """Where the lidar's middle is, when he's there."""
    ahead, left = LIDAR[0] / 1000, LIDAR[1] / 1000
    cos, sin = math.cos(place.heading), math.sin(place.heading)
    return place.x + ahead * cos - left * sin, place.y + ahead * sin + left * cos


class OnTheMap:
    """Where he is on a map, at any moment. ROS 2 says it now and then, about a moment
    that has passed, and his own reckoning says how he has moved since."""

    def __init__(self, reckoning: Odometry) -> None:
        self._own = reckoning
        self._from: tuple[Place, Place] | None = None  # the same moment, by each

    def told(self, on_map: Place) -> None:
        if own := self._own.place(on_map.at):
            self._from = on_map, own

    def place(self, at: float) -> Place | None:
        own = self._own.place(at)
        if not own or not self._from:
            return None
        there, then = self._from
        turned = there.heading - then.heading
        c, s = math.cos(turned), math.sin(turned)
        x, y = own.x - then.x, own.y - then.y
        return Place(
            at, there.x + x * c - y * s, there.y + x * s + y * c, own.heading + turned
        )


def lies(on_map: Place, own: Place) -> tuple[float, float, float]:
    """How his own reckoning lies on the map: where it began, and how far it's turned.
    Both are of the same moment."""
    turned = on_map.heading - own.heading
    c, s = math.cos(turned), math.sin(turned)
    x, y = own.x * c - own.y * s, own.x * s + own.y * c
    return on_map.x - x, on_map.y - y, turned


class Plan:
    """What's drawn on a map, to see whether he's where he thinks he is. ROS 2 doesn't
    say when he's lost: it goes on naming a place."""

    def __init__(self, marks: Iterable[tuple[float, float]]) -> None:
        """`marks`: in m, the middle of each cell with something in it."""
        marks = [*marks]
        cells = np.array([self._cell(x, y) for x, y in marks], int).reshape(-1, 2)
        edge = 2
        self._low = cells.min(0) - edge if len(cells) else np.zeros(2, int)
        size = cells.max(0) - self._low + edge + 1 if len(cells) else (1, 1)
        self._solid = set(_large({(int(i), int(j)) for i, j in cells}))
        # Each with those round it. Along the edge there's nothing.
        self._near = np.zeros(size, bool)
        for i, j in cells - self._low:
            self._near[i - 1 : i + 2, j - 1 : j + 2] = True
        self._walls = np.zeros(size, bool)
        for i, j in self._solid:
            self._walls[i - self._low[0], j - self._low[1]] = True
        self._soft = _Soft(marks)

    @staticmethod
    def _cell(x: float, y: float) -> tuple[int, int]:
        return round(x / FITS), round(y / FITS)

    def _drawn(self, x: Numbers, y: Numbers) -> Numbers:
        wide, high = self._near.shape
        i = np.rint(x / FITS).astype(int) - self._low[0]
        j = np.rint(y / FITS).astype(int) - self._low[1]
        return self._near[i.clip(0, wide - 1), j.clip(0, high - 1)]

    def drawn(self, x: float, y: float) -> bool:
        return bool(self._drawn(np.array([x]), np.array([y]))[0])

    def solid(self, x: float, y: float) -> bool:
        """Is it part of something large, such as a wall? A table's leg is drawn too."""
        i, j = self._cell(x, y)
        return any((i + a, j + b) in self._solid for a in AROUND for b in AROUND)

    def knows(
        self, scan: Scan | None, place: Place | None, own: Place | None = None
    ) -> bool:
        """Is he where he thinks he is? Tried 90 times with a wrong idea of it: at 0.88
        or more he was at most 110 mm out, and from 190 mm out it was 0.85 or less.
        Somebody close by covers a lot, so once isn't enough to call him lost.

        A bed in a new place covers a lot too, and for good. `own` is where his wheels
        have him, since he last knew. There, less has to fit, but he can't see through
        walls. Tried 2,880 times among moved furniture, with his wheels up to 0.25 m
        out: `near` found him 2,860 times instead of 2,756, and was never wrong."""
        if scan is None or place is None:
            return False
        fits = self.fits(scan, place)
        return fits >= KNOWS or (
            own is not None
            and fits >= SOME
            and math.hypot(place.x - own.x, place.y - own.y) < NEARBY[0]
            and abs(math.remainder(place.heading - own.heading, math.tau)) < NEARBY[1]
            and self.beyond(scan, place) <= BEYOND
        )

    def beyond(self, scan: Scan, place: Place) -> float:
        """The share of what he sees that he'd see through a wall, if he's there."""
        far, bearing = _seen(scan)
        if not len(far):
            return 0.0
        x, y = eye(place)
        a = place.heading + bearing[:, None]
        along = np.arange(0.1, far.max(), 0.8 * FITS)
        wide, high = self._walls.shape
        i = np.rint((x + along * np.cos(a)) / FITS).astype(int) - self._low[0]
        j = np.rint((y + along * np.sin(a)) / FITS).astype(int) - self._low[1]
        walls = self._walls[i.clip(0, wide - 1), j.clip(0, high - 1)]
        return float((walls & (along < far[:, None] - PAST)).any(1).mean())

    def fits(self, scan: Scan, place: Place) -> float:
        """The share of what he sees that's on the map, if he's there. People and moved
        chairs aren't on it, so it's never quite 1."""
        far, bearing = _seen(scan)
        if not len(far):
            return 0.0
        at = np.array([[place.x, place.y, place.heading]])
        return float(self._fits(far, bearing, at)[0])

    def _fits(self, far: Numbers, bearing: Numbers, places: Numbers) -> Numbers:
        x, y, heading = (places[:, i, None] for i in range(3))
        ahead, left = LIDAR[0] / 1000, LIDAR[1] / 1000
        c, s = np.cos(heading), np.sin(heading)
        a = heading + bearing
        return self._drawn(
            x + ahead * c - left * s + far * np.cos(a),
            y + ahead * s + left * c + far * np.sin(a),
        ).mean(1)

    def near(self, scan: Scan, place: Place, own: Place | None = None) -> Place | None:
        """Where he really is, if that's within ROUND of there. With furniture in new
        places close by, ROS 2 can stay 10 cm out, and never notice.

        Tried 1,200 times in the invented home, with furniture moved: from up to 0.5 m
        and some 20 degrees off, it found him to within 6 cm 98 times in 100, and
        otherwise said None. From 1 to 3 m off it always did."""
        far, bearing = _seen(scan)
        if not len(far):
            return None
        best = np.array([place.x, place.y, place.heading])
        few = max(1, len(far) // 120)
        for use, wide, step, turn, by in (
            (few, ROUND[0], 0.08, ROUND[1], 0.06),
            (2, 0.09, 0.03, 0.06, 0.02),
        ):
            o = np.arange(-wide, wide + 1e-9, step)
            t = np.arange(-turn, turn + 1e-9, by)
            tried = np.stack(np.meshgrid(o, o, t, indexing="ij"), -1).reshape(-1, 3)
            tried = tried + best
            fit = self._fits(far[::use], bearing[::use], tried)
            best = tried[fit >= fit.max() - 0.005].mean(0)
        x, y, heading = (float(v) for v in best)
        found = Place(scan.at, x, y, heading)
        return found if self.knows(scan, found, own) else None

    def closer(self, scan: Scan, place: Place) -> Place:
        """The same place more exactly, if he's within 0.1 m of it. For what he
        remembers of things close by: ROS 2's place wobbles, and then one chair is
        marked in many places.

        Tried 240 times in the invented home, with furniture moved: apart from the map's
        own shift, which was the same everywhere, it was 10 mm out half of the time, and
        24 at most. ROS 2, at the end of 177 trips, was 36 out half of the time, and up
        to 100."""
        far, bearing = _seen(scan)
        if not len(far):
            return place
        thought = best = np.array([place.x, place.y, place.heading])
        ahead, left = LIDAR[0] / 1000, LIDAR[1] / 1000
        for use, wide, step, turn, by in CLOSER:
            o = np.arange(-wide, wide + 1e-9, step)
            t = np.arange(-turn, turn + 1e-9, by)
            tried = np.stack(np.meshgrid(o, o, t, indexing="ij"), -1).reshape(-1, 3)
            tried = tried + best
            x, y, heading = (tried[:, i, None] for i in range(3))
            c, s = np.cos(heading), np.sin(heading)
            a, r = heading + bearing[::use], far[::use]
            fit = self._soft.at(
                x + ahead * c - left * s + r * np.cos(a),
                y + ahead * s + left * c + r * np.sin(a),
            ).mean(1)
            # Along a bare wall every place fits as well as the next.
            off = np.hypot(*(tried[:, :2] - thought[:2]).T)
            best = tried[(fit - LEANS * (off / 0.1) ** 2).argmax()]
        x, y, heading = (float(v) for v in best)
        return Place(place.at, x, y, heading)


class _Soft:
    """How well a reading fits that lands there: 1 on a mark, and less farther off."""

    def __init__(self, marks: Sequence[tuple[float, float]]) -> None:
        at = np.array(marks, float).reshape(-1, 2)
        edge = math.ceil(3 * SOFT / FINE) + 1
        self._low = at.min(0) - edge * FINE if len(at) else np.zeros(2)
        size = (
            (at.max(0) - self._low) / FINE + edge + 2 if len(at) else np.array([2, 2])
        )
        off: Numbers = np.full(size.astype(int), math.inf)
        cells: Numbers = np.rint((at - self._low) / FINE).astype(int)
        for i in range(1 - edge, edge):
            for j in range(1 - edge, edge):
                c: Numbers = cells + (i, j)
                far = np.hypot(*(c * FINE + self._low - at).T)
                np.minimum.at(off, (c[:, 0], c[:, 1]), far)
        self._fits = np.exp(-((off / SOFT) ** 2))

    def at(self, x: Numbers, y: Numbers) -> Numbers:
        """In between, as much of each of the four round it."""
        wide, high = self._fits.shape
        u = ((x - self._low[0]) / FINE).clip(0, wide - 1.001)
        v = ((y - self._low[1]) / FINE).clip(0, high - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b, f = u - i, v - j, self._fits
        return (1 - a) * ((1 - b) * f[i, j] + b * f[i, j + 1]) + a * (
            (1 - b) * f[i + 1, j] + b * f[i + 1, j + 1]
        )


def _large(cells: set[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    """Those that hang together over LARGE or more."""
    left = set(cells)
    while left:
        todo = [left.pop()]
        together = list(todo)
        while todo:
            i, j = todo.pop()
            for c in ((i + a, j + b) for a in AROUND for b in AROUND):
                if c in left:
                    left.remove(c)
                    todo.append(c)
                    together.append(c)
        sides = [max(v) - min(v) for v in zip(*together, strict=True)]
        if max(sides) * FITS >= LARGE:
            yield from together


type Numbers = np.ndarray[Any, np.dtype[Any]]


def _seen(scan: Scan) -> tuple[Numbers, Numbers]:
    """How far, and which way from straight ahead, for each that met something."""
    far = np.array([math.inf if r is None else r for r in scan.far])
    bearing = np.arange(len(far)) * math.tau / len(far) - math.pi
    met = np.isfinite(far)
    return far[met], bearing[met]


def beam_at(angle: float, n: int) -> float:
    """Which of a turn's `n` readings looks that way, as he stands."""
    return (math.remainder(angle, math.tau) + math.pi) / math.tau * n
