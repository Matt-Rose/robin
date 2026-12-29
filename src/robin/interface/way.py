"""What his body senses, as whatever finds his way wants it: where his wheels and gyro
say that he is, and what his lidar saw in one whole turn, as if all at once. ROS 2 is
told both by interface/way/, which is a program of its own. Nothing here needs it.

In m and radians, as ROS 2 has them. x is ahead of where he began, and y to his left.
Times are the Pi's.
"""

import math
from bisect import bisect_right
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from robin.body.shape import LIDAR, TRACK
from robin.body.wire import HIMSELF, NOTHING, Gyro, Slice, Wheels

BEAMS = 500  # in a scan. The lidar takes that many in a turn
GAP = 0.1  # s between two of the gyro's. Over a longer one it may have started afresh
FITS = 0.05  # m. What he sees may be this far from what's on the map, or twice that
KNOWS = 0.87  # the share of what he sees that fits, when he's where he thinks he is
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


class Plan:
    """What's drawn on a map, to see whether he's where he thinks he is. ROS 2 doesn't
    say when he's lost: it goes on naming a place."""

    def __init__(self, marks: Iterable[tuple[float, float]]) -> None:
        """`marks`: in m, the middle of each cell with something in it."""
        self._near = {
            (i + a, j + b)
            for i, j in (self._cell(x, y) for x, y in marks)
            for a in (-1, 0, 1)
            for b in (-1, 0, 1)
        }

    @staticmethod
    def _cell(x: float, y: float) -> tuple[int, int]:
        return round(x / FITS), round(y / FITS)

    def knows(self, scan: Scan | None, place: Place | None) -> bool:
        """Is he where he thinks he is? Tried 90 times with a wrong idea of it: at 0.88
        or more he was at most 110 mm out, and from 190 mm out it was 0.85 or less.
        Somebody close by covers a lot, so once isn't enough to call him lost."""
        if scan is None or place is None:
            return False
        return self.fits(scan, place) >= KNOWS

    def fits(self, scan: Scan, place: Place) -> float:
        """The share of what he sees that's on the map, if he's there. People and moved
        chairs aren't on it, so it's never quite 1."""
        x, y = eye(place)
        seen = found = 0
        for i, far in enumerate(scan.far):
            if far is None or far == math.inf:
                continue
            a = place.heading - math.pi + i * math.tau / len(scan.far)
            seen += 1
            at = self._cell(x + far * math.cos(a), y + far * math.sin(a))
            found += at in self._near
        return found / seen if seen else 0.0
