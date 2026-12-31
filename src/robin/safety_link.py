"""Pi side of the safety controller's USB link.

    link = Link.open("/dev/ttyACM0")
    link.drive(left, right)      # mm/s at each wheel's rim. Call at 20 Hz or faster.
    link.status                  # latest Status, or None
    link.look()                  # if parked: ask what the depth sensors see. 20 Hz
    link.depth                   # latest Picture from each, by Part
    link.tell_ahead = True       # ask what's in front of him, driving or parked
    link.ahead                   # latest Ahead from each depth sensor, by Part

The Pico stops the robot if this goes quiet for 200 ms. That covers a crashed Pi, NOT
lost Wi-Fi: whatever calls drive() must itself stop calling it when the Mac goes quiet.

    python -m robin.safety_link /dev/ttyACM0     # live readout, sends nothing. On a
                                                 # Pi, stop his own program first
"""

import struct
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from typing import NamedTuple, Protocol as Interface

import serial

VERSION = 7


class State(IntEnum):
    PARKED = 0
    ARMING = 1
    RUN = 2
    STOPPED = 3


class Hazard(IntFlag):
    DROP_FL_OUTER = 1 << 0
    DROP_FL_INNER = 1 << 1
    DROP_FR_INNER = 1 << 2
    DROP_FR_OUTER = 1 << 3
    DROP_REAR_LEFT = 1 << 4
    DROP_REAR_RIGHT = 1 << 5
    DROP_WHEEL_LEFT = 1 << 6
    DROP_WHEEL_RIGHT = 1 << 7
    BUMP_LEFT = 1 << 8
    BUMP_RIGHT = 1 << 9
    STOP_BUTTON = 1 << 10
    CHARGER = 1 << 11
    LINK_LOST = 1 << 12
    FLOOR_SILENT = 1 << 13
    DEPTH_SILENT = 1 << 14
    MOTOR_SILENT = 1 << 15
    MOTOR_FAULT = 1 << 16
    RUNAWAY = 1 << 17
    LOOP_LATE = 1 << 18
    RECOVERY_SPENT = 1 << 19
    WATCHDOG = 1 << 20
    RELAY_STUCK = 1 << 21  # its contact is closed when it should be open
    RELAY_TIMING = 1 << 22  # it let go too soon or too late
    RELAY_UNSEEN = 1 << 23  # pulsed, and the motors' supply never came up
    RELAY_LOCKED = 1 << 24  # three bad ones running: switch the robot off and on
    PUSHING = 1 << 25  # with his tail, a side or a wheel, on what he can't move


DIRECTIONAL = Hazard(0x3FF)  # drops and bumps: can be acknowledged while still there


class Part(IntEnum):
    """Whatever he expects to hear from. Left and right are his own."""

    DROP_FL_OUTER = 0
    DROP_FL_INNER = 1
    DROP_FR_INNER = 2
    DROP_FR_OUTER = 3
    DROP_REAR_LEFT = 4
    DROP_REAR_RIGHT = 5
    DROP_WHEEL_LEFT = 6
    DROP_WHEEL_RIGHT = 7
    DEPTH_UP = 8  # the two in front, side by side: one looks up, the other down
    DEPTH_DOWN = 9
    BATTERY = 10  # its sensor
    MOTOR_LEFT = 11
    MOTOR_RIGHT = 12


class Fault(IntFlag):
    """Which part is at fault. Not what a person did: a bump or the stop button is only
    ever a hazard."""

    DROP_FL_OUTER_SILENT = 1 << Part.DROP_FL_OUTER
    DROP_FL_INNER_SILENT = 1 << Part.DROP_FL_INNER
    DROP_FR_INNER_SILENT = 1 << Part.DROP_FR_INNER
    DROP_FR_OUTER_SILENT = 1 << Part.DROP_FR_OUTER
    DROP_REAR_LEFT_SILENT = 1 << Part.DROP_REAR_LEFT
    DROP_REAR_RIGHT_SILENT = 1 << Part.DROP_REAR_RIGHT
    DROP_WHEEL_LEFT_SILENT = 1 << Part.DROP_WHEEL_LEFT
    DROP_WHEEL_RIGHT_SILENT = 1 << Part.DROP_WHEEL_RIGHT
    DEPTH_UP_SILENT = 1 << Part.DEPTH_UP
    DEPTH_DOWN_SILENT = 1 << Part.DEPTH_DOWN
    BATTERY_SILENT = 1 << Part.BATTERY
    MOTOR_LEFT_SILENT = 1 << Part.MOTOR_LEFT
    MOTOR_RIGHT_SILENT = 1 << Part.MOTOR_RIGHT
    MOTOR_LEFT_ERROR = 1 << 13  # motor_error says which, or it's in the wrong mode
    MOTOR_RIGHT_ERROR = 1 << 14
    MOTOR_LEFT_RUNAWAY = 1 << 15  # faster than it was told
    MOTOR_RIGHT_RUNAWAY = 1 << 16


class Battery(IntEnum):
    UNKNOWN = 0
    OK = 1
    LOW = 2
    EMPTY = 3


class Report(IntEnum):
    """How something only the Pi can see is doing. Shown on his back."""

    UNKNOWN = 0
    OK = 1
    TROUBLE = 2
    DOWN = 3


class Limit(IntFlag):
    SPEED = 1
    OBSTACLE = 2
    EDGE = 4
    RECOVER = 8  # an acknowledged drop or bump is still there
    OVERRULED = 16
    REMEMBERED = 32  # an obstacle out of view. Back straight away to look again
    EDGE_SEEN = 0x80


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def encode(payload: bytes) -> bytes:
    data = payload + struct.pack("<H", crc16(payload))
    return b"".join(bytes([len(run) + 1]) + run for run in data.split(b"\0")) + b"\0"


def decode(packet: bytes) -> bytes | None:
    """One packet without its trailing zero. None if damaged."""
    out, i = bytearray(), 0
    while i < len(packet):
        end = i + packet[i]
        if packet[i] == 0 or end > len(packet):
            return None
        out += packet[i + 1 : end]
        if end < len(packet):
            out.append(0)
        i = end
    payload, crc = bytes(out[:-2]), bytes(out[-2:])
    if not payload or crc16(payload) != int.from_bytes(crc, "little"):
        return None
    return payload


_STATUS = struct.Struct("<BBHIBBIIIBHHhhhhiiBBh8HBHhHHBI13BBhh")


@dataclass(frozen=True)
class Status:
    seq: int
    uptime_ms: int
    state: State
    stop_id: int  # what to acknowledge; 0 unless stopped
    hazards: Hazard  # present now
    causes: Hazard  # why it stopped
    tolerated: Hazard  # acknowledged but still there
    limits: Limit
    last_command: int
    rejected: int
    applied: tuple[int, int]  # mm/s being asked of the wheels
    measured: tuple[int, int]  # mm/s they report
    odometer: tuple[int, int]  # 32768 per turn, + forwards
    motor_error: tuple[int, int]
    # Nearest obstacle ahead of the bumper that the depth sensors see now, 4000 = clear.
    # Not where a remembered one is: with REMEMBERED in the limits this may say clear.
    clearance_mm: int
    floor_mm: tuple[int, ...]
    battery: Battery
    battery_mv: int  # smoothed over about 5 s
    battery_ma: int  # + flows out of the battery, - charges it
    relay_mv: int  # the motors' supply, after the relay's contact
    release_ms: int  # how long the relay last took to let go, 0 = not timed yet
    bad_releases: int  # badly timed, in a row
    faults: Fault  # now, or at any time since this stop began
    misses: tuple[int, ...]  # by Part, wrapping at 256. Protocol.missed adds them up
    boot: int  # another number after each restart, when the counts begin again
    motor_ma: tuple[int, int]  # what each motor works with, + pushes him forwards

    @classmethod
    def parse(cls, p: bytes) -> Status | None:
        if len(p) != _STATUS.size or p[0] != 2 or p[1] != VERSION:
            return None
        f = _STATUS.unpack(p)
        return cls(
            f[2],
            f[3],
            State(f[4]),
            f[5],
            Hazard(f[6]),
            Hazard(f[7]),
            Hazard(f[8]),
            Limit(f[9]),
            f[10],
            f[11],
            f[12:14],
            f[14:16],
            f[16:18],
            f[18:20],
            f[20],
            f[21:29],
            Battery(f[29]),
            f[30],
            f[31],
            f[32],
            f[33],
            f[34],
            Fault(f[35]),
            f[36:49],
            f[49],
            f[50:52],
        )

    @property
    def blocking(self) -> Hazard:
        """What has to go away before clear() can work."""
        return self.hazards & ~DIRECTIONAL


_ROW = struct.Struct("<BBBBB8H8H")

Grid = tuple[tuple[int, ...], ...]  # 8 rows of 8, mm


@dataclass(frozen=True)
class Picture:
    """What one depth sensor saw: mm, NO_ECHO or UNSURE."""

    NO_ECHO = 0
    UNSURE = 0xFFFF  # an echo that it doesn't trust

    number: int  # another for each new picture, wrapping at 256
    given: Grid  # as the sensor gave it
    used: Grid  # as the safety controller uses it: row 0 the top, column 0 his own left


class Place(NamedTuple):
    """mm, from the point on the floor midway between his driving wheels. His bumper's
    face is 88 ahead of that."""

    ahead: int
    left: int
    up: int


@dataclass(frozen=True)
class Column:
    """One of eight, about 5.5 degrees wide, of what a depth sensor sees."""

    # The nearest thing that he'd stop for, 40 to 480 mm above the floor.
    thing: Place | None
    # From here to there, along the middle of the column, the sensor looked at all of
    # its heights and saw nothing, and he remembers nothing there. DEPTH_DOWN also saw a
    # floor all the way. `up` is 0. None: not known, which isn't "shut".
    #
    # ONE OF THESE PROVES NOTHING. What's thinner than a tenth of its distance, such as
    # a table's top, can fall between two rows of zones. So a `thing` seen there lately
    # outweighs any number of these.
    open: tuple[Place, Place] | None


@dataclass(frozen=True)
class Ahead:
    """What one depth sensor's picture says, for finding the way. Never for stopping:
    the Pico does that by itself.

    DEPTH_UP looks from about 140 mm above the floor to 480, and DEPTH_DOWN from there
    down to 40. So a place is open for all of him only where both say so."""

    part: Part
    number: int  # another for each new picture, wrapping at 256
    uptime_ms: int  # when the Pico got it, as in Status. It was taken a little sooner
    columns: tuple[Column, ...]  # 8, his own left first

    @classmethod
    def parse(cls, p: bytes) -> Ahead | None:
        if len(p) != _AHEAD.size or p[0] != 4 or p[1] != VERSION:
            return None
        part, number, uptime, x0, y0, start, *rest = _AHEAD.unpack(p)[2:]
        columns: list[Column] = []
        for x, y, z, end, end_y in zip(*[iter(rest)] * 5, strict=True):
            at = round(y0 + (end_y - y0) * (start - x0) / (end - x0)) if end else 0
            columns.append(
                Column(
                    Place(x, y, z) if z else None,
                    (Place(start, at, 0), Place(end, end_y, 0)) if end else None,
                )
            )
        return cls(Part(part), number, uptime, tuple(columns))


# Its last 40: for each column the thing, or zeros, and how far it's open, or zeros.
# Before them, where the sensor is, and from where on anything can be open.
_AHEAD = struct.Struct("<BBBBI3h40h")


def _clip(speed: int) -> int:
    return max(-32000, min(32000, int(speed)))


class Protocol:
    """Bytes in, bytes out. No I/O, so the tests use it too."""

    # Reports go out of date by themselves, so a checker that dies can't leave a green
    # light. Claude's is long because it should come from real calls, or a free one such
    # as listing models when there haven't been any. Never pay to colour a light.
    GOOD_FOR = {"wifi": 10.0, "mac": 10.0, "claude": 900.0}  # seconds

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.status: Status | None = None
        # Readings that never came, since this started listening. Motors: only in RUN.
        self.missed = dict.fromkeys(Part, 0)
        # The latest from each depth sensor. It stays when a sensor goes quiet, so watch
        # its number, or status.faults.
        self.depth: dict[Part, Picture] = {}
        self._rows: list[tuple[int, ...]] = []  # of the picture that's arriving
        # Ask what's in front of him, with every command. The answers don't change how
        # he drives. Like the pictures, the last one stays when a sensor goes quiet.
        self.tell_ahead = False
        self.ahead: dict[Part, Ahead] = {}
        self._clock = clock
        self._reports: dict[str, tuple[Report, float]] = {}
        self._seq = 0
        self._buffer = bytearray()

    def report(self, **news: Report) -> None:
        """report(wifi=Report.OK, mac=Report.DOWN). Goes out with the next command."""
        for name, value in news.items():
            self._reports[name] = (Report(value), self._clock() + self.GOOD_FOR[name])

    def _health(self) -> int:
        bits = 0
        for i, name in enumerate(self.GOOD_FOR):
            value, until = self._reports.get(name, (Report.UNKNOWN, 0.0))
            if self._clock() < until:
                bits |= value << 2 * i
        return bits

    def command(
        self,
        left: int = 0,
        right: int = 0,
        enable: bool = True,
        ack: int = 0,
        overrule: bool = False,
        show_depth: bool = False,
    ) -> bytes:
        self._seq = (self._seq + 1) & 0xFFFF
        return encode(
            struct.pack(
                "<BBHBBhhB",
                1,
                VERSION,
                self._seq,
                enable | overrule << 1 | show_depth << 2 | self.tell_ahead << 3,
                ack,
                _clip(left),
                _clip(right),
                self._health(),
            )
        )

    def feed(self, data: bytes) -> list[Status]:
        self._buffer += data
        *packets, rest = self._buffer.split(b"\0")
        self._buffer = bytearray(rest[-256:])
        found: list[Status] = []
        for d in (decode(bytes(p)) for p in packets if p):
            if d is None:
                continue
            if s := Status.parse(d):
                self._add_misses(s)
                self.status = s
                found.append(s)
            elif a := Ahead.parse(d):
                self.ahead[a.part] = a
            elif len(d) == _ROW.size and d[0] == 3 and d[1] == VERSION:
                self._add_row(_ROW.unpack(d))
        return found

    def _add_row(self, row: tuple[int, ...]) -> None:
        """A picture counts once all its rows have come, in order."""
        part, number, at = row[2:5]
        if at == 0:
            self._rows = []
        elif len(self._rows) != at or self._rows[0][2:4] != (part, number):
            self._rows = []  # one was lost
            return
        self._rows.append(row)
        if at == 7:
            self.depth[Part(part)] = Picture(
                number,
                tuple(r[5:13] for r in self._rows),
                tuple(r[13:] for r in self._rows),
            )

    def _add_misses(self, s: Status) -> None:
        last = self.status
        if last is None:
            return
        restarted = s.boot != last.boot
        for part in Part:
            before = 0 if restarted else last.misses[part]
            self.missed[part] += (s.misses[part] - before) & 0xFF


class Port(Interface):
    def read(self, size: int, /) -> bytes: ...
    def write(self, data: bytes, /) -> object: ...


class Link(Protocol):
    def __init__(
        self,
        port: Port,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(clock)
        self._port = port
        self._sleep = sleep

    @classmethod
    def open(cls, path: str) -> Link:
        """Fails if another program has opened it this way. Two would each get only some
        of what the Pico says, and could both give orders to his wheels."""
        return cls(
            serial.Serial(path, 115200, timeout=0, write_timeout=0.05, exclusive=True)
        )

    def poll(self) -> list[Status]:
        return self.feed(self._port.read(4096))

    def drive(self, left: int, right: int) -> None:
        """Ask for wheel speeds. The first call powers the motors: send 0 until RUN."""
        self._port.write(self.command(left, right))
        self.poll()

    def park(self) -> None:
        """Brake and cut motor power.

        Keep calling this while idle, or the lights show the Pi as lost."""
        self._port.write(self.command(enable=False))
        self.poll()

    def look(self) -> None:
        """Like park(), and asks what both depth sensors see, for self.depth. It only
        answers while parked. For a person to check how they're fitted."""
        self._port.write(self.command(enable=False, show_depth=True))
        self.poll()

    def clear(self, overrule: bool = False) -> bool:
        """Acknowledge the current stop. Deliberate: decide it's right, then call this.

        A drop or bump may still be there. Then movement is slow, 300 mm at a time, and
        only straight back from it, unless overrule=True, which allows any direction.

        OVERRULE CAN DRIVE IT OVER A REAL EDGE. The sensors named in status.hazards are
        ignored until they clear, so look first: at the head camera, not just at these
        readings. Anything other than a drop or bump must have gone before either
        works.

        It clears the stop in self.status, and no other. False if something new comes up
        meanwhile: read the status again, and decide about that."""
        s = self.status
        if s is None or s.state != State.STOPPED or s.blocking:
            return False
        stop = s.stop_id
        deadline = time.monotonic() + 2.0  # the relay has to be seen to open first
        while time.monotonic() < deadline:
            if s.state != State.STOPPED:
                return True
            if s.stop_id != stop:
                return False
            self._port.write(self.command(enable=False, ack=stop, overrule=overrule))
            self._sleep(0.02)
            self.poll()
            s = self.status or s
        return False


def main() -> None:
    link = Link.open(sys.argv[1])
    while True:
        for s in link.poll()[-1:]:
            line = (
                f"{s.state.name:8} {s.battery_mv / 1000:.2f}V floor={s.floor_mm} "
                f"ahead={s.clearance_mm} wheels={s.measured} "
                f"relay={s.relay_mv / 1000:.1f}V let_go={s.release_ms}ms "
                f"now={s.hazards.name} because={s.causes.name} at_fault={s.faults.name}"
            )
            print(f"\x1b[2K\r{line}", end="", flush=True)
        time.sleep(0.1)


if __name__ == "__main__":
    main()
