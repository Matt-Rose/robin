"""A made-up room, described once for everything that pretends to be in it: the lidar on
the Pi's side, and the bumper, the depth sensors and the drop sensors on the Pico's. It
imports nothing of ours, so anything can read it.

One floor plan, in mm. x is ahead of him when his heading is 0, y is to his left, and
headings are in radians, counterclockwise. Heights are above the floor.

Every room in this repository is invented. Never put a real one here: it's public.
"""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

CEILING = 2400.0


@dataclass(frozen=True)
class Wall:
    """A straight, upright piece, as thin as paper. A box is four of them, and so is the
    top of a table, whose bottom is off the floor."""

    x1: float
    y1: float
    x2: float
    y2: float
    bottom: float = 0
    top: float = CEILING

    def off(self, x: float, y: float) -> float:
        """mm from there to the nearest part of it, on the plan."""
        dx, dy = self.x2 - self.x1, self.y2 - self.y1
        along = (x - self.x1) * dx + (y - self.y1) * dy
        share = max(0.0, min(1.0, along / (dx * dx + dy * dy)))
        return math.hypot(x - self.x1 - share * dx, y - self.y1 - share * dy)


@dataclass(frozen=True)
class Leg:
    """Upright and round: of a chair, a table or a person."""

    x: float
    y: float
    radius: float
    bottom: float = 0
    top: float = 700

    def off(self, x: float, y: float) -> float:
        """The same as a wall's. Below 0 inside it."""
        return math.hypot(x - self.x, y - self.y) - self.radius


@dataclass(frozen=True)
class Step:
    """An edge of the floor. On the right of the way from the first end to the second,
    the floor is this far down, as far as one can go. Beside its ends it isn't."""

    x1: float
    y1: float
    x2: float
    y2: float
    drop: float = 180


type Upright = Wall | Leg
type Piece = Upright | Step


def box(
    x: float, y: float, wide: float, deep: float, bottom: float = 0, top: float = 400
) -> list[Piece]:
    """Its middle, how far it goes along x and along y, and its heights."""
    a, b, c, d = x - wide / 2, y - deep / 2, x + wide / 2, y + deep / 2
    corners = [(a, b), (c, b), (c, d), (a, d), (a, b)]
    return [
        Wall(*one, *other, bottom, top)
        for one, other in zip(corners, corners[1:], strict=False)
    ]


def table(x: float, y: float, wide: float, deep: float) -> list[Piece]:
    """Four round legs, 40 mm thick, under a top."""
    half, side = wide / 2 - 40, deep / 2 - 40
    legs = [
        Leg(x + i * half, y + j * side, 20, 0, 700) for i in (-1, 1) for j in (-1, 1)
    ]
    return [*legs, *box(x, y, wide, deep, 700, 730)]


class Room:
    """Things by name. They may come, move and go at any moment, so look again each
    time, or whenever `changes` isn't what it was."""

    def __init__(self, **things: Sequence[Piece]) -> None:
        self._things = {name: tuple(pieces) for name, pieces in things.items()}
        self.changes = 0

    def put(self, name: str, *pieces: Piece) -> None:
        """Something new, or something that's there already in its new place."""
        self._things[name] = pieces
        self.changes += 1

    def take(self, name: str) -> None:
        del self._things[name]
        self.changes += 1

    def __contains__(self, name: str) -> bool:
        return name in self._things

    def things(self) -> list[tuple[str, tuple[Piece, ...]]]:
        return [*self._things.items()]

    def __iter__(self) -> Iterator[Piece]:
        for pieces in self._things.values():
            yield from pieces

    def at(self, height: float) -> list[Upright]:
        """The walls and legs that are there at that height."""
        return [
            p for p in self if not isinstance(p, Step) and p.bottom <= height <= p.top
        ]

    def steps(self) -> list[Step]:
        return [p for p in self if isinstance(p, Step)]


def first() -> Room:
    """Two rooms' worth of walls that look different from everywhere, and one thick,
    square leg."""
    return Room(
        walls=[
            Wall(-1500, -1300, 2600, -1300),
            Wall(2600, -1300, 2600, 900),
            Wall(2600, 900, 1700, 900),
            Wall(1700, 900, 1700, 1800),
            Wall(1700, 1800, -1500, 1800),
            Wall(-1500, 1800, -1500, -1300),
        ],
        leg=box(930, -670, 60, 60, 0, 700),
    )
