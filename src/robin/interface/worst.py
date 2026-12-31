"""What may stand in his way that his lidar can't see. It looks at 186 mm above the
floor, and he's 450 mm tall. Between two thin legs there may be a table's top, a bed or
a seat. So **a way between two of them counts as shut until his depth sensors have
looked into it and found it open.** Whatever they see shuts a way too, and so does the
safety controller, when it won't go on.

What comes out is what the lidar saw, cut short at whatever is shut: `Worst.cut`.
Finding the way then goes round it, as round any wall. It's never what stops him.

**Nothing here lasts.** Furniture comes and goes, so after a while what was open is
doubted again, and so is what was shut, on the next trip. When there's no other way,
`dares` lets him drive up to what's only doubted, and look.

In m, on the map, as in way.py.
"""

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import combinations, pairwise

import numpy as np

from robin.body.shape import BUMPER, HALF_WIDTH, OUTLINE
from robin.body.wire import InFront
from robin.interface.way import Place, Plan, Scan, eye
from robin.safety_link import Place as Spot

CELL = 0.05  # m. What's known is known of each square this wide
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
ROUND = math.ceil(2 * FREE / CELL)  # half squares: how far from a leg its wall may be
FLAT = 0.012  # m that the readings of that wall may be off its line
SQUARE = math.radians(25)  # from straight out of the wall, for the edge of a table
HOLES = 3  # readings of 500, with nothing known between two of them
STEADY = 3  # turns of the lidar that a leg has to be there for, or be gone for
HALF = math.radians(5.5 / 2)  # of a depth sensor's column
TRUST = 1.5  # m. What a depth sensor sees farther off is too rough
SEEN, APART = 3, 0.1  # times that it has to see a thing there, and s between them
ROOM = 0.03  # m round his own outline. Whatever is nearer, he stands there already
OPENS = 10  # pictures running from each sensor, before a doubted place is open
LASTS = 600.0  # s that a place stays open. About an outing
HELD_UP = 0.75  # m. By a leg as near as that, whatever he saw there
BACK_AGAIN = 60.0  # s. A leg that he lost sight of for no longer is the same one
STARES = 45  # pictures of a doubted place, 3 s of them. Then he looks from farther off
BACK = 0.25  # m that he steps back for it. If it doesn't come open then, it's shut
STEPS = 6.0  # s that he may take, and until he may do so again
NARROW = 0.03  # m to each side of a column's middle that a thing in it counts for.
# Farther off a column is much wider, and a chair would be drawn twice as wide too
EDGE = 0.015  # m to each side of a point on a line of which he knows where it runs
# For the mind: m from his middle that are just ahead of him, and s that it stays so
JUST, LATELY = 0.7, 2.0
ACROSS = 0.15  # m from the middle of his way to something that he'd drive through
SAME, CLOSER = 0.10, 0.05  # m. The lidar saw it too, and knows better where it is
NEAR = 0.75  # m from his middle. What's doubted here is shut, even if he dares. But if
# he isn't facing it he may turn to it and look, as long as he'd clear it while he turns
TURNING = max(math.hypot(*x) for x in ((BUMPER, HALF_WIDTH), *OUTLINE)) / 1000
BLIND = 0.41  # m. Nearer, the upper sensor sees nothing, so nothing can come open
THROUGH = 0.3  # m of a line between two legs, all of it open, in one piece
WIDE = 2 * HALF_WIDTH / 1000  # m. Through less than that he never fits
OVER = 0.04  # m that a chair's seat may stick out past the middle of its legs (guess)
LEFT = 0.10  # m from him, or ROS 2 would think that he's in it, and give up
BRIM = 0.20  # m that a table's top may, wherever nobody has looked (guess)
STANDS = 0.021  # m that he still has left then. A hair more than MARGIN in sides.py,
# or he couldn't go along it
INTO = 0.015, 3.0  # m and s. A line from leg to leg that's so far inside him for so
# long is no table's edge. For a moment his reckoning may be out by as much
CLOSE = 1.0  # m from his middle. His sides are told of whatever is nearer
HOLDS = 0.45  # m ahead of his bumper that the safety controller remembers things for
STOOD = 0.05, 0.1  # m and radians. If he moved less, it's still the same thing
REFUSED = 0.8  # s that he's held in front of something before it counts
FACING = math.radians(20)
TOOK = 0.03  # s that a picture is older than its time (guess)

type Cell = tuple[int, int]
type Point = tuple[float, float]
type Edge = tuple[Point, Point, float]  # from, to, and since when both legs are there


_FAR = math.ceil(BRIM / CELL)
ROUND_IT = [
    (i, j)
    for i in range(-_FAR, _FAR + 1)
    for j in range(-_FAR, _FAR + 1)
    if 0 < math.hypot(i, j) * CELL <= BRIM + 1e-9
]


class Is(Enum):
    SHUT = "something was seen there"
    OPEN = "somebody looked, and it's open"
    DOUBTED = "nobody knows"


@dataclass
class _Known:
    """Of one square. When, and how many pictures."""

    shut: float = -math.inf  # nothing on the same trip overturns this
    opened: float = -math.inf
    refused: float = -math.inf  # once. He may look again
    things: int = 0
    thing: float = -math.inf  # the last that counted
    up: int = 0  # looks since anything was seen there, from each sensor
    down: int = 0
    stared: int = 0
    again: float = -math.inf  # when he stepped back to look once more
    line: tuple[Point, ...] = ()  # where exactly it was seen
    legs: tuple[Point, ...] = ()  # that stood close by then


@dataclass
class _Leg:
    x: float
    y: float
    there: int = 1
    gone: int = 0
    wall: float | None = None  # which way it runs, if that's where it stands
    since: float = -math.inf  # when he first saw it
    last: float = -math.inf


class Worst:
    def __init__(self, plan: Plan | None = None) -> None:
        self._plan = plan or Plan([])
        self.dares = False
        self.close = False  # may the finder's way lead where a table's top may be?
        self._since = 0.0  # what was shut before that is only doubted
        self._known: dict[Cell, _Known] = {}
        # Two legs, as of the last turn of the lidar: where exactly that line runs.
        self._between: dict[Cell, list[Point]] = {}
        self._came: dict[Cell, float] = {}  # since when those legs are there
        self._closed: set[Cell] = set()  # of a line of which he has seen the rest
        self._clear: list[Point] = []  # no leg stands there: he has seen past it
        self._seats: list[Point] = []  # between legs that he never fits through
        self._into: dict[Cell, float] = {}  # since when he stands on such a line
        self._edges: list[Edge] = []  # of a table, unless he has looked through there
        self._legs: list[_Leg] = []
        self._lost: list[_Leg] = []  # lately
        self._scan: tuple[Scan, Place] | None = None
        self._held: float | None = None  # since when
        self._from: Place | None = None  # where he began to step back
        self._way = -1  # forwards, if it's 1
        self._stepped = -math.inf  # when he last had
        self.learnt = 0  # times that something came open or was found shut
        self._counted = False
        self._blocked: Place | None = None  # where something was just ahead of him

    def begin(self, at: float) -> None:
        """A new trip. It has to look again at whatever was shut on the last."""
        self.close = False
        self.dares, self._since, self._from = False, at, None
        self._clear = []
        for k in self._known.values():
            k.stared = 0
        self._forget()

    # ---- what he senses ----

    def looks(self, seen: InFront, p: Place) -> None:
        """`p` is where he was when the picture was taken."""
        hit: dict[Cell, list[Point]] = {}
        for column in seen.columns:
            if t := column.thing:
                hit.update(self._thing(p, t.ahead / 1000, t.left / 1000))
        for cell, line in hit.items():
            self._hit(self._at(cell), p.at, line)
            self._at(cell).legs = self._close_by(*line[0])
        c, s = math.cos(p.heading), math.sin(p.heading)
        brim, shut = self._brim(p), self._all()
        for cell in {*self._between, *self._known, *brim}:
            x, y = cell[0] * CELL - p.x, cell[1] * CELL - p.y
            ahead, left = x * c + y * s, y * c - x * s
            if cell in hit or not 0 < ahead < 1.1:
                continue
            if any(o.open and within(*o.open, ahead, left) for o in seen.columns):
                self._open(cell, p.at, seen.upper, cell in brim)
            elif cell not in shut:  # one look at somebody's leg is no reason to stare
                pass
            elif seen.upper and BLIND < math.hypot(ahead, left) < NEAR:
                self._stare(cell, p, math.atan2(left, ahead))

    def held(self, held: bool, clear: float, p: Place) -> None:
        """Is he asked to go on, and doesn't, for something `clear` m ahead of his
        bumper? What he remembers there may be out of sight by now."""
        self._taken_away(clear, p)
        if not held or clear >= HOLDS:
            # Farther off it holds him at nothing: what it remembers is beside him then,
            # and it doesn't say where. ROS 2 backs off, and then it's gone.
            self._held, self._counted = None, False
            return
        self._held = p.at if self._held is None else self._held
        if self._counted or p.at - self._held < REFUSED:
            return
        self._counted = True
        ahead, side = BUMPER / 1000 + clear, HALF_WIDTH / 1000
        n = math.ceil(2 * side / CELL)
        for i in range(n + 1):
            left = side * (2 * i / n - 1)
            if self._lidar_has(p, ahead, left, CLOSER):
                continue
            k = self._at(_there(p, ahead, left))
            if k.refused >= self._since:
                k.shut = p.at
            k.refused, k.opened, k.up, k.down = p.at, -math.inf, 0, 0
            k.legs = self._close_by(*_to(p.x, p.y, p.heading, ahead, left))

    def _taken_away(self, clear: float, p: Place) -> None:
        """The safety controller remembers what's just ahead until it sees past that. If
        there was something, and from the same spot there's nothing now, it's gone. That
        there's nothing proves little by itself: it may never have seen the thing."""
        if clear < HOLDS:
            self._blocked = p
            return
        was, self._blocked = self._blocked, None
        if was is None or math.hypot(p.x - was.x, p.y - was.y) > STOOD[0]:
            return
        if abs(math.remainder(p.heading - was.heading, math.tau)) > STOOD[1]:
            return
        c, s = math.cos(p.heading), math.sin(p.heading)
        for cell in self._all() - self._between.keys():
            x, y = cell[0] * CELL - p.x, cell[1] * CELL - p.y
            ahead, left = x * c + y * s - BUMPER / 1000, y * c - x * s
            near = -CELL < ahead < HOLDS and abs(left) < HALF_WIDTH / 1000 + CELL
            if near and self._is(cell, p.at) is Is.DOUBTED:
                self._at(cell).opened = p.at
                self.learnt += 1

    def cut(self, scan: Scan, p: Place) -> Scan:
        """What the lidar saw from there, but no farther than whatever is shut."""
        self._scan = scan, p
        self._look_for_legs(scan, p)
        self._between, self._came, self._closed, self._edges = {}, {}, set(), []
        seats, edges = ([_edge(*g) for g in self._pairs(far)] for far in (SEAT, LEGS))
        for edge in [*self._to_walls(p), *self._to_fourth(scan, p)]:
            (seats if math.dist(*edge[:2]) <= SEAT[1] else edges).append(edge)
        self._seats = [
            at
            for a, b, _ in seats
            for part in _line(a, b).values()
            for at in _with_top(part)
        ]
        lines = [(_line(a, b), since) for a, b, since in edges]
        for line, since in lines:
            for c in line:
                self._came[c] = max(since, self._came.get(c, since))
        self._closed = self._gaps([(a, b) for a, b, _ in edges], p)
        self._into = {
            c: self._into.get(c, scan.at)
            for line, _ in lines
            for c, points in line.items()
            if any(under(p, *at, -INTO[0]) for at in points)
        }
        stands = {c for c, since in self._into.items() if scan.at - since > INTO[1]}
        for edge, (line, _) in zip(edges, lines, strict=True):
            if any(_astride(p, c) or c in stands for c in line):
                # So no table's edge goes from the one leg to the other.
                for c in line:
                    if self._is(c, p.at) is Is.DOUBTED:
                        self._at(c).opened = p.at
            through = self._seen_through(line, p.at)
            for c, at in line.items():
                if not through or c in self._closed:
                    self._between[c] = at
            if not through or not self._closed.isdisjoint(line):
                self._edges.append(edge)
        far, (x0, y0), n = list(scan.far), eye(p), len(scan.far)

        def ends(x: float, y: float, wide: float) -> None:
            d = math.hypot(x - x0, y - y0)
            if d < CELL:
                return
            half = math.atan2(wide, d) / math.tau * n
            middle = _beam(math.atan2(y - y0, x - x0) - p.heading, n)
            for i in range(math.ceil(middle - half), math.floor(middle + half) + 1):
                was = far[i % n]
                if was is None or d < was:
                    far[i % n] = d

        shut = [*self._shut(p)]
        for c in shut:
            line = self._between.get(c) or self._at(c).line
            wide = EDGE if line else 0.6 * CELL
            for at in line or ((c[0] * CELL, c[1] * CELL),):
                ends(*at, wide)
        if not self.close:
            for at, foot in self._tops(p):
                if foot in shut and not under(p, *at, LEFT):
                    ends(*at, CELL / 2)
        return Scan(scan.at, tuple(far))

    def _tops(self, p: Place) -> Iterator[tuple[Point, Cell]]:
        """Wherever the top of a table may stick out to, unless he has seen there. And
        the square between its legs that it sticks out from."""
        for a, b, _ in self._edges:
            for at, foot in _top(p, a, b):
                e = _cell(*foot)
                if e in self._between and self._is(e, p.at) is not Is.OPEN:
                    if self._is(_cell(*at), p.at) is not Is.OPEN:
                        yield at, e
        shut = self._all()
        for foot, round_it in self._goes_on(p).items():
            for c in round_it - shut:
                if self._is(c, p.at) is not Is.OPEN:
                    for at in _four(c[0] * CELL, c[1] * CELL):
                        if not under(p, *at, STANDS):
                            yield at, foot

    def _gaps(self, edges: Iterable[tuple[Point, Point]], p: Place) -> set[Cell]:
        """His depth sensors may miss a thin top in many pictures, and take that part of
        it for open. So where he has seen something on the line from leg to leg, a gap
        beside it that he doesn't fit through isn't one."""
        shut = [k for k in self._known.values() if k.shut >= self._since]
        seen = [at for k in shut for at in k.line]
        found: set[Cell] = set()
        for a, b in edges:
            far, line = math.dist(a, b), _line(a, b)
            if any(_astride(p, c) for c in line):
                continue
            dx, dy = (b[0] - a[0]) / far, (b[1] - a[1]) / far

            def along(x: float, y: float, a: Point = a, d: Point = (dx, dy)) -> Point:
                x, y = x - a[0], y - a[1]
                return x * d[0] + y * d[1], abs(y * d[0] - x * d[1])

            on_it = [t for t, off in (along(*at) for at in seen) if off < SAME]
            on_it = [t for t in on_it if 0 < t < far]
            if not on_it:
                continue
            gaps = [
                (s, t) for s, t in pairwise(sorted([0.0, *on_it, far])) if t - s < WIDE
            ]
            for c, points in line.items():
                ts = [along(*at)[0] for at in points]
                if any(s <= t <= u for t in ts for s, u in gaps):
                    found.add(c)
        return found

    def _seen_through(self, line: Iterable[Cell], now: float) -> bool:
        """Has he looked through it in the middle? A table's edge goes the whole way
        from leg to leg, so then there's none, though he never saw the ends of it."""
        run = 0
        for c in line:
            run = run + 1 if self._is(c, now) is Is.OPEN else 0
            if run * CELL >= THROUGH:
                return True
        return False

    def beside(self, p: Place) -> list[Point]:
        """Whatever isn't known to be open close by, as he stands: m ahead and to his
        left. For his sides, which mayn't touch even what `cut` leaves out because he's
        so near it, or dares."""
        c, s = math.cos(p.heading), math.sin(p.heading)
        found: list[Point] = []
        for cell in self._all():
            x, y = cell[0] * CELL, cell[1] * CELL
            if math.hypot(x - p.x, y - p.y) > CLOSE or _astride(p, cell):
                continue
            if self._is(cell, p.at) is Is.OPEN:
                continue
            between, seen = self._between.get(cell, ()), self._at(cell).line
            for at in [*between, *seen] or _four(x, y):
                if under(p, *at, -ROOM):
                    continue
                dx, dy = at[0] - p.x, at[1] - p.y
                found.append((dx * c + dy * s, dy * c - dx * s))
        for (x, y), _ in self._tops(p):
            if math.hypot(dx := x - p.x, dy := y - p.y) < CLOSE:
                found.append((dx * c + dy * s, dy * c - dx * s))
        for x, y in self._seats:
            dx, dy = x - p.x, y - p.y
            if math.hypot(dx, dy) < CLOSE and not under(p, x, y, -ROOM):
                found.append((dx * c + dy * s, dy * c - dx * s))
        return found

    def _goes_on(self, p: Place) -> dict[Cell, set[Cell]]:
        """Round each part of a top that he has seen, and that no two legs hold up: a
        table on one leg. He has seen some of its edge, and nothing says how long it
        is."""
        near = {
            c
            for c in self._all() - self._between.keys()
            if self._known[c].line
            and math.hypot(c[0] * CELL - p.x, c[1] * CELL - p.y) < CLOSE + BRIM
        }
        if not near:
            return {}
        held_up = {(x + i, y + j) for x, y in self._between for i, j in ROUND_IT}
        held_up |= {
            (x + i, y + j)
            for x, y in {_cell(*at) for at in self._seats}
            for i in range(-2, 3)
            for j in range(-2, 3)
        }
        done: set[Cell] = set()
        found: dict[Cell, set[Cell]] = {}
        for x, y in sorted(near - held_up):
            found[x, y] = {(x + i, y + j) for i, j in ROUND_IT} - done
            done |= found[x, y]
        return found

    def _brim(self, p: Place) -> set[Cell]:
        """Where the top of a table may be, past its legs. If he sees that it isn't,
        his sides may go there."""
        near = (
            (x, y)
            for x, y in self._between
            if math.hypot(x * CELL - p.x, y * CELL - p.y) < CLOSE + BRIM
            and self._is((x, y), p.at) is not Is.OPEN
        )
        brim = {(x + i, y + j) for x, y in near for i, j in ROUND_IT}
        for round_it in self._goes_on(p).values():
            brim |= round_it - self._all()
        return brim - {*self._between}

    # ---- what's known ----

    def low(self, p: Place) -> bool:
        """Do his depth sensors see something just ahead that his lidar doesn't?"""
        c, s = math.cos(p.heading), math.sin(p.heading)
        for cell, k in self._known.items():
            x, y = cell[0] * CELL - p.x, cell[1] * CELL - p.y
            ahead, left = x * c + y * s, y * c - x * s
            if 0 < ahead < JUST and abs(left) < HALF_WIDTH / 1000:
                if p.at - k.thing < LATELY:
                    return True
        return False

    def tall(self, p: Place) -> bool:
        """Does his lidar?"""
        if self._scan is None:
            return False
        (scan, then), side = self._scan, HALF_WIDTH / 1000
        c, s = math.cos(p.heading), math.sin(p.heading)
        (x0, y0), n = eye(then), len(scan.far)
        for i, d in enumerate(scan.far):
            if d is None:
                continue
            a = then.heading - math.pi + i * math.tau / n
            x, y = x0 + d * math.cos(a) - p.x, y0 + d * math.sin(a) - p.y
            if 0 < x * c + y * s < JUST and abs(y * c - x * s) < side:
                return True
        return False

    def doubted(self, way: Sequence[Point], now: float) -> bool:
        """Does it lead through anywhere that he doesn't know to be open?"""
        doubted = [c for c in self._all() if self._is(c, now) is Is.DOUBTED]
        return any(
            math.dist(at, (x * CELL, y * CELL)) < ACROSS
            for x, y in doubted
            for at in way
        )

    @property
    def doubts(self) -> bool:
        """Is anything shut only because nobody knows? Then he could go and look."""
        if self._scan is None:
            return False
        now = self._scan[1].at
        return any(self._is(c, now) is Is.DOUBTED for c in self._all())

    def to_look(self, p: Place) -> float | None:
        """How far he'd have to turn to look at something doubtful close by, in radians.
        The one that's nearest to where he's looking. None: there's nothing."""
        found: list[float] = []
        for c in self._all():
            x, y = c[0] * CELL - p.x, c[1] * CELL - p.y
            if BLIND < math.hypot(x, y) < NEAR and self._is(c, p.at) is Is.DOUBTED:
                off = math.remainder(math.atan2(y, x) - p.heading, math.tau)
                found.append(off)
        return min(found, key=abs, default=None)

    def steps_back(self, p: Place) -> int:
        """Should he, to look at something from farther off? -1: back. 1: forwards, from
        what's behind him. 0: no."""
        rested = p.at - self._stepped > STEPS
        if self._from is None and rested and (near := self._too_near(p)):
            self._from, self._way = p, -1 if near > 0 else 1
        was = self._from
        if was is None:
            return 0
        if math.hypot(p.x - was.x, p.y - was.y) > BACK or p.at - was.at > STEPS:
            self._from, self._stepped = None, p.at
            return 0
        return self._way

    def _too_near(self, p: Place) -> float | None:
        """How far ahead something doubtful is that's too close to be looked at. It may
        have been there on an earlier trip, and he'd be shut in by it."""
        c, s = math.cos(p.heading), math.sin(p.heading)
        found: list[tuple[float, float]] = []
        for cell in self._all():
            x, y = cell[0] * CELL - p.x, cell[1] * CELL - p.y
            if (d := math.hypot(x, y)) > BLIND or under(p, x + p.x, y + p.y):
                continue
            if self._is(cell, p.at) is Is.DOUBTED:
                found.append((d, x * c + y * s))
        return min(found)[1] if found else None

    def _all(self) -> set[Cell]:
        """Whatever may be shut."""
        return {
            *self._between,
            *(c for c, k in self._known.items() if max(k.shut, k.refused) > k.opened),
        }

    def _is(self, c: Cell, now: float) -> Is:
        k = self._known.get(c) or _Known()
        if c in self._closed:
            return Is.SHUT
        if k.shut >= self._since or k.refused >= self._since and k.opened < k.refused:
            return Is.SHUT
        # Somebody may have put a table where it was open. What he saw before its legs
        # were there says nothing.
        newer = k.opened > max(k.shut, k.refused, self._came.get(c, -math.inf))
        return Is.OPEN if newer and now - k.opened < LASTS else Is.DOUBTED

    def _shut(self, p: Place) -> Iterator[Cell]:
        for c in self._all():
            x, y = c[0] * CELL, c[1] * CELL
            if under(p, x, y):
                if _astride(p, c) and self._is(c, p.at) is Is.DOUBTED:
                    self._at(c).opened = p.at  # and he came through
                continue
            off = math.atan2(y - p.y, x - p.x) - p.heading
            facing = abs(math.remainder(off, math.tau)) < FACING
            d = math.hypot(x - p.x, y - p.y)
            what = self._is(c, p.at)
            daring = self.dares and d > (NEAR if facing else TURNING + ROOM)
            if what is Is.SHUT or what is Is.DOUBTED and not daring:
                yield c

    def _at(self, c: Cell) -> _Known:
        return self._known.setdefault(c, _Known())

    def _thing(self, p: Place, ahead: float, left: float) -> dict[Cell, list[Point]]:
        """Where something is that only the depth sensors know of."""
        far = math.hypot(ahead, left)
        if far > TRUST or self._lidar_has(p, ahead, left, SAME):
            return {}
        wide = min(NARROW, far * math.tan(HALF))
        at = math.atan2(left, ahead)
        a, b = (_to(p.x, p.y, p.heading + at, far, w) for w in (-wide, wide))
        return _line(a, b)

    def _hit(self, k: _Known, at: float, line: Sequence[Point]) -> None:
        k.line = tuple(line)
        k.up = k.down = 0
        if at - k.thing >= APART:
            k.things, k.thing = k.things + 1 if k.thing >= self._since else 1, at
        if k.things >= SEEN:
            k.shut = at

    def _open(self, c: Cell, at: float, upper: bool, brim: bool) -> None:
        k = self._at(c)
        k.up += upper
        k.down += not upper
        if k.up >= OPENS and k.down >= OPENS and k.shut < self._since:
            if not brim and c not in self._closed:  # no way was ever shut by a brim
                self.learnt += self._is(c, at) is not Is.OPEN
            k.opened, k.stared = at, 0

    def _stare(self, c: Cell, p: Place, off: float) -> None:
        """He looks right at something doubted, and it doesn't come open. From so near a
        table's top may be out of his view above. Or somebody has taken it away, and the
        safety controller can't tell from there, so it still remembers it. So he has to
        look from farther off as well."""
        if abs(off) < FACING and self._is(c, p.at) is Is.DOUBTED:
            k = self._at(c)
            k.stared += 1
            if k.stared >= STARES:
                k.stared = 0
                if k.again >= self._since:
                    k.shut = p.at
                    self.learnt += 1
                else:
                    k.again, self._from, self._way = p.at, p, -1

    def _lidar_has(self, p: Place, ahead: float, left: float, near: float) -> bool:
        """Does it see that too, or something in front of it?"""
        if self._scan is None:
            return False
        (scan, then), (x, y) = self._scan, _to(p.x, p.y, p.heading, ahead, left)
        x0, y0 = eye(then)
        d, n = math.hypot(x - x0, y - y0), len(scan.far)
        middle = round(_beam(math.atan2(y - y0, x - x0) - then.heading, n))
        reach = round(HALF / math.tau * n)
        seen = (scan.far[i % n] for i in range(middle - reach, middle + reach + 1))
        return any(r is not None and r < d + near for r in seen)

    # ---- legs ----

    def _look_for_legs(self, scan: Scan, p: Place) -> None:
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
            self._forget()

    def _mapped(self, x: float, y: float, wall: float) -> bool:
        """Is what it stands in front of a wall on the map? A box that somebody left
        beside a table looks like one too, and says nothing about the table."""
        out = -math.sin(wall), math.cos(wall)
        far = [i * CELL / 2 for i in range(-ROUND, ROUND + 1)]
        return any(self._plan.solid(x + out[0] * f, y + out[1] * f) for f in far)

    def _close_by(self, x: float, y: float) -> tuple[Point, ...]:
        legs = ((g.x, g.y) for g in self._legs)
        return tuple(at for at in legs if math.dist(at, (x, y)) < HELD_UP)

    def _forget(self) -> None:
        """A table's edge goes when its legs do. He may stand too near to where it was
        to look, and what he remembers from an earlier trip would hold him there."""
        for k in self._known.values():
            if not k.legs or max(k.shut, k.refused) >= self._since:
                continue
            if not any(self._stands(*at) for at in k.legs):
                k.shut = k.refused = -math.inf
                k.line = k.legs = ()

    def _stands(self, x: float, y: float) -> bool:
        return any(math.dist((g.x, g.y), (x, y)) < FREE for g in self._legs)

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
        for i in range(math.ceil(SEAT[0] / CELL), math.floor(most / CELL) + 1):
            if self._plan.solid(g.x + out[0] * i * CELL, g.y + out[1] * i * CELL):
                return i * CELL
        return None

    def _wall(self, a: _Leg, b: _Leg, far: float) -> bool:
        """Is there a wall on the map between them? Then they're no one table's. A dot
        says nothing: some other table's leg may have stood there."""
        n = math.ceil(far / CELL)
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
    i = round(_beam(math.atan2(y - y0, x - x0) - p.heading, n))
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


def _to(
    x: float, y: float, towards: float, far: float, left: float
) -> tuple[float, float]:
    c, s = math.cos(towards), math.sin(towards)
    return x + far * c - left * s, y + far * s + left * c


def _cell(x: float, y: float) -> Cell:
    return round(x / CELL), round(y / CELL)


def _four(x: float, y: float) -> list[Point]:
    """In a square of which no more is known. A corner of his would fit between the
    middles of two."""
    return [(x + i * CELL / 4, y + j * CELL / 4) for i in (-1, 1) for j in (-1, 1)]


def _with_top(line: Iterable[Point]) -> Iterator[Point]:
    """A chair's seat sticks out past its legs, on every side, and he can't see by how
    much."""
    for x, y in line:
        for i in (-OVER, 0, OVER):
            for j in (-OVER, 0, OVER):
                yield x + i, y + j


def _top(p: Place, a: Point, b: Point) -> Iterator[tuple[Point, Point]]:
    """Where a table's top may be, on his side of two of its legs. His lidar can't see
    it, and his depth sensors only look ahead. But its edge is straight, and where he
    stands there's no top. So it sticks out no farther than that anywhere. With each
    point comes the one between the legs that it sticks out from."""
    far = math.dist(a, b)
    dx, dy = (b[0] - a[0]) / far, (b[1] - a[1]) / far
    c, s = math.cos(p.heading), math.sin(p.heading)
    corners = [(BUMPER, w) for w in (-HALF_WIDTH, HALF_WIDTH)]
    corners += [(-back, i * side) for back, side in OUTLINE for i in (-1, 1)]
    along, off = list[float](), list[float]()
    for ahead, left in corners:
        x = p.x + (ahead * c - left * s) / 1000 - a[0]
        y = p.y + (ahead * s + left * c) / 1000 - a[1]
        along.append(x * dx + y * dy)
        off.append(y * dx - x * dy)
    side = 1 if sum(off) > 0 else -1
    beside = min(side * o for o in off)
    beyond = max(min(t - far for t in along), min(-t for t in along))
    out = end = BRIM
    if beside >= beyond:
        out = min(BRIM, beside - STANDS)
    else:
        end = min(BRIM, beyond - STANDS)
    if out <= 0 or end <= 0:
        return
    n, m = (math.ceil(2 * x / CELL) for x in (far + 2 * end, out))
    for i in range(n + 1):
        t = (far + 2 * end) * i / n - end
        on = min(far, max(0.0, t))
        foot = a[0] + on * dx, a[1] + on * dy
        for j in range(1, m + 1):
            o = side * out * j / m
            yield (a[0] + t * dx - o * dy, a[1] + t * dy + o * dx), foot


def _line(a: Point, b: Point) -> dict[Cell, list[Point]]:
    """The squares from the one to the other, and where in each it runs."""
    n = max(1, math.ceil(math.dist(a, b) / (CELL / 2)))
    dx, dy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    found: dict[Cell, list[Point]] = {}
    for i in range(n + 1):
        at = a[0] + dx * i, a[1] + dy * i
        found.setdefault(_cell(*at), []).append(at)
    return found


def under(p: Place, x: float, y: float, room: float = ROOM) -> bool:
    """Is that where he stands? Then it's open, or he'd be shut in by it."""
    c, s = math.cos(p.heading), math.sin(p.heading)
    ahead = (x - p.x) * c + (y - p.y) * s
    left = abs((y - p.y) * c - (x - p.x) * s)
    return ahead < BUMPER / 1000 + room and any(
        -ahead < back / 1000 + room and left < side / 1000 + room
        for back, side in OUTLINE
    )


def _astride(p: Place, c: Cell) -> bool:
    """Is it well within him? Then his bumper has been past it, and met nothing. What's
    only close beside him he may just be driving along."""
    return under(p, c[0] * CELL, c[1] * CELL, -CELL)


def _there(p: Place, ahead: float, left: float) -> Cell:
    return _cell(*_to(p.x, p.y, p.heading, ahead, left))


def within(a: Spot, b: Spot, ahead: float, left: float) -> bool:
    """Is that in the column whose middle goes from the one to the other?"""
    x, y = ahead - a.ahead / 1000, left - a.left / 1000
    dx, dy = (b.ahead - a.ahead) / 1000, (b.left - a.left) / 1000
    if (long := math.hypot(dx, dy)) == 0:
        return False
    along, beside = (x * dx + y * dy) / long, (y * dx - x * dy) / long
    wide = math.hypot(ahead, left) * math.tan(HALF) + CELL / 4
    return 0 <= along <= long and abs(beside) <= wide


def _beam(angle: float, n: int) -> float:
    return (math.remainder(angle, math.tau) + math.pi) / math.tau * n
