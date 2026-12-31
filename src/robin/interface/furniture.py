"""Which legs his lidar sees, and which of them belong together: a table, a bed or a
chair. Whatever joins two of them is above or below where it looks, so what may be there
has to be told from the legs alone. What follows from that is in `worst.py`.

In m, on the map, as in way.py.
"""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations

import numpy as np

from robin.interface.way import Place, Plan, Scan, beam_at, eye

STEP = 0.05  # m along the map, from one look at it to the next
THIN = 0.10  # m across. A thicker thing isn't a leg
FREE = 0.15  # m that it stands clear of whatever is behind it
LEGS = 0.40, 2.0  # m between two of them. He doesn't fit through less
SEAT = 0.1, 0.40  # m. But a corner of his does, and a chair's seat is above
SEES = 4.0  # m. Farther off, the lidar meets a leg too seldom
LINE = 0.06  # m. As near as this to the line of a wall, it's the end of that wall
PROUD = 0.03, FREE  # m that a leg stands out from a wall which runs on behind it
LONG = 2.1  # m. A bed that stands with its head at a wall reaches no farther
RIGHT = math.radians(6)  # from a right angle, at the corner of a table
ALIKE = 0.1  # m that the wall may be nearer to one of its legs than to the other
WIDEST = 12  # readings of a leg, as close as he comes to one
WALLS = 1.0  # m of that wall, at most, to go by
ROUND = math.ceil(2 * FREE / STEP)  # half squares: how far from a leg its wall may be
FLAT = 0.012  # m that the readings of that wall may be off its line
SQUARE = math.radians(25)  # from straight out of the wall, for the edge of a table
HOLES = 3  # readings of 500, with nothing known between two of them
STEADY = 3  # turns of the lidar that a leg has to be there for, or be gone for
BACK_AGAIN = 60.0  # s. A leg that he lost sight of for no longer is the same one

type Point = tuple[float, float]
type Edge = tuple[Point, Point, float]  # from, to, and since when both legs are there


@dataclass
class _Leg:
    x: float
    y: float
    there: int = 1
    gone: int = 0
    wall: float | None = None  # which way it runs, if that's where it stands
    since: float = -math.inf  # when he first saw it
    last: float = -math.inf


class Furniture:
    def __init__(self, plan: Plan) -> None:
        self._plan = plan
        self._legs: list[_Leg] = []
        self._lost: list[_Leg] = []  # lately
        self._clear: list[Point] = []  # no leg stands there: he has seen past it

    def begin(self) -> None:
        """A new trip."""
        self._clear = []

    def sees(self, scan: Scan, p: Place) -> bool:
        """One more turn of the lidar. Has a leg gone?"""
        self._lost = [g for g in self._lost if scan.at - g.last < BACK_AGAIN]
        for leg in self._legs:
            behind = FREE if leg.wall is None else PROUD[0]
            if _past(scan, p, leg.x, leg.y, behind):
                leg.gone += 1
        found = [(x, y, None) for x, y in _thin(scan, p) if not self._plan.solid(x, y)]
        at_walls = [
            (x, y, wall if self._mapped(x, y, wall) else None)
            for x, y, wall in _at_walls(scan, p)
        ]
        for x, y, wall in [*found, *at_walls]:
            for leg in self._legs:
                if math.hypot(leg.x - x, leg.y - y) < THIN:
                    leg.wall = leg.wall if wall is None else wall
                    leg.x += 0.3 * (x - leg.x)
                    leg.y += 0.3 * (y - leg.y)
                    leg.there, leg.gone, leg.last = leg.there + 1, 0, scan.at
                    break
            else:
                since = min(
                    (
                        g.since
                        for g in self._lost
                        if math.dist((g.x, g.y), (x, y)) < THIN
                    ),
                    default=scan.at,
                )
                self._legs.append(_Leg(x, y, wall=wall, since=since, last=scan.at))
        self._lost += [g for g in self._legs if g.gone >= STEADY]
        if any(g.gone >= STEADY for g in self._legs):
            self._legs = [g for g in self._legs if g.gone < STEADY]
            return True
        return False

    def _mapped(self, x: float, y: float, wall: float) -> bool:
        """Is what it stands in front of a wall on the map? A box that somebody left
        beside a table looks like one too, and says nothing about the table."""
        out = -math.sin(wall), math.cos(wall)
        far = [i * STEP / 2 for i in range(-ROUND, ROUND + 1)]
        return any(self._plan.solid(x + out[0] * f, y + out[1] * f) for f in far)

    def near(self, x: float, y: float, far: float) -> tuple[Point, ...]:
        legs = ((g.x, g.y) for g in self._legs)
        return tuple(at for at in legs if math.dist(at, (x, y)) < far)

    def stands(self, x: float, y: float) -> bool:
        return any(math.dist((g.x, g.y), (x, y)) < FREE for g in self._legs)

    def edges(self, scan: Scan, p: Place) -> tuple[list[Edge], list[Edge]]:
        """Where one may run: those of chairs, which he never fits through, and those of
        tables and beds."""
        chairs, tables = ([_edge(*g) for g in self._pairs(far)] for far in (SEAT, LEGS))
        for edge in [*self._to_walls(p), *self._to_fourth(scan, p)]:
            (chairs if math.dist(*edge[:2]) <= SEAT[1] else tables).append(edge)
        return chairs, tables

    def _pairs(self, apart: tuple[float, float]) -> Iterator[tuple[_Leg, _Leg]]:
        legs = [g for g in self._legs if g.there >= STEADY]
        for i, a in enumerate(legs):
            for b in legs[i + 1 :]:
                far = math.hypot(a.x - b.x, a.y - b.y)
                if not apart[0] < far <= apart[1]:
                    continue
                if not self._wall(a, b, far):
                    yield a, b

    def _to_fourth(self, scan: Scan, p: Place) -> Iterator[Edge]:
        """Three legs at a right angle, and where a fourth would be there's a wall in
        front, or right behind. It's a table until he has seen past that place."""
        beside: dict[int, list[_Leg]] = {}
        legs: dict[int, _Leg] = {}
        for a, b in self._pairs(LEGS):
            for g, o in (a, b), (b, a):
                legs[id(g)] = g
                beside.setdefault(id(g), []).append(o)
        for k, others in beside.items():
            a = legs[k]
            for b, c in combinations(others, 2):
                bx, by, cx, cy = b.x - a.x, b.y - a.y, c.x - a.x, c.y - a.y
                size = math.hypot(bx, by) * math.hypot(cx, cy)
                if abs(bx * cx + by * cy) > size * math.sin(RIGHT):
                    continue
                d = b.x + cx, b.y + cy
                if _in_it(p, (a.x, a.y), (bx, by), (cx, cy)):
                    continue
                if any(math.dist(d, (g.x, g.y)) < FREE for g in self._legs):
                    continue
                if any(math.dist(d, at) < THIN for at in self._clear):
                    continue
                if _past(scan, p, *d, FREE):
                    self._clear.append(d)
                    continue
                for g in b, c:
                    if not self._wall(g, _Leg(*d), math.dist(d, (g.x, g.y))):
                        yield (g.x, g.y), d, max(a.since, b.since, c.since)

    def _to_walls(self, p: Place) -> Iterator[Edge]:
        """From the free legs of a bed to the wall that its head stands at. No lidar
        tells a leg from the wall right behind it, and a headboard has none."""
        legs = [g for g in self._legs if g.there >= STEADY]
        pairs = [*self._pairs(SEAT), *self._pairs(LEGS)]
        for a, b in pairs:
            if a.wall is not None or b.wall is not None:
                continue
            far = math.hypot(b.x - a.x, b.y - a.y)
            x, y = (a.y - b.y) / far, (b.x - a.x) / far  # straight out from the two
            most = LONG if far > SEAT[1] else SEAT[1]  # a chair's no deeper than wide
            for out in (x, y), (-x, -y):
                walls = [
                    w
                    for g in (a, b)
                    if (w := self._far_to_wall(g, out, most)) is not None
                ]
                if len(walls) < 2 or abs(walls[0] - walls[1]) > ALIKE:
                    continue
                deep = out[0] * walls[0], out[1] * walls[0]
                if _in_it(p, (a.x, a.y), (b.x - a.x, b.y - a.y), deep):
                    continue
                others = [o for o in legs if o is not a and o is not b]
                ends, behind = (
                    [
                        [t for o in others if (t := _straight_out(g, o, way))]
                        for g in (a, b)
                    ]
                    for way in (out, (-out[0], -out[1]))
                )
                if all(min(e, default=LONG) < LONG for e in behind):
                    continue  # these two are the far side of a table that's all there
                # A leg that stands clear of the wall ends it: there's a table's other
                # side, and nothing of it reaches the wall.
                if any(
                    t < w - FREE for e, w in zip(ends, walls, strict=True) for t in e
                ):
                    continue
                for g, e, w in zip((a, b), ends, walls, strict=True):
                    if not e:
                        at = g.x + out[0] * w, g.y + out[1] * w
                        yield (g.x, g.y), at, max(a.since, b.since)

    def _far_to_wall(self, g: _Leg, out: Point, most: float) -> float | None:
        for i in range(math.ceil(SEAT[0] / STEP), math.floor(most / STEP) + 1):
            if self._plan.solid(g.x + out[0] * i * STEP, g.y + out[1] * i * STEP):
                return i * STEP
        return None

    def _wall(self, a: _Leg, b: _Leg, far: float) -> bool:
        """Is there a wall on the map between them? Then they're no one table's. A dot
        says nothing: some other table's leg may have stood there."""
        n = math.ceil(far / STEP)
        inside = [i / n for i in range(n + 1) if FREE < i / n * far < far - FREE]
        return any(
            self._plan.solid(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)
            for t in inside
        )


def _edge(a: _Leg, b: _Leg) -> Edge:
    return (a.x, a.y), (b.x, b.y), max(a.since, b.since)


def _thin(scan: Scan, p: Place) -> list[tuple[float, float]]:
    """Whatever is thin and stands clear on both sides, as the lidar sees it. A reading
    here and there may be missing."""
    n, step = len(scan.far), math.tau / len(scan.far)
    seen = [(i, r) for i, r in enumerate(scan.far) if r is not None]
    found: list[tuple[float, float]] = []
    x0, y0 = eye(p)

    def spot(i: float, r: float) -> tuple[float, float]:
        a = p.heading - math.pi + i * step
        return x0 + r * math.cos(a), y0 + r * math.sin(a)

    def wall_goes_on(at: tuple[float, float], k: int, way: int) -> bool:
        """The end of a wall, seen along it, looks thin too: the next reading may be
        much farther off. But then it's in line with the ones after it."""
        one, two = (seen[(k + way * j) % len(seen)] for j in (1, 2))
        if not seen[k][1] < one[1] < two[1]:
            return False  # a wall that he looks along only gets farther off
        a, b = spot(*one), spot(*two)
        long = math.dist(a, b)
        if not math.isfinite(long) or long == 0:
            return False
        across = (b[0] - a[0]) * (at[1] - a[1]) - (b[1] - a[1]) * (at[0] - a[0])
        return abs(across) / long < LINE

    k = 0
    while k < len(seen):
        first, r = seen[k]
        end = k
        while end + 1 < len(seen) and abs(seen[end + 1][1] - r) < THIN:
            end += 1
        last = seen[end][0]
        before, after, begin = seen[k - 1], seen[(end + 1) % len(seen)], k
        k = end + 1
        if (
            r < SEES
            and min(before[1], after[1]) > r + FREE
            and (first - before[0]) % n <= HOLES
            and (after[0] - last) % n <= HOLES
            and (last - first + 1) * step * r < THIN
        ):
            middle = (first + last) / 2
            at = spot(middle, r)
            if not wall_goes_on(at, begin, -1) and not wall_goes_on(at, end, 1):
                # That was its front. Seen from its other side, it would be twice as
                # far off as it's thick, and so would the edge above it.
                found.append(spot(middle, r + (last - first + 1) * step * r / 2))
    return found


def _at_walls(scan: Scan, p: Place) -> list[tuple[float, float, float]]:
    """Legs so close to a wall that they don't stand clear of it, and which way it runs.
    Something thin stands out from a line that goes straight on to both sides of it. A
    bed or a table mostly stands like that, and he has to know of its edges."""
    n = len(scan.far)
    some = [i for i, r in enumerate(scan.far) if r is not None and r < SEES]
    if len(some) < 12:
        return []
    beam = np.array(some)
    r = np.array([scan.far[i] for i in some], float)
    a, (x0, y0) = p.heading - math.pi + beam * math.tau / n, eye(p)
    at = np.column_stack([x0 + r * np.cos(a), y0 + r * np.sin(a)])
    found: list[tuple[float, float, float]] = []
    taken = np.zeros(len(at), bool)
    for wide in range(1, WIDEST + 1):
        # The wall, twice to each side of it: b2 b1 [wide readings] e1 e2.
        ends = [np.roll(at, -k, 0) for k in (0, 2, 2 + wide + 1, 2 + wide + 3)]
        b2, b1, e1, e2 = ends
        along = e2 - b2
        long = np.hypot(*along.T)
        with np.errstate(divide="ignore", invalid="ignore"):
            along = along / long[:, None]
        out = np.column_stack([-along[:, 1], along[:, 0]])
        out *= np.sign(((np.array([x0, y0]) - b2) * out).sum(1))[:, None]
        flat = (long < WALLS) & (np.abs(((b1 - b2) * out).sum(1)) < FLAT)
        flat &= np.abs(((e1 - b2) * out).sum(1)) < FLAT
        flat = np.flatnonzero(flat)
        these = (flat[:, None] + 3 + np.arange(wide)) % len(at)
        off = at[these] - b2[flat][:, None]
        stand = (off * out[flat][:, None]).sum(2)
        sides = (off * along[flat][:, None]).sum(2)
        thin = (stand > PROUD[0]).all(1) & (stand < PROUD[1]).all(1)
        thin &= np.ptp(sides, axis=1) < THIN
        for i, leg in zip(flat[thin], these[thin], strict=True):
            if not taken[leg].any():
                taken[leg] = True
                x, y = at[leg].mean(0)
                runs = math.atan2(along[i][1], along[i][0])
                found.append((float(x), float(y), runs))
    return found


def _past(scan: Scan, p: Place, x: float, y: float, behind: float) -> bool:
    """Does the lidar see something that much farther off, just there?"""
    (x0, y0), n = eye(p), len(scan.far)
    d = math.hypot(x - x0, y - y0)
    i = round(beam_at(math.atan2(y - y0, x - x0) - p.heading, n))
    known = [r for j in (i - 1, i, i + 1) if (r := scan.far[j % n]) is not None]
    return d < SEES and bool(known) and min(known) > d + behind


def _in_it(p: Place, corner: Point, wide: Point, deep: Point) -> bool:
    """Is his middle where that table would be? Then there's none."""
    x, y = p.x - corner[0], p.y - corner[1]
    return all(
        0 < x * side[0] + y * side[1] < side[0] ** 2 + side[1] ** 2
        for side in (wide, deep)
    )


def _straight_out(g: _Leg, o: _Leg, out: Point) -> float | None:
    """How far, if it's about that way."""
    x, y = o.x - g.x, o.y - g.y
    ahead, beside = x * out[0] + y * out[1], y * out[0] - x * out[1]
    if ahead > SEAT[0] and abs(beside) < ahead * math.tan(SQUARE):
        return ahead
    return None
