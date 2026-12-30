"""The simulated Robin in the invented home, joined to ROS 2 as the Mac would join the
real one: his messages in, and requests to move out."""

import json
import math
import random
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from body_sim import World
from interface_home import BEGIN, DOOR, chair, home
from room import Leg
from safety_sim import Robot

from robin.body.shape import LIDAR
from robin.body.wire import Allow, Eye, Eyes, Gyro, Slice, Wheels
from robin.interface.way import Odometry, OnTheMap, Place, Scan, Turns

FASTEST = 0.25  # m/s
GLANCE = 8.0  # s of standing still before he looks to each side
QUIET = 0.3  # s after which navigation's last word no longer counts


@dataclass(frozen=True)
class Hard:
    """What makes it difficult. All of it 0: nothing does."""

    slip: float = 0  # the share that his wheels turn too far on a rug
    uneven: float = 0  # and how much more one of them does than the other
    drift: float = 0  # degrees a minute that the gyro turns by itself
    scale: float = 0  # the share that it's wrong by when he turns
    delay: int = 3  # ms each way, to the Mac
    gap: float = 0  # s, the longest that nothing gets through
    every: float = 4  # s between two gaps, about


EASY = Hard()
ORDINARY = Hard(0.05, 0.03, 1.0, 0.01, 30, 0.3)  # what order 65 asks for
NASTY = Hard(0.10, 0.06, 3.0, 0.02, 60, 0.6)  # at 110 ms he no longer moves at all
RUGS = (  # mm: x from, to, y from, to
    (300, 2700, 1200, 2700),  # the living room
    (2600, 5000, -400, 400),  # along the hall
    (5000, 7000, -2300, -1100),  # a bedroom
)


class Hardly:
    """The simulated Robin in the home, with all that makes it difficult."""

    def __init__(self, seed: int, hard: Hard = EASY, door: float = DOOR) -> None:
        self.w = World(seed, pico=Robot(battery_mv=13_200), sensing=True)
        assert self.w.pico
        self.w.lidar.room = self.w.pico.room = home(door)
        self.hard, self.random = hard, random.Random(seed)
        self.w.net.delay = hard.delay
        self.w.gyro.pose = self._as_the_gyro_has_it
        self._gap = math.inf, math.inf  # from when until when, by the clock

    def set_off(self) -> None:
        """Until he may drive. It takes longer when the Mac is far away."""
        self.w.run(1200)
        self.w.mac.say(Allow(True))
        self.w.mac.going = 0, 0.01
        told: list[Wheels] = []
        for _ in range(20):
            self.w.run(500)
            told = self.w.got(Wheels)[-1:]
            if told and told[0].state == "run":
                break
            self.w.mac.say(Eyes(Eye.RIGHT))
        else:
            raise AssertionError(f"he won't set off: {told}")
        self.w.run(1000)
        self.w.mac.heard.clear()

    @property
    def pose(self) -> tuple[float, float, float]:
        """Where he really is, in m."""
        x, y, heading = self.w.pose()
        return (x + BEGIN[0]) / 1000, (y + BEGIN[1]) / 1000, heading

    def _as_the_gyro_has_it(self) -> tuple[float, float, float]:
        x, y, heading = self.w.pose()
        drifted = math.radians(self.hard.drift) * self.w.ms / 60_000
        return x, y, heading * (1 + self.hard.scale) + drifted

    def make_it_hard(self) -> None:
        h, now = self.hard, self.w.clock()
        x, y, _ = self.w.pose()
        rug = any(a < x < b and c < y < d for a, b, c, d in RUGS)
        assert self.w.pico
        self.w.pico.set("slip_left", h.slip if rug else 0)
        self.w.pico.set("slip_right", h.slip + h.uneven if rug else 0)
        if h.gap and (now > self._gap[1] or self._gap[0] == math.inf):
            begins = now + self.random.expovariate(1 / h.every)
            self._gap = begins, begins + self.random.uniform(0.05, h.gap)
        self.w.net.stalled = self._gap[0] <= now < self._gap[1]

    def by_hand(self, x: float, y: float) -> bool:
        """Drive towards there, in mm, as a person would who sees him. There yet?"""
        px, py, heading = self.pose
        dx, dy = x / 1000 - px, y / 1000 - py
        if math.hypot(dx, dy) < 0.08:
            return True
        off = math.remainder(math.atan2(dy, dx) - heading, math.tau)
        speed = 0.0 if abs(off) > 0.5 else FASTEST * math.cos(off)
        self.w.mac.going = 1000 * speed, max(-0.9, min(0.9, 2 * off))
        return False


class Way(Hardly):
    """`bridge` is called with where to listen, and has to start interface/way/."""

    def __init__(
        self,
        seed: int,
        path: Path,
        bridge: Callable[[Path], None],
        hard: Hard = EASY,
        door: float = DOOR,
    ) -> None:
        super().__init__(seed, hard, door)
        self.odometry = Odometry()
        self.turns = Turns(self.odometry)
        self.wanted = 0.0, 0.0  # by navigation, m/s and radians a second
        self.wanted_at = -math.inf
        self.on_map = OnTheMap(self.odometry)
        self.done = ""  # how the last trip ended, by its own account
        self.told: Wheels | None = None
        self._moved_at = 0.0
        self._last: tuple[float, float, float] | None = None
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(str(path))
            s.listen(1)
            s.settimeout(30)
            bridge(path)
            self.line, _ = s.accept()
        self.line.setblocking(False)
        self._unread = b""
        self.sent = 0
        self.last: Scan | None = None
        self.tell(lidar=[x / 1000 for x in LIDAR])

    def tell(self, **what: object) -> None:
        self.line.setblocking(True)
        # inf isn't JSON, but Python's writes and reads it.
        self.line.sendall(json.dumps(what).encode() + b"\n")
        self.line.setblocking(False)

    @property
    def thinks(self) -> Place | None:
        """Where he is on the map, by his own account."""
        return self.on_map.place(self.odometry.newest)

    def step(self, ms: int = 10) -> None:
        self.make_it_hard()
        self.w.run(ms)
        heard, self.w.mac.heard = self.w.mac.heard, []
        for m in heard:
            match m:
                case Gyro():
                    self.odometry.gyro(m)
                case Slice():
                    self.turns.add(m)
                case Wheels():
                    self._wheels(m)
                case _:
                    pass
        self.tell(clock=self.w.clock())
        self._hear()

    def _wheels(self, m: Wheels) -> None:
        self.told = m
        p, was = self.odometry.wheels(m), self._last
        speed = (m.speed[0] + m.speed[1]) / 2000
        turn = (p.heading - was[2]) / (p.at - was[0]) if was and p.at > was[0] else 0.0
        self._last = p.at, 0.0, p.heading
        self.tell(odom=[p.at, p.x, p.y, p.heading, speed, turn])
        for scan in self.turns.ready():
            self.tell(scan=[scan.at, scan.far])
            self.tell(cut=[scan.at, scan.far])  # this one judges nothing
            self.sent += 1
            self.last = scan

    def _hear(self) -> None:
        try:
            self._unread += self.line.recv(1 << 16)
        except BlockingIOError:
            return
        *whole, self._unread = self._unread.split(b"\n")
        for one in whole:
            match json.loads(one):
                case {"go": [speed, turn]}:
                    self.wanted = speed, turn
                    self.wanted_at = self.w.clock()
                case {"at": [at, x, y, heading]}:
                    self.on_map.told(Place(at, x, y, heading))
                case {"ready": _} | {"tries": _}:
                    pass  # this one reads the manager's log
                case {"done": how}:
                    self.done = how
                case what:
                    raise ValueError(f"what's {what}?")

    def obey(self) -> None:
        """Pass on what navigation wants, if it's fresh."""
        fresh = self.w.clock() - self.wanted_at < QUIET
        speed, turn = self.wanted if fresh else (0.0, 0.0)
        now = self.w.clock()
        if speed or turn:
            self._moved_at = now
        elif (still := now - self._moved_at) > GLANCE:
            # Waiting for somebody, say. After 20 s he'd no longer be out, his lidar
            # would stop, and he'd be lost. So he looks a little to each side.
            turn = 0.3 if still < GLANCE + 0.7 else -0.3
            if still > GLANCE + 1.4:
                self._moved_at, turn = now, 0.0
        self.w.mac.going = 1000 * speed, turn
        self._open_an_eye()

    def look_round(self) -> None:
        """Left and right on the spot, while he finds himself on the map. If he stood
        still for 20 s he wouldn't be out any more, and his lidar would stop."""
        self.w.mac.going = 0, 0.4 if self.w.clock() % 8 < 4 else -0.4
        self._open_an_eye()

    def _open_an_eye(self) -> None:
        if self.told and self.told.waits == "his eyes are dark":
            self.w.mac.say(Eyes(Eye.RIGHT))


class Surprises:
    """What isn't on his map: a chair that somebody has moved, and somebody who walks up
    and down the hall. They stop for him when he's close, as people do, and after a
    while they turn back. If he has them boxed in at the end of the hall, they step past
    him in the end. Without that both waited for ever: he won't back into anybody."""

    WALKS = 700.0  # mm/s, slowly
    KEEPS = 900.0  # mm from his middle
    WAITS = 5000  # ms
    BOXED = 20_000  # ms
    FROM, TO, SIDE = -500.0, 7600.0, 330.0

    def __init__(self, way: Hardly) -> None:
        self._way, self._x, self._dir = way, self.TO, -1
        self._ms = self._walked = way.w.ms
        self._room = way.w.lidar.room
        self._room.put("chair_1", *chair(2150, 750 + 1650))
        self._room.put("chair_2", *chair(5100, 1000 + 150))

    @property
    def where(self) -> str:
        """Where they stand, as he'd say it."""
        x, y, heading = self._way.w.pose()
        dx, dy = self._x - x, self.SIDE - y
        angle = math.degrees(math.remainder(math.atan2(dy, dx) - heading, math.tau))
        return f"{math.hypot(dx, dy):.0f} mm off, {angle:.0f} degrees to his left"

    def step(self) -> None:
        if self._way.w.ms - self._ms < 100:
            return
        gone, self._ms = self._way.w.ms - self._ms, self._way.w.ms
        x, y, _ = self._way.w.pose()
        new = self._x + self._dir * self.WALKS * gone / 1000
        if math.hypot(new - x, self.SIDE - y) < self.KEEPS:
            if abs(new - x) < abs(self._x - x):
                still = self._ms - self._walked
                if still > self.BOXED:
                    self._x += math.copysign(2 * self.KEEPS, x - self._x)
                    self._walked = self._ms
                elif still > self.WAITS:
                    self._dir = -self._dir
                return  # waits for him to pass
        if not self.FROM < new < self.TO:
            self._dir = -self._dir
            return
        self._x, self._walked = new, self._ms
        ahead = 120 * math.sin(self._ms / 200)
        self._room.put(
            "somebody",
            Leg(new + ahead, self.SIDE - 80, 60, 0, 900),
            Leg(new - ahead, self.SIDE + 80, 60, 0, 900),
        )


class Pace:
    """Keeps a simulation to so many times real time, so that ROS 2 can follow."""

    def __init__(self, times: float, clock: Callable[[], float]) -> None:
        self.times, self._clock = times, clock
        self._began, self._from = time.monotonic(), clock()

    def wait(self) -> None:
        due = self._began + (self._clock() - self._from) / self.times
        time.sleep(max(0.0, due - time.monotonic()))
