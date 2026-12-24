"""Pi side of the head controller's serial link. Design: head-controller/README.md.

    link = HeadLink.open("/dev/ttyAMA4")
    link.send(Command(signs=Sign.EARS, lights=picture))   # about 25 times a second
    if link.confirmed(Sign.EARS):                         # asked again for every chunk
        ...                         # only now may sound leave the Pi

The head shows a face of its own if this goes quiet for 500 ms. A command always
carries the whole picture, so a lost one costs nothing.
"""

import struct
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from typing import Protocol as Interface

import serial

from robin.safety_link import decode, encode

VERSION = 1
LIGHTS = 24
# Where each starts in a picture, 8 lights long. Seen from in front of the robot, an eye
# starts at the top and goes clockwise. The mouth goes from his right to his left.
RIGHT_EYE, LEFT_EYE, MOUTH = 0, 8, 16
FRESH = 0.2  # s. An older status proves nothing about the lights now

type Rgb = tuple[int, int, int]
DARK: tuple[Rgb, ...] = ((0, 0, 0),) * LIGHTS


class Sign(IntFlag):
    """What people must be able to see. The board shows these over any picture."""

    EARS = 1  # sound goes to the Mac
    EYES = 2  # video goes to the Mac
    STILL_LEFT = 4  # a picture from the left eye goes to Claude
    STILL_RIGHT = 8


class Show(IntEnum):
    PICTURE = 0
    UPDATING = 1  # "don't switch off". Carries on without the Pi, for up to 30 minutes
    OWN_FACE = 255  # the board's: it can't hear the Pi. Can't be asked for


class State(IntEnum):
    NO_PI = 0
    AWAKE = 1
    RESTING = 2


class Joint(IntEnum):
    LIMP = 0
    CHECKING = 1
    HOLDING = 2
    MOVING = 3
    LET_GO = 4
    FAULT = 5


@dataclass(frozen=True)
class Command:
    """Angles are the head's, in degrees. Nod up, tilt left and turn left are +."""

    hold: bool = False
    rest: bool = False
    signs: Sign = Sign(0)
    ack: int = 0
    angle: tuple[float, float, float] = (0, 0, 0)  # nod, roll, turn
    speed: tuple[float, float, float] = (30, 30, 30)  # at most, degrees a second
    brow: tuple[int, int] = (0, 0)  # left, right, degrees from level
    show: Show = Show.PICTURE
    lights: Sequence[Rgb] = DARK


_COMMAND = struct.Struct("<BBHBBB3h3H2bB72B")
_STATUS = struct.Struct("<BBHIBBH3B3h3h3B3BBBBHHHH")


def _clip(x: float, low: int, high: int) -> int:
    return max(low, min(high, round(x)))


def pack(c: Command, seq: int) -> bytes:
    if len(c.lights) != LIGHTS:
        raise ValueError(f"{len(c.lights)} lights, not {LIGHTS}")
    if c.show not in (Show.PICTURE, Show.UPDATING):
        raise ValueError("the board shows its own face when it needs to")
    return _COMMAND.pack(
        0x21,
        VERSION,
        seq,
        c.hold | c.rest << 1,
        c.signs,
        c.ack,
        *(_clip(a * 100, -32000, 32000) for a in c.angle),
        *(_clip(v * 100, 0, 65000) for v in c.speed),
        *(_clip(b, -90, 90) for b in c.brow),
        c.show,
        *(_clip(x, 0, 255) for light in c.lights for x in light),
    )


@dataclass(frozen=True)
class Status:
    seq: int
    uptime_ms: int  # falls when the board has restarted
    state: State
    event: int  # what to acknowledge, 0 = nothing
    causes: int
    joints: tuple[Joint, ...]  # nod, roll, turn, here and below
    angle: tuple[float, ...]  # degrees, the head's
    current_ma: tuple[int, ...]
    temperature: tuple[int, ...]
    disturbed: tuple[int, ...]  # goes up when a joint may have been moved by hand
    clipped: bool
    dimmed: bool
    showing: Show
    signs: Sign  # the ones that the lights were last sent
    supply_mv: int  # 0 if it isn't wired
    last_command: int  # the one whose picture the lights were last sent
    rejected: int
    bus_errors: int

    @classmethod
    def parse(cls, p: bytes) -> Status | None:
        if len(p) != _STATUS.size or p[0] != 0x22 or p[1] != VERSION:
            return None
        f = _STATUS.unpack(p)
        try:
            return cls(
                f[2],
                f[3],
                State(f[4]),
                f[5],
                f[6],
                tuple(Joint(j) for j in f[7:10]),
                tuple(a / 100 for a in f[10:13]),
                f[13:16],
                f[16:19],
                f[19:22],
                bool(f[22] & 1),
                bool(f[22] & 2),
                Show(f[23]),
                Sign(f[24]),
                *f[25:29],
            )
        except ValueError:  # a state this program has never heard of
            return None


class HeadProtocol:
    """Bytes in, bytes out. No I/O, so the tests use it too."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.status: Status | None = None
        self._clock = clock
        self._heard_at = 0.0
        self._seq = 0
        self._last = Command()
        self._since: dict[Sign, int] = {}  # each sign now asked for, and since when
        self._buffer = bytearray()

    def command(self, c: Command) -> bytes:
        seq = (self._seq + 1) & 0xFFFF
        packet = encode(pack(c, seq))
        self._seq, self._last = seq, c
        self._since = {s: self._since.get(s, self._seq) for s in Sign if c.signs & s}
        return packet

    def feed(self, data: bytes) -> list[Status]:
        self._buffer += data
        *packets, rest = self._buffer.split(b"\0")
        self._buffer = bytearray(rest[-256:])
        found = [
            s
            for p in packets
            if p and (d := decode(bytes(p))) and (s := Status.parse(d))
        ]
        if found:
            self.status = found[-1]
            self._heard_at = self._clock()
        return found

    @property
    def fresh(self) -> Status | None:
        """The latest status, or None if it's too old to say what the head does now."""
        return self.status if self._clock() - self._heard_at < FRESH else None

    def confirmed(self, signs: Sign) -> bool:
        """Are all of these showing on the head now? If not, send nothing they
        stand for.

        Ask again for every piece of sound or video, at the place where it leaves
        the Pi. To stop, stop sending first, and then drop the sign."""
        s = self.fresh
        if s is None or not signs or s.signs & signs != signs:
            return False
        if self._last.show != Show.PICTURE:
            return False
        # A sign dropped and asked for again needs a new answer, not one on its way.
        return all(
            sign in self._since
            and (s.last_command - self._since[sign]) & 0xFFFF < 0x8000
            for sign in signs
        )

    @property
    def updating(self) -> bool:
        """Is the head saying "don't switch off"? Wait for this before an update."""
        s = self.fresh
        return s is not None and s.showing == Show.UPDATING == self._last.show


class Port(Interface):
    """What HeadLink needs of a serial port. test/head_sim.py has a fake one."""

    def read(self, size: int = 1, /) -> bytes: ...
    def write(self, data: bytes, /) -> int | None: ...


class HeadLink(HeadProtocol):
    def __init__(self, port: Port, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(clock)
        self._port = port

    @classmethod
    def open(cls, path: str) -> HeadLink:
        return cls(serial.Serial(path, 115200, timeout=0, write_timeout=0.05))

    def poll(self) -> list[Status]:
        return self.feed(self._port.read(4096))

    def send(self, c: Command) -> None:
        self._port.write(self.command(c))
        self.poll()
