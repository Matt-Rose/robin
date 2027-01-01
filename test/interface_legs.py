"""His trips on a pretend clock, in one invented room: a body that only rolls, and a
finder that knows only straight lines. ROS 2 and his real programs are elsewhere
(test/interface_way_trial.py), so nothing here says how well he finds his way: only what
he's told, and when."""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import numpy as np
from room import Leg, Step, first

from robin.between import Going, Why
from robin.body.shape import LIDAR, TRACK
from robin.body.wire import (
    DARK,
    FORBIDDEN,
    Allow,
    Clear,
    Drive,
    Eye,
    Eyes,
    Gyro,
    Message,
    Slice,
    Wheels,
)
from robin.interface.legs import STEP, HisLegs
from robin.interface.lens import Lens
from robin.interface.maps import Floor, Grid, NoMap, Stands
from robin.interface.where import EYES, NECK, TIPPED, Held, rotation, turned

LASTS = 0.28  # s, as on the Pi
RAYS = 250  # in a turn of the lidar
NEAR = Stands(0.1, -0.1, 0.45)  # where he begins, about
PLACES = {"the window": (1.9, 0.3), "the plant": (-0.9, 1.1), "here": (0.0, 0.0)}


def _plan() -> list[tuple[float, float]]:
    found: list[tuple[float, float]] = []
    for p in first():
        if isinstance(p, Step | Leg):
            continue
        n = max(1, round(math.hypot(p.x2 - p.x1, p.y2 - p.y1) / 30))
        dx, dy = (p.x2 - p.x1) / n, (p.y2 - p.y1) / n
        found += [
            ((p.x1 + dx * i) / 1000, (p.y1 + dy * i) / 1000) for i in range(n + 1)
        ]
    return found


DRAWN = _plan()
_X, _Y = zip(*DRAWN, strict=True)
_SIZE = math.ceil((max(_X) - min(_X)) / 0.05), math.ceil((max(_Y) - min(_Y)) / 0.05)
# His lidar has been everywhere in it, and nowhere else.
ALL_KNOWN = Grid(*_SIZE, bytes([254]) * (_SIZE[0] * _SIZE[1]), 0.05, min(_X), min(_Y))

LENS = Lens((1920, 1080), False, (1000, 1000), (960, 540), (0,) * 5, 0)
SENT = 960, 540  # the still, as the mind gets it


def aimed(
    dx: float, dy: float, head: float = 0, nod: float = -10
) -> tuple[float, float]:
    """Where the floor that's so many m ahead of him and to his left is in a still."""
    ahead, left, up = ray_to(dx, dy, head, nod)
    assert ahead > 0, "it's behind that eye"
    return 480 - 500 * left / ahead, 270 - 500 * up / ahead


def ray_to(
    dx: float, dy: float, head: float, nod: float = -10
) -> tuple[float, float, float]:
    """The same, as his right eye has it: ahead, to its left and up."""
    at = 1000 * dx - NECK[0], 1000 * dy - NECK[1], -NECK[2]
    angle = turned((nod, 0, head))
    a, b, c = rotation(TIPPED, 0, 2).T @ (angle.T @ np.array(at) - EYES[Eye.RIGHT])
    return float(a), float(b), float(c)


class Rolls:
    """His body, as far as his legs hear from it. `said` is all that he was told."""

    name = "robin-1"

    def __init__(self) -> None:
        self.t, self.x, self.y, self.heading = 100.0, 0.0, 0.0, 0.5
        self.said: list[tuple[float, Message]] = []
        self.allowed = True
        self.waits: str | None = None  # in place of what he'd say himself
        self.eyes_work, self.quiet = True, False
        self.stop, self.because = 0, tuple[str, ...]()
        self.legs: list[tuple[float, float]] = []  # thin ones, of furniture
        self.held: int | None = None  # mm to what he won't go nearer to
        self.hidden = 0.0  # the share of what his lidar sees that somebody covers
        self._lit = math.inf
        self._drive: tuple[float, float, float] = 0, 0, 0
        self._odometer = [0.0, 0.0]
        self._room = [p for p in first() if not isinstance(p, Step | Leg)]
        self._ms = 0

    # ---- what the Mac may ask ----

    def say(self, m: Message) -> None:
        self.said.append((self.t, m))
        match m:
            case Drive():
                self._drive = m.seen, m.speed / 1000, m.turn
            case Eyes() if self.eyes_work:
                self._lit = min(self._lit, self.t + 0.3)
            case Allow():
                self.allowed = m.yes
            case Clear() if m.stop == self.stop:
                self.stop = 0
            case _:
                pass

    # ---- what he does ----

    @property
    def moving(self) -> bool:
        seen, speed, turn = self._drive
        may = not self.stop and not self._waits() and self.t - seen < LASTS
        may = may and self.held is None
        return may and bool(speed or turn)

    def _waits(self) -> str:
        if self.waits is not None:
            return self.waits
        if not self.allowed:
            return FORBIDDEN
        return "" if self.t >= self._lit else DARK

    def step(self) -> list[Message]:
        """10 ms, and what he says of them."""
        self.t += 0.01
        self._ms += 10
        if self.moving:
            _, speed, turn = self._drive
            self.heading += turn * 0.01
            self.x += speed * 0.01 * math.cos(self.heading)
            self.y += speed * 0.01 * math.sin(self.heading)
            for i, side in enumerate((-1, 1)):
                rim = 1000 * speed + side * turn * TRACK / 2
                self._odometer[i] += rim * 0.01
        if self.quiet:
            return []
        yaw = math.degrees(math.remainder(self.heading, math.tau))
        told: list[Message] = [Gyro(self.t, yaw, 0, 0, 0, 0, 1)]
        if self._ms % 100 == 0 and not self._waits():
            told += self._look()
        if self._ms % 50 == 0:
            told.append(self.wheels())
        return told

    def wheels(self) -> Wheels:
        left, right = self._odometer
        v = 1000 * self._drive[1] if self.moving else 0.0
        held = ("obstacle",) if self.held else ()
        return Wheels(
            *(self.t, "stopped" if self.stop else "run", self._waits(), self.stop),
            *(self.because if self.stop else (), "", held, (v, v), (left, right)),
            *(1, self.held or 4000, 13_000),
        )

    def _look(self) -> list[Slice]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        x = 1000 * self.x + LIDAR[0] * c - LIDAR[1] * s
        y = 1000 * self.y + LIDAR[0] * s + LIDAR[1] * c
        far: list[int] = []
        for i in range(RAYS):
            if i < self.hidden * RAYS:
                far.append(400)
                continue
            a = self.heading + math.radians(179 - 360 * i / RAYS)
            far.append(round(self._reach(x, y, math.cos(a), math.sin(a))))
        n = 50
        return [
            Slice(self.t, 0, 179 - 360 * i / RAYS, -360 / RAYS, tuple(far[i : i + n]))
            for i in range(0, RAYS, n)
        ]

    def _reach(self, x: float, y: float, c: float, s: float) -> float:
        best = 12_000.0
        for w in self._room:
            dx, dy = w.x2 - w.x1, w.y2 - w.y1
            across = c * dy - s * dx
            if abs(across) < 1e-9:
                continue
            far = ((w.x1 - x) * dy - (w.y1 - y) * dx) / across
            along = ((w.x1 - x) * s - (w.y1 - y) * c) / across
            if far > 0 and 0 <= along <= 1:
                best = min(best, far)
        for lx, ly in self.legs:
            dx, dy = 1000 * lx - x, 1000 * ly - y
            if dx * c + dy * s > 0 and abs(dy * c - dx * s) < 30:
                best = min(best, dx * c + dy * s)
        return best


class Straight:
    """A finder. It believes roughly what it's told about where he is, and is right if
    that was near enough, as the real one is."""

    READY = 1.0  # s

    def __init__(self, body: Rolls) -> None:
        self._body, self.news = body, list[Mapping[str, Any]]()
        self.told: list[Mapping[str, object]] = []
        self.alive, self.closed = True, False
        self.gives_up = self.mute = self.lies = False
        self.drops = 0  # goals, each at once
        self.says = "gave up"  # of those
        self.off = 0.0  # m that it's wrong by
        self.asks: tuple[float, float] | None = None  # in place of the way there
        self._began, self._ready = body.t, False
        self._found = False
        self._goal: tuple[float, float] | None = None
        self._said = 0.0
        self._then = 0.0, 0.0, 0.0, 0.0  # when his wheels last spoke, and where

    def tell(self, what: Mapping[str, object]) -> None:
        assert not self.closed
        self.told.append(what)
        b = self._body
        match what:
            case {"odom": [at, *_]}:
                assert isinstance(at, float)
                self._then = at, b.x, b.y, b.heading
            case {"here": here} if self._ready:  # before that, nobody hears it
                assert isinstance(here, list)
                _, x, y, *_ = cast(list[float], here)
                self._found = math.hypot(x - b.x, y - b.y) < 0.6
            case {"goal": goal}:
                assert isinstance(goal, list)
                x, y = cast(list[float], goal)
                if self.drops:
                    self.drops -= 1
                    self.news.append({"done": self.says})
                    return
                self._goal = x, y
            case {"cancel": _}:
                self._goal = None
            case _:
                pass

    def heard(self) -> Sequence[Mapping[str, Any]]:
        b = self._body
        if self.mute:
            return []
        if self._found and b.t - self._said >= 0.1:
            self._said = b.t
            at, x, y, heading = self._then
            self.news.append({"at": [at, x + self.off, y, heading]})
            if self._goal:
                self._steer(*self._goal)
        if not self._ready and b.t - self._began > self.READY:
            self._ready = True
            self.news.append({"ready": True})
        news, self.news = self.news, []
        return news

    def _steer(self, x: float, y: float) -> None:
        b = self._body
        if self.asks is not None:
            self.news.append({"go": list(self.asks)})
            return
        dx, dy = x - b.x, y - b.y
        if self.gives_up or self.lies or math.hypot(dx, dy) < 0.1:
            if self.gives_up:
                self.news.append({"no way": True})
            self.news.append({"done": "gave up" if self.gives_up else "there"})
            self._goal = None
            return
        off = math.remainder(math.atan2(dy, dx) - b.heading, math.tau)
        self.news.append({"go": [0.0 if abs(off) > 0.4 else 0.2, 1.5 * off]})

    def close(self) -> None:
        self.closed = True


class Walk:
    """All of it, stepped by hand, unless there's a `clock` that somebody else runs."""

    def __init__(
        self, stands: Stands | None = NEAR, clock: Callable[[], float] | None = None
    ) -> None:
        self.body = Rolls()
        self.floor: Floor | None = Floor(
            Path("a-floor"), DRAWN, 0.03, PLACES, (), stands, ALL_KNOWN
        )
        self.finders: list[Straight] = []
        self.make: Callable[[Floor], Straight] = lambda _: Straight(self.body)
        self.went: list[Going] = []
        self.crashes: list[BaseException] = []
        self.unreadable = False
        self.legs = HisLegs(
            self._read,
            self._finder,
            clock or (lambda: self.body.t + 5000),  # the Mac's clock isn't the Pi's
            self._keep,
            self.crashes.append,
        )
        self.legs.tells(self.went.append)
        if clock is None:
            self.legs.here(self.body)
            self.run(0.1)

    def _read(self) -> Floor | None:
        if self.unreadable:
            raise NoMap("the places and marks of a floor can't be read")
        return self.floor

    def _finder(self, floor: Floor) -> Straight:
        self.finders.append(self.make(floor))
        return self.finders[-1]

    def _keep(self, stands: Stands) -> None:
        assert self.floor
        self.floor = replace(self.floor, stands=stands)

    @property
    def finder(self) -> Straight:
        return self.finders[-1]

    def run(self, seconds: float, until: Callable[[], bool] = lambda: False) -> bool:
        for i in range(round(seconds * 100)):
            for m in self.body.step():
                if isinstance(m, Wheels | Gyro | Slice):
                    self.legs.hear(m)
            if i % round(STEP * 100) == 0:
                self.legs.tick()
            if until():
                return True
        return False

    def set_off(self, place: str = "the window") -> None:
        """Until he's really on the way, and has gone a little."""
        assert self.legs.go(place) is None
        x, y = self.body.x, self.body.y
        assert self.run(20, lambda: math.hypot(self.body.x - x, self.body.y - y) > 0.2)

    def still(self, head: float = 0, nod: float = -10) -> int:
        """He takes one. Its number."""
        held = Held((nod, 0, head), 0, True, False)
        return self.legs.took(Eye.RIGHT, held, LENS, SENT, self.body.t)

    def sees(
        self, x: float, y: float, up: float = 0, aside: float = 0, floor: bool = True
    ) -> Why | None:
        """He takes a still with his head that way, and is sent to what stands at that
        place. Whoever pointed at it was so many degrees too high, and to the left."""
        b = self.body
        c, s = math.cos(b.heading), math.sin(b.heading)
        dx, dy = x - b.x, y - b.y
        ahead, left = dx * c + dy * s, dy * c - dx * s
        head = math.degrees(math.atan2(left, ahead))
        u, v = aimed(ahead, left, head)
        one = 500 * math.radians(1)  # pixels for each degree, near enough
        return self.legs.go_to(
            self.still(head), u - aside * one, v - up * one, "the cat", floor
        )

    def from_it(self, x: float, y: float) -> float:
        return math.hypot(self.body.x - x, self.body.y - y)

    def ended(self, seconds: float = 60) -> Why | None:
        """How the trip ends, which it has to."""
        assert self.run(seconds, lambda: not self.legs.going)
        return self.went[-1].why

    def stands_still(self, seconds: float = 3) -> bool:
        """From now on, but for what was on its way."""
        self.run(0.05)
        was = self.body.x, self.body.y, self.body.heading
        self.run(seconds)
        return was == (self.body.x, self.body.y, self.body.heading)

    def off(self, place: str) -> float:
        x, y = PLACES[place]
        return math.hypot(self.body.x - x, self.body.y - y)
