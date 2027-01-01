"""Where on the floor is something that he saw in a still, and where does he stop?

    way = towards(taken, (x, y), floor=True)   # as soon as somebody points at it
    thing = how_far(way, points, new)          # once his lidar turns
    goal = short_of(way, thing, points, hinders)

**How far is the hard part.** His eyes are 386 mm up, so at 3 m one degree is half a
metre. The floor's word is taken by itself up to BY_FLOOR. Farther off the lidar has to
see something that way, no nearer and no farther than the floor allows. If it doesn't,
he goes only as far as is surely right, and looks again from there.

**What isn't on the map counts first.** People aren't, and the wall that they stand
beside is. Otherwise he took the wall of a hall for somebody at its end.

**Nobody is ever the goal,** only the floor a metre short of them. What's in between is
for whatever finds the way, and for the safety controller.

No I/O and no clock. In m and radians, in his own reckoning (way.Odometry), so this
needs no map. `new` and `hinders` ask the map.
"""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from robin.between import Why
from robin.body.wire import Eye
from robin.interface.lens import Lens
from robin.interface.way import Place, Scan, eye as lidar
from robin.interface.where import NECK, Held, place

SHORT = 1.0  # m between him and whoever asked
BY_FLOOR = 2.0  # m. Farther off the floor's word isn't enough by itself
# How far out a point may be, up or down. A Claude pointed at 66 photos: 9 times in 10
# it was within 1.2 degrees for people and 2.0 for things (decisions.md 86).
ROUGH = math.radians(2.0)
# If it couldn't see where the thing stands.
VERY_ROUGH = math.radians(5.0)
# To each side, m and radians. Somebody's legs are a little beside the middle of them.
ASIDE, ASTRAY = 0.05, math.radians(1.5)
AGREE = 0.5  # m that the lidar's may be farther off than the floor's
NEARLY = 0.1  # m. The lidar's own error, and a foot is ahead of its leg
MOST = 5.0  # m that he goes at once, if he can't tell how far it is
WORTH = 0.3  # m. Less isn't worth going, if he can't tell
CLEAR = 0.3  # m round where he stops, without anything that his lidar sees
ROUND = tuple(math.radians(a) for a in (0, 20, -20, 40, -40, 60, -60))
BACK = 0.25  # m. If he can't stop there on his way, then that much before it

type Point = tuple[float, float]
type Points = np.ndarray[Any, np.dtype[np.float64]]  # one in each row


@dataclass(frozen=True)
class Taken:
    """What it takes to place a point of a still. Nothing of the picture."""

    eye: Eye
    lens: Lens = field(repr=False)
    size: tuple[int, int]  # of the picture that the mind got
    head: Held
    stood: Place = field(repr=False)  # where he was, in his own reckoning


@dataclass(frozen=True)
class Way:
    """Which way it is, from that eye."""

    x: float = field(repr=False)
    y: float = field(repr=False)
    height: float  # of the eye above the floor
    heading: float
    down: float  # below level, to where it stands on the floor
    rough: float  # how far out that may be


@dataclass(frozen=True)
class Thing:
    far: float  # m along the floor, from the eye
    sure: bool  # False: it's at least that far


def towards(taken: Taken, at: Point, floor: bool) -> Way:
    """`at`: pixels, in the picture that the mind got. `floor`: that's where it meets
    the floor, and not a guess."""
    wide, high = (a / b for a, b in zip(taken.lens.size, taken.size, strict=True))
    ray = taken.lens.rays([(at[0] * wide, at[1] * high)])[0]
    angle = taken.head.angle
    start = place(taken.eye, ray, angle, 0)
    ahead, left, up = place(taken.eye, ray, angle, 1) - start
    x, y, height = (start + np.array(NECK)) / 1000
    s = taken.stood
    c, n = math.cos(s.heading), math.sin(s.heading)
    return Way(
        float(s.x + x * c - y * n),
        float(s.y + x * n + y * c),
        float(height),
        s.heading + math.atan2(left, ahead),
        -math.atan2(up, math.hypot(ahead, left)),
        ROUGH if floor else VERY_ROUGH,
    )


def points(scan: Scan, at: Place) -> Points:
    """What the lidar met, in the reckoning that `at` is in."""
    far = np.array([math.inf if r is None else r for r in scan.far])
    bearing = at.heading + np.arange(len(far)) * math.tau / len(far) - math.pi
    met = np.isfinite(far)
    x, y = lidar(at)
    far, bearing = far[met], bearing[met]
    return np.stack([x + far * np.cos(bearing), y + far * np.sin(bearing)], axis=1)


def _floor(way: Way, down: float) -> float:
    return way.height / math.tan(down) if down > 1e-3 else math.inf


def how_far(
    way: Way, seen: Points, new: Callable[[Points], Points] = lambda p: p
) -> Thing | None:
    """None: that's nowhere on the floor. `new`: which of these aren't on the map."""
    least, most = _floor(way, way.down + way.rough), _floor(way, way.down - way.rough)
    if math.isinf(least):
        return None
    about = _floor(way, way.down)
    c, s = math.cos(way.heading), math.sin(way.heading)
    x, y = (seen - (way.x, way.y)).T
    along, across = x * c + y * s, np.abs(y * c - x * s)
    may = (
        (across < ASIDE + along * math.tan(ASTRAY))
        & (along > least - NEARLY)
        & (along < min(most + NEARLY, about + AGREE))
    )
    for some in new(seen[may]), seen[may]:
        if len(some):
            return Thing(float(((some - (way.x, way.y)) @ (c, s)).min()), True)
    # Something low, say, and the lidar saw the wall behind it. Or it saw nothing.
    if about <= BY_FLOOR and way.rough <= ROUGH:
        return Thing(about, True)
    return Thing(min(least, MOST), False)


def stands(way: Way, thing: Thing) -> Point:
    c, s = math.cos(way.heading), math.sin(way.heading)
    return way.x + thing.far * c, way.y + thing.far * s


def short_of(
    way: Way, thing: Thing, seen: Points, hinders: Callable[[Point], Why | None]
) -> Point | Why:
    """Where he stops, or why he can't go."""
    why: Why | None = None
    for goal in _goals(way, thing):
        no = hinders(goal)
        if no is None and not _taken(goal, seen):
            return goal
        why = why or no
    if why:
        return why
    # Everywhere there's something. He goes as near as he gets, if he's sure of it.
    return next(_goals(way, thing)) if thing.sure else Why.UNPLACED


def _goals(way: Way, thing: Thing) -> Iterator[Point]:
    """The best first."""
    x, y = stands(way, thing)
    if thing.sure:
        for a in ROUND:
            b = way.heading + math.pi + a
            yield x + SHORT * math.cos(b), y + SHORT * math.sin(b)
        return
    far = thing.far - SHORT
    while far >= WORTH:
        c, s = math.cos(way.heading), math.sin(way.heading)
        yield way.x + far * c, way.y + far * s
        far -= BACK


def _taken(goal: Point, seen: Points) -> bool:
    return bool((np.hypot(*(seen - goal).T) < CLEAR).any())
