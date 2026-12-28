"""A made-up room, with a pretend lidar and a pretend gyro in it that speak the real
ones' languages. The lidar's is written from the maker's protocol and not from lidar.py,
so that the two can disagree."""

import math
import random
import struct
from collections.abc import Callable
from dataclasses import dataclass, field

from room import Leg, Room, Wall as RoomWall, first

type Pose = tuple[float, float, float]  # mm, mm, radians. Of him, not of the lidar
type Wall = tuple[float, float, float, float]

PLACE = -92.0, 0.0  # the lidar's middle on him. HARDWARE.md, "Pi 5 header"
HEIGHT = 186.0  # it sees only what is this far above the floor
ARCS = ((56, 64), (-64, -53), (177, 180), (-180, -177))  # what his struts hide


def ray(walls: list[Wall], x: float, y: float, angle: float) -> float:
    """mm to the nearest wall, or inf."""
    ux, uy = math.cos(angle), math.sin(angle)
    nearest = math.inf
    for x1, y1, x2, y2 in walls:
        ex, ey = x2 - x1, y2 - y1
        across = ux * ey - uy * ex
        if across:
            far = ((x1 - x) * ey - (y1 - y) * ex) / across
            if 0 < far < nearest and 0 <= ((x1 - x) * uy - (y1 - y) * ux) / across <= 1:
                nearest = far
    return nearest


def walls_of(room: Room) -> list[Wall]:
    return [
        (w.x1, w.y1, w.x2, w.y2) for w in room.at(HEIGHT) if isinstance(w, RoomWall)
    ]


ROOM = walls_of(first())


def ray_to_legs(legs: list[Leg], x: float, y: float, angle: float) -> float:
    """The same as ray(), for what's round. 0 inside one."""
    ux, uy = math.cos(angle), math.sin(angle)
    nearest = math.inf
    for leg in legs:
        dx, dy = leg.x - x, leg.y - y
        if math.hypot(dx, dy) <= leg.radius:
            return 0
        along, aside = dx * ux + dy * uy, dx * uy - dy * ux
        if along > 0 and abs(aside) < leg.radius:
            nearest = min(nearest, along - math.sqrt(leg.radius**2 - aside**2))
    return nearest


def _xor(data: bytes) -> int:
    found = 0
    for x in data:
        found ^= x
    return found


@dataclass
class PretendLidar:
    """step() it once a millisecond."""

    pose: Callable[[], Pose]
    room: Room = field(default_factory=first)
    front: float = 0  # degrees, clockwise from its own 0 to his front
    seed: int = 0
    deaf: bool = False  # the wire to it is broken
    dumb: bool = False  # the wire from it is
    stalled: bool = False  # its motor can't turn
    broken: bool = False  # it protects itself, and says so
    forgets: int = 0  # questions about its health that it leaves unanswered
    mumbles: int = 0  # and about its ways to scan
    drops: int = 0  # whole packets of readings that never arrive
    plain: bool = False  # it has no dense way to scan
    damaged: float = 0  # the share of bytes that arrive wrong
    lost: float = 0  # the share that don't
    glass: float = 0  # the share of readings of which nothing comes back
    turning: bool = False
    speed: float = 0  # turns a second

    def __post_init__(self) -> None:
        self.random = random.Random(self.seed)
        self._heard = bytearray()
        self._out: list[tuple[int, bytes]] = []  # when, in ms
        self._ms = 0
        self._look()
        self._angle = self.random.uniform(0, 360)  # clockwise from its 0
        self._packet: list[int] = []
        self._start = 0.0
        self._fresh = True
        self.asleep_until = 0  # after a reset
        self.commands: list[int] = []  # that it understood

    # ---- its port ----

    def read(self, size: int = 4096, /) -> bytes:
        found = bytearray()
        while self._out and self._out[0][0] <= self._ms:
            found += self._out.pop(0)[1]
        return bytes(found)

    def write(self, data: bytes, /) -> None:
        if self.deaf or self._ms < self.asleep_until:
            return
        self._heard += data
        while len(self._heard) >= 2:
            if self._heard[0] != 0xA5:
                del self._heard[0]
                continue
            command, payload = self._heard[1], b""
            if command & 0x80:
                if len(self._heard) < 3 or len(self._heard) < self._heard[2] + 4:
                    return
                end = self._heard[2] + 4
                whole, self._heard = bytes(self._heard[:end]), self._heard[end:]
                if _xor(whole):
                    continue
                payload = whole[3:-1]
            else:
                del self._heard[:2]
            self._obey(command, payload)

    def _say(self, data: bytes) -> None:
        if self.dumb:
            return
        rough = bytearray()
        for x in data:
            if self.random.random() < self.lost:
                continue
            if self.random.random() < self.damaged:
                x ^= 1 << self.random.randrange(8)
            rough.append(x)
        self._out.append((self._ms + 2, bytes(rough)))

    def _answer(self, kind: int, data: bytes) -> None:
        self._say(b"\xa5\x5a" + struct.pack("<I", len(data)) + bytes([kind]) + data)

    def _obey(self, command: int, payload: bytes) -> None:
        self.commands.append(command)
        scanning = self.turning
        match command:
            case 0x25:
                self.turning = False
            case 0x40:
                self.turning, self.asleep_until = False, self._ms + 500
            case 0x52 if self.forgets:
                self.forgets -= 1
            case 0x52 if not scanning:
                self._answer(0x06, bytes([2 if self.broken else 0, 0, 0]))
            case 0x84 if self.mumbles:
                self.mumbles -= 1
            case 0x84 if not scanning:
                self._configuration(payload)
            case 0x82 if payload == b"\x01\0\0\0\0" and not self.broken:
                self.turning, self._fresh, self._packet = True, True, []
                self._say(b"\xa5\x5a\x54\0\0\x40\x85")
            case _:
                pass

    def _configuration(self, payload: bytes) -> None:
        """Two ways to scan: the plain one, and the dense."""
        [what] = struct.unpack("<I", payload[:4])
        mode = int.from_bytes(payload[4:6], "little")
        answer = {
            0x70: b"\x02\0",
            0x71: struct.pack("<I", 200 * 256),
            0x75: b"\x81" if mode == 0 or self.plain else b"\x85",
        }.get(what, b"")
        self._answer(0x20, payload[:4] + answer)

    # ---- its head ----

    def step(self) -> None:
        """1 ms: five readings."""
        self._ms += 1
        wanted = 10.0 if self.turning and not self.stalled else 0.0
        self.speed += max(-0.012, min(0.012, wanted - self.speed))
        if not self.turning or self._ms < self.asleep_until:
            return
        x, y, heading = self.pose()
        forwards, left = PLACE
        x += forwards * math.cos(heading) - left * math.sin(heading)
        y += forwards * math.sin(heading) + left * math.cos(heading)
        for _ in range(5):
            if not self._packet:
                self._start = self._angle
            self._packet.append(self._measure(x, y, heading))
            self._angle = (self._angle + self.speed * 360 / 5000) % 360
            if len(self._packet) == 40:
                self._send()

    def _look(self) -> None:
        self._seen = self.room, self.room.changes
        self._walls = walls_of(self.room)
        self._legs = [p for p in self.room.at(HEIGHT) if isinstance(p, Leg)]

    def _measure(self, x: float, y: float, heading: float) -> int:
        bearing = (self.front - self._angle + 180) % 360 - 180  # left is positive
        if any(a <= bearing <= b for a, b in ARCS):
            return 95  # his own strut
        if self.random.random() < self.glass:
            return 0
        if self._seen != (self.room, self.room.changes):
            self._look()
        angle = heading + math.radians(bearing)
        far = min(ray(self._walls, x, y, angle), ray_to_legs(self._legs, x, y, angle))
        if not 0 < far < 12_000:
            return 0  # nothing comes back, and nor does it with something over it
        return max(0, round(far + self.random.gauss(0, 5)))

    def _send(self) -> None:
        angle = round(self._start * 64) % (360 * 64) | self._fresh << 15
        body = struct.pack("<41H", angle, *self._packet)
        check = _xor(body)
        self._fresh, self._packet = False, []
        if self.drops:
            self.drops -= 1
            return
        self._say(bytes([0xA0 | check & 15, 0x50 | check >> 4]) + body)


@dataclass
class PretendGyro:
    """step() it once a millisecond. It says nothing until it's told to use its serial
    mode."""

    pose: Callable[[], Pose]
    speed: Callable[[], float] = lambda: 0  # his, in mm/s
    seed: int = 0
    dumb: bool = False
    left: int = 1  # -1: it counts to the right
    lost: float = 0  # the share of its messages that never arrive
    resets: int = 0

    def __post_init__(self) -> None:
        self.random = random.Random(self.seed)
        self._waiting = bytearray()
        self._index = 250
        self._ms = 0
        self._from: int | None = None  # when it begins to speak
        self._held = False
        self._was = 0.0

    def set(self, reset: bool, /) -> None:
        if self._held and not reset:
            self._from = self._ms + 300
            self.resets += 1
        self._held = reset
        if reset:
            self._from = None

    def read(self, size: int = 4096, /) -> bytes:
        found = bytes(self._waiting[:size])
        del self._waiting[:size]
        return found

    def write(self, data: bytes, /) -> None:
        raise AssertionError("nothing is wired to it")

    def step(self) -> None:
        self._ms += 1
        if self._ms % 10 or self._from is None or self._ms < self._from or self.dumb:
            return
        speed, was = self.speed(), self._was
        self._was = speed
        yaw = math.degrees(self.left * self.pose()[2]) + 179.9  # about to wrap round
        yaw = (yaw + self.random.gauss(0, 0.02) + 180) % 360 - 180
        ahead = (speed - was) * 100 / 9806.65
        angles = (round(100 * x) for x in (yaw, 0, 0))
        pulls = (round(1000 * x + self.random.gauss(0, 8)) for x in (ahead, 0, 1))
        self._index = (self._index + 1) % 256
        body = bytes([self._index]) + struct.pack("<6h", *angles, *pulls) + bytes(3)
        if self.random.random() >= self.lost:
            self._waiting += b"\xaa\xaa" + body + bytes([sum(body) % 256])
