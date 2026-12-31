"""An invented home, all on one floor, for trying whether he can find his way: a hall
with four rooms off it. Nobody lives in it. Never put a real one here: it's public."""

import math
import random
from collections import deque

from room import Leg, Piece, Room, Step, Wall, box, table

THICK = 100  # mm. An inside wall. Without it, one seen along its end is invisible
DOOR = 780  # mm, between the frames. Ordinary for an inside door


def across(
    y: float, x1: float, x2: float, *doors: float, wide: float = DOOR
) -> list[Piece]:
    """A wall along x, with a door around each of these."""
    at, found = x1, list[Piece]()
    for door in doors:
        found.append(Wall(at, y, door - wide / 2, y))
        at = door + wide / 2
    return [*found, Wall(at, y, x2, y)]


def between(y: float, y2: float, *doors: float, wide: float) -> list[Piece]:
    """The hall's wall, as thick as a real one, with the sides of each door."""
    ends = [door + side * wide / 2 for door in doors for side in (-1, 1)]
    return [
        *across(y, -1000, 8000, *doors, wide=wide),
        *across(y2, -1000, 8000, *doors, wide=wide),
        *(piece for x in ends for piece in along(x, y, y2)),
    ]


def along(x: float, y1: float, y2: float) -> list[Piece]:
    return [Wall(x, y1, x, y2)]


def chair(x: float, y: float) -> list[Piece]:
    """Only its legs are where the lidar looks."""
    return [
        *(Leg(x + i * 190, y + j * 190, 18, 0, 450) for i in (-1, 1) for j in (-1, 1)),
        *box(x, y, 420, 420, 450, 480),
    ]


def on_legs(
    x: float,
    y: float,
    wide: float,
    deep: float,
    bottom: float,
    top: float,
    out: float = 20,
) -> list[Piece]:
    """The lidar looks under it, and he doesn't fit: a low table, or a bed. `out`: how
    far it sticks out past the middle of its legs."""
    half, side = wide / 2 - out, deep / 2 - out
    legs = [
        Leg(x + i * half, y + j * side, 20, 0, bottom) for i in (-1, 1) for j in (-1, 1)
    ]
    return [*legs, *box(x, y, wide, deep, bottom, top)]


def low_table(x: float, y: float, wide: float = 1040, deep: float = 600) -> list[Piece]:
    return on_legs(x, y, wide, deep, 370, 400)


def thin_table(x: float, y: float, wide: float = 700, deep: float = 700) -> list[Piece]:
    """Its top can fall between two rows of a depth sensor's zones."""
    return on_legs(x, y, wide, deep, 435, 450)


def open_bed(x: float, y: float) -> list[Piece]:
    return on_legs(x, y, 2000, 1500, 250, 550)


def on_one_leg(
    x: float, y: float, wide: float, deep: float, bottom: float, top: float
) -> list[Piece]:
    return [Leg(x, y, 45, 0, bottom), *box(x, y, wide, deep, bottom, top)]


def with_a_head(x: float, y: float, end: int, out: float = 20) -> list[Piece]:
    """A bed, with a board down to the floor at that end of it."""
    board = box(x + end * 980, y, 40, 1500, 0, 900)
    return [*on_legs(x, y, 2000, 1500, 250, 550, out), *board]


def home(door: float = DOOR) -> Room:
    """9 m by 7. The hall lies along x, 1.2 m wide, with y from -600 to 600."""
    return Room(
        outside=[
            *across(-3600, -1000, 8000),
            *across(3400, -1000, 8000),
            *along(-1000, -3600, 3400),
            *along(8000, -3600, 3400),
        ],
        hall=[
            *between(600, 600 + THICK, 1200, 6100, wide=door),
            *between(-600, -600 - THICK, 2000, 5600, wide=door),
        ],
        between=[*along(3300, 600 + THICK, 3400), *along(3900, -3600, -600 - THICK)],
        # The living room: x to 3300, y from 600.
        sofa=box(300, 2950, 2000, 850, 0, 800),
        low_table=low_table(700, 1950),
        shelves=box(3130, 2300, 300, 1400, 0, 1900),
        # The kitchen: x from 3300, y from 600.
        cupboards=box(5700, 3080, 4400, 600, 0, 900),
        table=table(4500, 1750, 1300, 800),
        chair_1=chair(4200, 1150),
        chair_2=chair(4900, 2350),
        # A bedroom: x to 3900, y to -600.
        bed=open_bed(200, -2650),
        thin_table=thin_table(3300, -1700),
        desk=table(3300, -3200, 1100, 600),
        # Another: x from 3900, y to -600.
        bed_2=box(7000, -2900, 1900, 1000, 0, 550),
        wardrobe=box(4250, -2700, 600, 1500, 0, 2000),
    )


BEGIN = 0.0, 0.0
PLACES = {  # mm. Where somebody might ask him to come
    "the living room": (2300.0, 1500.0),
    "the kitchen": (6300.0, 1700.0),
    "the bed": (1900.0, -2300.0),
    "the other bedroom": (5700.0, -1900.0),
    "the end of the hall": (7300.0, 0.0),
}
# How somebody would walk him round once, so that he sees every room.
ROUND = [
    *[(1200, 0), (1200, 1300), (2300, 1500), (1200, 1200), (1200, 0)],
    *[(2000, 0), (2000, -1300), (1900, -2300), (2000, -1200), (2000, 0)],
    *[(5600, 0), (5600, -1300), (5700, -1900), (5600, -1200), (5600, 0)],
    *[(6100, 0), (6100, 1300), (6300, 1700), (6100, 1200), (6100, 0)],
    *[(7300, 0), (0, 0)],
]


TALL = 480  # mm. What's lower than this is in his way
ROOMS = {  # mm: x from, to, y from, to
    "living": (-900, 3200, 700, 2500),
    "kitchen": (3500, 7800, 700, 2700),
    "bedroom": (-900, 3800, -3500, -700),
    "other": (4000, 7900, -3500, -700),
    "hall": (900, 7600, -550, 550),
}


class Moves:
    """Furniture that comes, goes and stands somewhere else, by seed."""

    def __init__(self, room: Room, seed: int, odd: bool = False) -> None:
        """`odd`: tables and beds of other shapes as well, in the same places."""
        self._room, self._r = room, random.Random(seed)
        self._shapes = random.Random(seed) if odd else None

    def some(self, x: float, y: float) -> list[str]:
        """Between two trips. He's at x, y. Says what's new."""
        said: list[str] = []
        for name in "low_table", "thin_table", "chair_1", "chair_2", "bed":
            what = self._r.random()
            if what < 0.55:
                continue
            if name in self._room:
                self._room.take(name)
            if what < 0.65:
                said.append(f"{name} is gone")
            elif self._put(name, x, y):
                said.append(f"{name} has moved")
        return said

    def _put(self, name: str, x: float, y: float) -> bool:
        r = self._r
        for _ in range(40):
            where = "bedroom" if name == "bed" else r.choice([*ROOMS])
            x0, x1, y0, y1 = ROOMS[where]
            at = r.uniform(x0, x1), r.uniform(y0, y1)
            turned = r.random() < 0.5
            match name:
                case "bed":
                    new = self._bed(*at)
                case "low_table":
                    size = (600, 1040) if turned else (1040, 600)
                    new = self._table(*at, *size, 370, 400)
                case "thin_table":
                    new = self._table(*at, 700, 700, 435, 450)
                case _:
                    new = chair(*at)
            if self._fits(new, x, y):
                self._room.put(name, *new)
                return True
        return False

    def _table(self, *how: float) -> list[Piece]:
        x, y, wide, deep, bottom, top = how
        if (r := self._shapes) is None:
            return on_legs(x, y, wide, deep, bottom, top)
        if r.random() < 0.25:
            return on_one_leg(x, y, wide, deep, bottom, top)
        return on_legs(x, y, wide, deep, bottom, top, r.uniform(20, 200))

    def _bed(self, x: float, y: float) -> list[Piece]:
        if (r := self._shapes) is None:
            return open_bed(x, y)
        out = r.uniform(20, 200)
        if r.random() < 0.6:
            return with_a_head(x, y, r.choice((-1, 1)), out)
        return on_legs(x, y, 2000, 1500, 250, 550, out)

    def _fits(self, new: list[Piece], x: float, y: float) -> bool:
        xs, ys = ends(new)
        if xs[0] - 500 < x < xs[1] + 500 and ys[0] - 500 < y < ys[1] + 500:
            return False  # not over him
        return not any(
            crosses(p, (xs[0], xs[1], ys[0], ys[1]))
            for p in self._room
            if not isinstance(p, Step)
        )


def ends(pieces: list[Piece]) -> tuple[tuple[float, float], tuple[float, float]]:
    walls = [p for p in pieces if isinstance(p, Wall)]
    xs = [v for p in walls for v in (p.x1, p.x2)]
    ys = [v for p in walls for v in (p.y1, p.y2)]
    return (min(xs), max(xs)), (min(ys), max(ys))


def crosses(p: Wall | Leg, area: tuple[float, float, float, float]) -> bool:
    x0, x1, y0, y1 = area
    if isinstance(p, Leg):
        return x0 < p.x < x1 and y0 < p.y < y1
    n = max(1, math.ceil(math.hypot(p.x2 - p.x1, p.y2 - p.y1) / 20))
    return any(
        x0 <= p.x1 + (p.x2 - p.x1) * i / n <= x1
        and y0 <= p.y1 + (p.y2 - p.y1) * i / n <= y1
        for i in range(n + 1)
    )


def passable(
    room: Room, a: tuple[float, float], b: tuple[float, float], clear: float
) -> bool:
    """Is there one, for something round that needs `clear` mm on each side? What's
    above his head doesn't count, and all else does. b may be missed by as much
    as he may miss it by: legs.py's CLOSE."""
    cell = 50
    shut: set[tuple[int, int]] = set()
    reach = math.ceil(clear / cell) + 1
    for p in room:
        if isinstance(p, Step) or p.bottom >= TALL:
            continue
        if isinstance(p, Leg):
            spots = [(p.x, p.y)]
        else:
            n = max(1, math.ceil(math.hypot(p.x2 - p.x1, p.y2 - p.y1) / cell))
            dx, dy = (p.x2 - p.x1) / n, (p.y2 - p.y1) / n
            spots = [(p.x1 + dx * i, p.y1 + dy * i) for i in range(n + 1)]
        for x, y in spots:
            i, j = round(x / cell), round(y / cell)
            shut |= {
                (i + di, j + dj)
                for di in range(-reach, reach + 1)
                for dj in range(-reach, reach + 1)
                if (i + di, j + dj) not in shut
                and p.off((i + di) * cell, (j + dj) * cell) < clear
            }
    start = round(a[0] / cell), round(a[1] / cell)
    seen, todo = {start}, deque([start])
    while todo:
        i, j = todo.popleft()
        if math.hypot(i * cell - b[0], j * cell - b[1]) < 300:
            return True
        for c in (i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1):
            if c not in seen and c not in shut and abs(c[0]) < 400 and abs(c[1]) < 400:
                seen.add(c)
                todo.append(c)
    return False
