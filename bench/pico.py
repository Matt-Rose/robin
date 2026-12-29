"""The Mac's side of the link to the bench Pico. The other side is core/bench.cpp, which
has the last word on whether the supply reaches the bench."""

import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag

from bench import BenchError
from bench.supply import Port
from robin.safety_link import decode, encode

VERSION = 4
COMMAND, STATE, SAMPLES, EVENTS, PROFILE = 0x11, 0x12, 0x13, 0x14, 0x15
SAMPLE_US = 100


class Output(IntFlag):
    """The robot's inputs. Set means healthy. Clear, the default, stops the robot."""

    STOP_RELEASED = 1
    LEFT_RELEASED = 2
    RIGHT_RELEASED = 4
    CHARGER_PIN_CLEAR = 8
    CHARGER_WIRE_CLEAR = 16
    COIL_CONTACT = 32
    RUNNING = 64  # clear: the safety Pico is held in reset
    TIMING_CHECK = 128


HEALTHY = Output(0x7F)


class Flag(IntFlag):
    LINK_UP = 1
    POWER = 2
    PERMITTED = 4
    BUTTON = 8
    NEEDS_OFF = 16
    OVER = 32  # it cut the power because the voltage was over the profile's trip level
    HELD = 64  # it's braking the motor by its own decision
    PULSES = 128  # it's making the relay's pulse, and not the safety Pico


class Pulse(IntEnum):
    """What the bench Pico does with the relay's pulse. It drives that line only while
    it holds the safety Pico in reset."""

    LISTEN = 0
    PULSING = 1
    LOW = 2
    HIGH = 3


class Turn(IntEnum):
    """What the bench Pico tells a motor that's alone on the bench."""

    NOTHING = 0
    ASK = 1  # how it is. It answers, and nothing about it changes
    SPEED = 2
    BRAKE = 3


class Kind(IntEnum):
    PULSE = 0  # GP15's level
    TO_MOTORS = 1  # a byte on the motors' line, stamped at its start
    FROM_MOTORS = 2


@dataclass(frozen=True)
class Profile:
    index: int
    max_volts: float
    max_amps: float
    trip_volts: float  # what a person sets on the supply's panel
    needs_press: bool


@dataclass(frozen=True)
class Motor:
    """What a motor alone on the bench last said."""

    rpm: int
    mode: int  # 0: nothing yet, since this batch began. 2: its speed loop
    errors: int  # every error bit that it has shown, in this batch
    at: int  # where in its turn it is, 0 to 255
    age: int  # ms since it spoke. 255: that or more
    ma: int  # what it says turns it. Not the supply's current


@dataclass(frozen=True)
class State:
    seq: int
    flags: Flag
    batch: int
    dropped: int
    motor: Motor


@dataclass
class Recording:
    """Times are seconds on the bench Pico's clock."""

    samples: list[tuple[float, tuple[int, int, int]]] = field(
        default_factory=list[tuple[float, tuple[int, int, int]]]
    )
    events: list[tuple[float, Kind, int]] = field(
        default_factory=list[tuple[float, Kind, int]]
    )


class BenchPico:
    def __init__(self, port: Port, clock: Callable[[], float]) -> None:
        self._port, self._clock = port, clock
        self.profiles: dict[str, Profile] = {}
        self.state: State | None = None
        self.heard = -1e9
        self.recording: Recording | None = None
        self.profile, self.batch = 0xFF, 0
        self.power = False
        self.outputs = Output(0)
        self.turn, self.rpm = Turn.NOTHING, 0
        self.driven = False  # a motor alone has been asked to turn
        self.pulse = Pulse.LISTEN
        self._expected = 0  # profiles, once it has said how many
        self._seq = 0
        self._buffer = bytearray()
        self._wraps, self._last_us = 0, 0

    @property
    def ready(self) -> bool:
        return 0 < self._expected == len(self.profiles) and self.state is not None

    def motor(self, turn: Turn, rpm: int = 0) -> None:
        self.turn, self.rpm = turn, rpm
        self.driven = self.driven or turn is Turn.SPEED
        self.send()

    def send(self) -> None:
        self._seq = (self._seq + 1) & 0xFFFF
        flags = self.power | (self.recording is not None) << 1
        self._port.write(
            encode(
                struct.pack(
                    "<BBHBBBBBhB",
                    COMMAND,
                    VERSION,
                    self._seq,
                    self.profile,
                    flags,
                    self.batch,
                    self.outputs,
                    self.turn,
                    self.rpm,
                    self.pulse,
                )
            )
        )

    def poll(self) -> None:
        while data := self._port.read(65536):
            self._buffer += data
        *packets, rest = self._buffer.split(b"\0")
        self._buffer = bytearray(rest[-256:])
        for packet in packets:
            if packet and (p := decode(bytes(packet))):
                self._take(p)

    def _seconds(self, us: int) -> float:
        """The Pico counts microseconds in 32 bits, which last 71 minutes."""
        if us < self._last_us - (1 << 31):
            self._wraps += 1
        elif us > self._last_us + (1 << 31) and self._wraps:
            return (us + (self._wraps - 1 << 32)) / 1e6  # from just before it wrapped
        self._last_us = us
        return (us + (self._wraps << 32)) / 1e6

    def _take(self, p: bytes) -> None:
        if p[0] in (STATE, PROFILE) and p[1] != VERSION:
            raise BenchError(f"the bench Pico speaks version {p[1]}, not {VERSION}")
        if p[0] == STATE:
            _, _, seq, flags, _, batch, _, dropped, _, *motor = struct.unpack(
                "<BBHBBBBHIhBBBBh", p
            )
            self.state, self.heard = (
                State(seq, Flag(flags), batch, dropped, Motor(*motor)),
                self._clock(),
            )
        elif p[0] == PROFILE:
            index, self._expected, volts, amps, trip, press = struct.unpack(
                "<BBHHHB", p[2:11]
            )
            self.profiles[p[11:].decode()] = Profile(
                index, volts / 1000, amps / 1000, trip / 1000, bool(press)
            )
        elif p[0] == SAMPLES and self.recording is not None:
            start = self._seconds(int.from_bytes(p[2:6], "little"))
            for i in range(p[1]):
                three = struct.unpack_from("<HHH", p, 6 + 6 * i)
                self.recording.samples.append((start + i * SAMPLE_US / 1e6, three))
        elif p[0] == EVENTS and self.recording is not None:
            for i in range(p[1]):
                us, kind, value = struct.unpack_from("<IBB", p, 2 + 6 * i)
                self.recording.events.append((self._seconds(us), Kind(kind), value))
