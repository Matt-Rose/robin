"""Pi side of the head controller's serial link. Design: head-controller/README.md.

    link = HeadLink.open("/dev/ttyAMA4")
    link.send(Command(signs=Sign.EARS, lights=picture))   # about 25 times a second
    if link.confirmed(Sign.EARS):                         # asked again for every chunk
        ...                         # only now may sound leave the Pi

The head shows a face of its own if this goes quiet for 500 ms. A command always
carries the whole picture, so a lost one costs nothing.
"""

import random
import struct
import time
from collections import deque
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
FRESH = 0.3  # s. What the lights showed longer ago proves nothing about them now
SILENCE = 1.0  # s. Longer than this without a status, and anything may have happened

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


class Cause(IntFlag):
    """Why there's an event, and in which joint."""

    HELD_NOD = 1 << 0  # at its current limit: held, grabbed or jammed
    HELD_ROLL = 1 << 1
    HELD_TURN = 1 << 2
    ASTRAY_NOD = 1 << 3  # not where it was told to be
    ASTRAY_ROLL = 1 << 4
    ASTRAY_TURN = 1 << 5
    ERROR_NOD = 1 << 6  # the servo reported a fault, or switched itself off
    ERROR_ROLL = 1 << 7
    ERROR_TURN = 1 << 8
    LIMIT_NOD = 1 << 9  # the servo lost one of its limits, or wouldn't take it
    LIMIT_ROLL = 1 << 10
    LIMIT_TURN = 1 << 11
    SILENT_NOD = 1 << 12  # no answer
    SILENT_ROLL = 1 << 13
    SILENT_TURN = 1 << 14
    HOT = 1 << 15


@dataclass(frozen=True)
class Command:
    """Angles are the head's, in degrees. Nod up, tilt left and turn left are +.

    With neither `hold` nor `rest`, the neck stays as it is: holding still, or limp."""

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
    causes: Cause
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
                Cause(f[6]),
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

    def __init__(
        self, clock: Callable[[], float] = time.monotonic, first: int | None = None
    ) -> None:
        """`first` is the first command's number, for a test that has to repeat.

        Otherwise it's random. After a restart, the board may still be answering the
        program before this one, and its numbers mustn't be mistaken for ours."""
        self.status: Status | None = None  # the latest, however old
        self._clock = clock
        self._seq = (random.randrange(65536) if first is None else first) - 1
        self._sent: deque[tuple[int, float, Command]] = deque()  # the last FRESH s
        self._buffer = bytearray()
        self._checked: tuple[int, ...] | None = None
        self._heard = 0.0  # when the latest status was read

    def command(self, c: Command) -> bytes:
        seq = (self._seq + 1) & 0xFFFF
        packet = encode(pack(c, seq))
        self._seq = seq
        self._sent.append((seq, self._clock(), c))
        self._forget()
        return packet

    def _forget(self) -> None:
        while self._sent and self._clock() - self._sent[0][1] >= FRESH:
            self._sent.popleft()

    def feed(self, data: bytes) -> list[Status]:
        self._buffer += data
        *packets, rest = self._buffer.split(b"\0")
        self._buffer = bytearray(rest[-256:])
        found = [
            s
            for p in packets
            if p and (d := decode(bytes(p))) and (s := Status.parse(d))
        ]
        for s in found:
            # Has it restarted, or could it have in a silence? Then it counts afresh.
            on = s.uptime_ms - self.status.uptime_ms if self.status else 0
            if not 0 <= on <= SILENCE * 1000 or self._clock() - self._heard > SILENCE:
                self._checked = None
            self.status = s
            self._heard = self._clock()
        return found

    def _since_answered(self) -> list[Command]:
        """The command that the lights now show, and every one sent after it. Empty if
        that's too long ago to say what they show now.

        An answer's age counts from when its command was sent, not from when the answer
        was read. A status may have waited unread while this program was busy. And one
        read before a command was sent can't be the answer to it, whatever its number:
        the numbers come round again every 44 minutes."""
        self._forget()
        s, sent = self.status, list(self._sent)
        for i, (seq, at, _) in enumerate(sent):
            if s and s.last_command == seq and self._heard > at:
                return [c for _, _, c in sent[i:]]
        return []

    def confirmed(self, signs: Sign) -> bool:
        """Are all of these showing on the head now? If not, send nothing they
        stand for.

        Ask again for every piece of sound or video, at the place where it leaves
        the Pi. To stop, stop sending first, and then drop the sign."""
        s, commands = self.status, self._since_answered()
        if s is None or not commands or not signs or s.signs & signs != signs:
            return False
        # Asked for without a break: a sign dropped and wanted again needs a new answer.
        return all(
            c.show == Show.PICTURE and c.signs & signs == signs for c in commands
        )

    def checked(self) -> None:
        """Say that nod and roll have just been seen to be right, by a person or by the
        camera. Their rods can pop off, and the board can't tell."""
        if self.status:
            self._checked = self.status.disturbed[:2]

    @property
    def direction(self) -> tuple[float, ...] | None:
        """Where the head camera points: nod, roll, turn. None if any of it is in doubt,
        which is always until checked(), and again after any disturbance."""
        s = self.status
        if s is None or not self._since_answered() or s.disturbed[:2] != self._checked:
            return None
        if any(j not in (Joint.HOLDING, Joint.MOVING) for j in s.joints):
            return None
        return s.angle

    @property
    def updating(self) -> bool:
        """Is the head saying "don't switch off"? Wait for this before an update."""
        s, commands = self.status, self._since_answered()
        if s is None or not commands or s.showing != Show.UPDATING:
            return False
        return all(c.show == Show.UPDATING for c in commands)


class Port(Interface):
    """What HeadLink needs of a serial port. test/head_sim.py has a fake one."""

    def read(self, size: int = 1, /) -> bytes: ...
    def write(self, data: bytes, /) -> int | None: ...


class HeadLink(HeadProtocol):
    def __init__(
        self,
        port: Port,
        clock: Callable[[], float] = time.monotonic,
        first: int | None = None,
    ) -> None:
        super().__init__(clock, first)
        self._port = port

    @classmethod
    def open(cls, path: str) -> HeadLink:
        """Fails if another program has opened it this way. Two would each undo what the
        other asks for, the updating light included."""
        return cls(
            serial.Serial(path, 115200, timeout=0, write_timeout=0.05, exclusive=True)
        )

    def poll(self) -> list[Status]:
        return self.feed(self._port.read(4096))

    def send(self, c: Command) -> None:
        self._port.write(self.command(c))
        self.poll()
