"""Do his own two rules keep him off furniture that his lidar can't see? (order 75)

    pixi run interface-reckless --rounds 25 --seeds 1 2 3 4

Somebody reckless steers him past the edges of tables, chairs and a bed that have just
been put down round him, half of them against a wall. Nothing keeps him off them but his
lidar, `worst.py`, which guesses where an edge may be, and `sides.py`, which won't let
him touch one. There's no ROS 2, no depth sensor and no safety controller, so a touch
here isn't one in a home. But it says that he didn't know of something, or thought too
late of it: all that he hears and asks for takes as long to get through as in the trial.

A trial with ROS 2 (interface_way_trial.py) takes an hour for one or two of these. This
one takes 2 or 3 s for a round of 50, so it comes first whenever those rules change.
"""

import argparse
import math
import os
import random
from collections import deque
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import count
from typing import Any

import numpy as np
from interface_home import (
    chair,
    crosses,
    ends,
    home,
    low_table,
    on_legs,
    thin_table,
    with_a_head,
)
from room import CEILING, Leg, Piece, Step, Upright, box

from robin.body.shape import BUMPER, OUTLINE
from robin.interface.sides import Sides
from robin.interface.way import BEAMS, Place, Plan, Scan, eye
from robin.interface.worst import Worst

SEEN = 186.0  # mm above the floor, where his lidar looks
NOISE = 0.005  # m that a reading of his lidar is off. As in room_sim.py (guess)
MISSING = 0.01  # the share of them of which nothing comes back
STEP, LONG = 0.05, 50.0  # s: how often he's asked for something, and a round's length
DELAY = 0.03  # s that everything takes, each way. This and the next two: `ORDINARY`
GAP, EVERY = 0.3, 4.0  # s that nothing gets through, at most, and about how often
GAINS, LOSES = 0.5, 1.5  # m/s in a second, for each wheel. `accel` in config.hpp
LEVER = 0.18  # m from his middle to a wheel, about
FORGETS = 0.4  # s after which he stops, if nobody asks again
HEIGHT = 450.0  # mm. Under anything higher he fits
DEEP = 0.0005  # m that counts as a touch
DOORS = (1200, 650), (6100, 650), (2000, -650), (5600, -650)  # mm: their middles
FREE = 700.0  # mm round those. Across a doorway, no lidar would see it
HERE = (0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (5.2, 1.9, 1.0), (1.5, -2.0, 2.0)

type Numbers = np.ndarray[Any, np.dtype[np.float64]]


@dataclass(frozen=True)
class Touch:
    seed: int
    round: int
    what: str
    mm: float
    x: float
    y: float
    degrees: int


@dataclass(frozen=True)
class Found:
    touches: tuple[Touch, ...]
    metres: float


def furniture(name: str, x: float, y: float, turned: bool) -> list[Piece]:
    match name:
        case "bed":
            if turned:  # with a board at one end, down to the floor
                return with_a_head(x, y, 1 if x > 3500 else -1)
            return on_legs(x, y, 1500, 2000, 250, 550)
        case "low_table":
            return low_table(x, y, *((600, 1040) if turned else (1040, 600)))
        case "thin_table":
            return thin_table(x, y)
        case _:
            return chair(x, y)


class Lidar:
    """What it sees of a room, quickly."""

    def __init__(self, pieces: Iterable[Upright], seed: int) -> None:
        at = [p for p in pieces if p.bottom <= SEEN <= p.top]
        walls = [(p.x1, p.y1, p.x2, p.y2) for p in at if not isinstance(p, Leg)]
        legs = [(p.x, p.y, p.radius) for p in at if isinstance(p, Leg)]
        self._walls: Numbers = np.array(walls, float).reshape(-1, 4) / 1000
        self._legs: Numbers = np.array(legs, float).reshape(-1, 3) / 1000
        self._r = np.random.default_rng(seed)

    def scan(self, p: Place) -> Scan:
        x0, y0 = eye(p)
        a = p.heading - math.pi + np.arange(BEAMS) * math.tau / BEAMS
        c, s = np.cos(a)[:, None], np.sin(a)[:, None]
        x, y = self._walls[:, 0] - x0, self._walls[:, 1] - y0
        dx = self._walls[:, 2] - self._walls[:, 0]
        dy = self._walls[:, 3] - self._walls[:, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            across = c * dy - s * dx
            far, along = (x * dy - y * dx) / across, (x * s - y * c) / across
        met = (far > 0) & (along >= 0) & (along <= 1)
        walls = np.where(met, far, np.inf).min(1, initial=np.inf)
        x, y = self._legs[:, 0] - x0, self._legs[:, 1] - y0
        ahead, beside = x * c + y * s, y * c - x * s
        in_it = self._legs[:, 2] ** 2 - beside**2
        near = ahead - np.sqrt(np.maximum(in_it, 0))
        met = (in_it > 0) & (ahead > 0)
        legs = np.where(met, near, np.inf).min(1, initial=np.inf)
        found = np.minimum(walls, legs) + self._r.normal(0, NOISE, BEAMS)
        lost = (self._r.random(BEAMS) < MISSING) | (found > 12)
        return Scan(
            p.at,
            tuple(None if no else float(r) for no, r in zip(lost, found, strict=True)),
        )


class Edges:
    """All that he could touch, as points 10 mm apart."""

    def __init__(self, things: Iterable[tuple[str, Iterable[Piece]]]) -> None:
        self._names: list[str] = []
        at: list[tuple[float, float]] = []
        for name, pieces in things:
            for p in pieces:
                if not isinstance(p, Step) and p.bottom < HEIGHT:
                    points = [*_points(p)]
                    at += points
                    self._names += [name] * len(points)
        self._at: Numbers = np.array(at, float) / 1000

    def in_him(self, x: float, y: float, heading: float) -> tuple[float, str]:
        """How deep the deepest of them is in him, in m. Less than 0: none is."""
        c, s = math.cos(heading), math.sin(heading)
        dx, dy = self._at[:, 0] - x, self._at[:, 1] - y
        ahead, beside = dx * c + dy * s, np.abs(dy * c - dx * s)
        deep = np.full(len(dx), -1.0)
        for back, side in OUTLINE:
            here = np.minimum(BUMPER / 1000 - ahead, ahead + back / 1000)
            deep = np.maximum(deep, np.minimum(here, side / 1000 - beside))
        worst = int(deep.argmax())
        return float(deep[worst]), self._names[worst]


def _points(p: Upright) -> Iterator[tuple[float, float]]:
    if isinstance(p, Leg):
        for i in range(12):
            a = i * math.tau / 12
            yield p.x + p.radius * math.cos(a), p.y + p.radius * math.sin(a)
        return
    n = max(1, int(math.hypot(p.x2 - p.x1, p.y2 - p.y1) / 10))
    for i in range(n + 1):
        yield p.x1 + (p.x2 - p.x1) * i / n, p.y1 + (p.y2 - p.y1) * i / n


class Reckless:
    """One home, one seed. He goes on from where the last round left him."""

    def __init__(self, seed: int) -> None:
        self._seed, self._r, self._room = seed, random.Random(seed), home()
        fixed = [p for p in self._room if not isinstance(p, Step)]
        self._walls = [
            p
            for p in fixed
            if not isinstance(p, Leg) and p.bottom == 0 and p.top == CEILING
        ]
        # The map was made before any of today's furniture came.
        drawn = [q for p in fixed if p.bottom <= SEEN <= p.top for q in _points(p)]
        self._plan = Plan([(x / 1000, y / 1000) for x, y in drawn])
        self._x, self._y, self._heading, self._at = 0.0, 0.0, 0.0, 100.0
        self._speed, self._turn = 0.0, 0.0

    def runs(self, rounds: int) -> Found:
        touches: list[Touch] = []
        metres = 0.0
        for i in range(rounds):
            touch, far = self._round(i)
            metres += far
            if touch:
                touches.append(touch)
                self._x, self._y, self._heading = self._r.choice(HERE)
                self._speed = self._turn = 0.0
        return Found(tuple(touches), metres)

    def _round(self, i: int) -> tuple[Touch | None, float]:
        r, aims = self._r, self._put_down()
        things = self._room.things()
        lidar = Lidar(
            [p for p in self._room if not isinstance(p, Step)], r.randrange(2**32)
        )
        edges, worst, sides = Edges(things), Worst(self._plan), Sides()
        worst.begin(self._at)
        worst.dares = r.random() < 0.5
        speed, turn, aim = 0.0, r.choice((-0.5, 0.5)), None
        until, end, stuck, metres = self._at + 2, self._at + LONG, 0, 0.0
        coming: deque[tuple[float, Scan | None, Place]] = deque()
        asked: deque[tuple[float, float, float]] = deque()  # when it gets there, what
        wish, told, thinks = (0.0, 0.0), self._at, None
        gap, over = self._at + r.uniform(0, 2 * EVERY), 0.0
        for n in count():
            self._at += STEP
            if self._at > end:
                return None, metres
            if self._at > gap:
                over = self._at + r.uniform(0, GAP)
                gap = over + r.uniform(0, 2 * EVERY)
            # From him: what he sees, and about where he is.
            p = Place(self._at, self._x, self._y, self._heading)
            about = Place(
                self._at,
                self._x + r.gauss(0, 0.003),
                self._y + r.gauss(0, 0.003),
                self._heading + r.gauss(0, 0.003),
            )
            seen = lidar.scan(p) if n % 2 == 0 else None
            coming.append((self._at + DELAY, seen, about))
            while self._at > over and coming and coming[0][0] <= self._at:
                _, seen, thinks = coming.popleft()
                if seen:
                    worst.cut(seen, thinks)
                    sides.sees(seen, thinks, worst.beside(thinks))
            if thinks:
                if self._at > until or stuck > 8:
                    stuck, until = 0, self._at + r.uniform(2, 9)
                    speed, turn, aim = self._wish(aims)
                v, w = speed, turn
                if aim:
                    x, y = aim[0] - self._x, aim[1] - self._y
                    off = math.remainder(math.atan2(y, x) - self._heading, math.tau)
                    v = speed if abs(off) < 1.2 else 0
                    w = max(-0.7, min(0.7, 1.5 * off))
                    if math.hypot(x, y) < 0.1:
                        until = 0
                share = sides.room(thinks, v, w)
                stuck = 0 if share else stuck + 1
                if self._at > over:
                    asked.append((self._at + DELAY, share * v, share * w))
            # To him, and what he does with it.
            while asked and asked[0][0] <= self._at:
                told, wish = self._at, asked.popleft()[1:]
            self._goes(*(wish if self._at - told < FORGETS else (0.0, 0.0)))
            metres += abs(self._speed) * STEP
            deep, what = edges.in_him(self._x, self._y, self._heading)
            if deep > DEEP:
                turned = round(math.degrees(self._heading)) % 360
                where = round(self._x, 3), round(self._y, 3), turned
                mm = round(1000 * deep, 1)
                self.known = worst, sides, thinks
                return Touch(self._seed, i, what, mm, *where), metres
        raise AssertionError

    def _goes(self, v: float, w: float) -> None:
        self._speed = _nearer(self._speed, v)
        self._turn = _nearer(LEVER * self._turn, LEVER * w) / LEVER
        self._heading += self._turn * STEP / 2
        self._x += self._speed * STEP * math.cos(self._heading)
        self._y += self._speed * STEP * math.sin(self._heading)
        self._heading += self._turn * STEP / 2

    def _wish(
        self, aims: list[tuple[float, float]]
    ) -> tuple[float, float, tuple[float, float] | None]:
        """What the reckless one wants next: speed, turn, or where to."""
        r, kind = self._r, self._r.random()
        if aims and kind < 0.75:
            return r.choice((0.1, 0.2)), 0.0, r.choice(aims)
        if kind < 0.92:
            return r.choice((-0.1, 0.1, 0.2)), r.uniform(-0.6, 0.6), None
        return 0.0, r.choice((-0.6, 0.6)), None

    def _put_down(self) -> list[tuple[float, float]]:
        """New furniture round him. Says which places are worth steering at, in m."""
        r, room, aims = self._r, self._room, list[tuple[float, float]]()
        names = "low_table", "thin_table", "chair_1", "chair_2", "bed"
        for name in [*names, *(f"box by {n}" for n in names)]:
            if name in room:
                room.take(name)
        for name in names:
            if r.random() < 0.2:
                continue
            for _ in range(120):
                new = self._somewhere(name)
                if new and self._fits(new):
                    room.put(name, *new)
                    xs, ys = ends(new)
                    for _ in range(8):
                        x, y = r.choice(
                            (
                                (r.choice(xs), r.uniform(*ys)),
                                (r.uniform(*xs), r.choice(ys)),
                            )
                        )
                        x, y = x + r.uniform(-250, 250), y + r.uniform(-250, 250)
                        aims.append((x / 1000, y / 1000))
                    self._leave_a_box(name, new)
                    break
        return aims

    def _leave_a_box(self, name: str, new: list[Piece]) -> None:
        """Beside it, and a little behind the line of its edge. Seen past the leg at
        that corner, it looks like a wall that the edge runs along."""
        r = self._r
        (xs, ys), half, back = ends(new), r.uniform(150, 300), r.uniform(20, 160)
        i, j = r.choice((0, 1)), r.choice((0, 1))
        out, into = (2 * i - 1) * (half + r.uniform(20, 200)), (1 - 2 * j) * back
        beyond = into + math.copysign(half, into)
        at = xs[i] + out, ys[j] + beyond
        if r.random() < 0.5:
            at = xs[i] + (1 - 2 * i) * (back + half), ys[j] + (2 * j - 1) * abs(out)
        left = box(*at, 2 * half, 2 * half)
        if self._fits(left):
            self._room.put(f"box by {name}", *left)

    def _somewhere(self, name: str) -> list[Piece] | None:
        r, x0, y0 = self._r, 1000 * self._x, 1000 * self._y
        a, far, turned = r.uniform(0, math.tau), r.uniform(500, 2300), r.random() < 0.5
        x, y = x0 + far * math.cos(a), y0 + far * math.sin(a)
        if r.random() < 0.5:  # against a wall, as most furniture is
            xs, ys = ends(furniture(name, 0, 0, turned))
            wall, gap = r.choice(self._walls), r.uniform(5, 60)
            if wall.x1 == wall.x2:
                x = wall.x1 + (1 if x > wall.x1 else -1) * (xs[1] + gap)
            elif wall.y1 == wall.y2:
                y = wall.y1 + (1 if y > wall.y1 else -1) * (ys[1] + gap)
            if math.dist((x, y), (x0, y0)) > 2300:
                return None
        return furniture(name, x, y, turned)

    def _fits(self, new: list[Piece]) -> bool:
        xs, ys = ends(new)
        x, y = 1000 * self._x, 1000 * self._y
        if xs[0] - 500 < x < xs[1] + 500 and ys[0] - 500 < y < ys[1] + 500:
            return False  # not over him
        if any(
            xs[0] - FREE < a < xs[1] + FREE and ys[0] - FREE < b < ys[1] + FREE
            for a, b in DOORS
        ):
            return False
        return not any(
            crosses(p, (*xs, *ys)) for p in self._room if not isinstance(p, Step)
        )


def _nearer(now: float, asked: float) -> float:
    slows = abs(asked) < abs(now) or asked * now < 0
    most = (LOSES if slows else GAINS) * STEP
    return now + max(-most, min(most, asked - now))


def tried(seed: int, rounds: int) -> Found:
    return Reckless(seed).runs(rounds)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds", type=int, default=25)
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4])
    a = p.parse_args()
    seeds: list[int] = a.seeds
    metres, touches = 0.0, 0
    with ProcessPoolExecutor((os.cpu_count() or 2) // 2) as some:
        for found in some.map(tried, seeds, [a.rounds] * len(seeds)):
            metres += found.metres
            touches += len(found.touches)
            for t in found.touches:
                print(t, flush=True)
    print(f"{len(seeds) * a.rounds} rounds, {metres:.0f} m, {touches} touches")


if __name__ == "__main__":
    main()
