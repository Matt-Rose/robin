"""His lidar, an RPLIDAR C1: what to tell it, and what it says. No ports, no files.

It's told to scan and to stop, and its motor follows: there's no other switch. So if the
program dies, something else has to tell it to stop: robin-drive.service runs

    python -m robin.body.lidar /etc/robin

Its "dense" mode is used and not the plain one, though they read equally often. Each
packet of 40 readings has a checksum there, and in the plain one a reading has nothing
but three bits to check it by. From the maker's "S&C series protocol", v2.8.

It counts clockwise from its own front, seen from above. Here left is positive.
"""

import struct
import sys
import time
import tomllib
from collections import deque
from collections.abc import Callable, Generator
from pathlib import Path

import serial

from robin.body.wire import HIMSELF, NOTHING, Slice
from robin.safety_link import Port

PORT = "/dev/ttyAMA2"  # UART2. A guess, until there's a Pi
BAUD = 460800
READINGS, SIZE = 40, 84  # in a packet, and its bytes
EACH = 0.0002  # s for a reading: 5,000 a second (maker). It's asked, to be exact
TURN = 0.1  # s (maker)
UNEVEN = 0.15  # by how much of that a turn may be fast or slow

SPIN_UP = 5.0  # s until the first packet, at most (guess)
SILENT = 0.5  # s without a good one, once they come
AGAIN = 2.0  # s between two tries, and between two questions while it stands still
ANSWERS = 0.3  # s for a question
TRIES = 3  # before it's said not to answer
SETTLES = 0.05  # s after STOP. The maker wants 0.01
COASTS = 1.0  # s after STOP until it's still (guess)
RESTARTS = 1.0  # s after RESET. The maker wants 0.5

STOP, RESET, HEALTH = b"\xa5\x25", b"\xa5\x40", b"\xa5\x52"
MODES, EACH_TAKES, SENDS = 0x70, 0x71, 0x75  # how many ways to scan, and about each
IS_HEALTH, IS_CONF, DENSE = 0x06, 0x20, 0x85  # kinds of answer
BROKEN = 2  # its health, when it has stopped to protect itself

# Degrees, left positive, from straight ahead: what his own struts hide, and 1.5 more on
# each side. HARDWARE.md, "Pi 5 header". From the model, until he's built.
STRUTS = ((54.5, 65.5), (-65.5, -51.5), (175.5, 184.5))
FAR = 12_000  # mm (maker)


def _sum(data: bytes | bytearray) -> int:
    found = 0
    for x in data:
        found ^= x
    return found


def request(command: int, payload: bytes) -> bytes:
    packet = bytes([0xA5, command, len(payload)]) + payload
    return packet + bytes([_sum(packet)])


def asks(what: int, mode: int | None = None) -> bytes:
    extra = b"" if mode is None else struct.pack("<H", mode)
    return request(0x84, struct.pack("<I", what) + extra)


def scan(mode: int) -> bytes:
    return request(0x82, bytes([mode, 0, 0, 0, 0]))


def descriptor(kind: int, size: int, many: bool = False) -> bytes:
    """What comes before each answer."""
    return b"\xa5\x5a" + struct.pack("<IB", size | many << 30, kind)


SCANS = descriptor(DENSE, SIZE, many=True)


def wrap(degrees: float) -> float:
    """-180 to 180."""
    return (degrees + 180) % 360 - 180


def hidden(degrees: float) -> bool:
    return any(a <= degrees <= b or a <= degrees + 360 <= b for a, b in STRUTS)


class Steady:
    """When things that are made evenly were made, from when they came. They may come
    late, because this program looks only every 20 ms, but never early. So the promptest
    of the last second sets the time for all."""

    def __init__(self, period: float, keeps: float = 1.0) -> None:
        self._period = period
        self._late: deque[float] = deque(maxlen=max(round(keeps / period), 1))
        self._n = 0

    def at(self, came: float, after: int = 1) -> float:
        """`after`: how many places after the last one that came."""
        self._n += after
        self._late.append(came - self._n * self._period)
        return min(self._late) + self._n * self._period

    def begin(self) -> None:
        self._late.clear()


class Packets:
    """Finds the packets in what arrives. A damaged or missing one is left out, and so
    is the one before it, whose angles only the next can tell."""

    def __init__(
        self, front: float = 0, each: float = EACH, whole: bool = False
    ) -> None:
        self._whole = whole  # his own struts too
        self._front = front  # degrees, clockwise, from its own 0 to his front
        self._each = each  # s
        self._step = 360 * READINGS * each / TURN  # degrees in a packet
        self._steady = Steady(READINGS * each)
        self._buffer = bytearray()
        self._last: tuple[float, float, list[int]] | None = None

    def feed(self, data: bytes, now: float) -> list[Slice]:
        """`now`: when the last of these bytes came, at the latest."""
        b = self._buffer
        b += data
        found: list[Slice] = []
        while len(b) >= SIZE:
            if (
                b[0] >> 4 != 0xA
                or b[1] >> 4 != 0x5
                or _sum(b[2:SIZE]) != (b[0] & 15 | (b[1] & 15) << 4)
            ):
                del b[0]
                self._last = None
                continue
            angle, *mm = struct.unpack_from(f"<{READINGS + 1}H", b, 2)
            del b[:SIZE]
            # The last reading was taken just before its packet left. The bytes after
            # it have taken their time as well.
            left = now - (len(b) + SIZE) * 10 / BAUD
            if made := self._add(left, (angle & 0x7FFF) / 64, bool(angle >> 15), mm):
                found.append(made)
        return found

    def _add(
        self, left: float, angle: float, fresh: bool, mm: list[int]
    ) -> Slice | None:
        """`fresh`: it says that its angles don't go on from the last."""
        last = None if fresh else self._last
        went = (angle - last[1]) % 360 if last else 0
        if abs(went - self._step) > UNEVEN * self._step:
            last = None  # one is missing between them, or the angle is wrong
        if last is None:
            self._steady.begin()
        ended = self._steady.at(left)
        self._last = ended - (READINGS - 1) * self._each, angle, mm
        if last is None:
            return None
        at, was, readings = last
        start, step = wrap(self._front - was), -went / READINGS
        kept = (
            HIMSELF
            if not self._whole and hidden(wrap(start + i * step))
            else x
            if x <= FAR
            else NOTHING
            for i, x in enumerate(readings)
        )
        return Slice(at, self._each, start, step, tuple(kept))


type Steps[T] = Generator[bytes, None, T]  # what to send, one after another


class Lidar:
    """Keeps it turning while it's wanted, and still when it isn't. Give it whatever has
    come and send what it says, at every tick."""

    def __init__(
        self, clock: Callable[[], float], front: float = 0, whole: bool = False
    ) -> None:
        self._clock, self._front, self._whole = clock, front, whole
        self._wanted = False
        self._buffer = bytearray()
        self._packets: Packets | None = None
        self._found: list[Slice] = []
        # When it was last told to stop. None: it's been told to scan, or won't listen.
        self._stopped_at: float | None = clock()
        self._heard = True  # it has answered since, so it did stop
        self._answers = self._works = self._scans = True
        self._quiet = False  # it was told to scan, and nothing good came
        self._steps = self._run()

    @property
    def fault(self) -> str:
        if not self._answers:
            return "silent"
        if not self._works:
            return "error"
        return "" if self._scans else "no readings"

    @property
    def turning(self) -> bool:
        """Or it may be. If it was scanning, and has said nothing since it was told to
        stop, it may never have heard that."""
        stopped = self._stopped_at
        return stopped is None or not self._heard or self._clock() < stopped + COASTS

    def tick(self, came: bytes, wanted: bool) -> tuple[bytes, list[Slice]]:
        self._wanted = wanted
        if self._packets:
            self._found = self._packets.feed(came, self._clock())
        else:
            self._found = []
            self._buffer += came
        return next(self._steps), self._found

    # ---- one step after another ----

    def _run(self) -> Steps[None]:
        while True:
            self._packets = None
            if self._stopped_at is None:
                self._stopped_at = self._clock()
            yield STOP
            yield from self._wait(SETTLES)
            while (yield from self._healthy()):
                if self._quiet:
                    self._scans = False  # only now, or it would seem to be two faults
                    yield from self._wait(AGAIN)
                if self._wanted:
                    yield from self._turn()
                    break
                yield from self._rest()
            else:
                self._quiet = False  # that's explained
                yield from self._wait(AGAIN)

    def _turn(self) -> Steps[None]:
        chosen = yield from self._choose()
        self._quiet = chosen is None
        if chosen and self._wanted:
            mode, each = chosen
            self._packets = Packets(self._front, each, self._whole)
            self._stopped_at, self._heard = None, False
            yield scan(mode)
            yield from self._scan()
            self._packets, self._stopped_at = None, self._clock()

    def _wait(self, seconds: float) -> Steps[None]:
        until = self._clock() + seconds
        while self._clock() < until:
            yield b""

    def _rest(self) -> Steps[None]:
        until = self._clock() + AGAIN
        while self._clock() < until and not self._wanted:
            yield b""

    def _ask(self, question: bytes, kind: int) -> Steps[bytes | None]:
        self._buffer.clear()
        yield question
        until = self._clock() + ANSWERS
        while self._clock() < until:
            at = self._buffer.find(b"\xa5\x5a")
            if at >= 0 and len(self._buffer) >= at + 7:
                size, its = struct.unpack_from("<IB", self._buffer, at + 2)
                size &= 0x3FFFFFFF
                if its != kind or size > 255:
                    del self._buffer[: at + 2]
                    continue
                if len(self._buffer) >= at + 7 + size:
                    return bytes(self._buffer[at + 7 : at + 7 + size])
            yield b""
        if len(self._buffer) >= SIZE:
            self._stopped_at = None  # it's still scanning
        return None

    def _healthy(self) -> Steps[bool]:
        answer = None
        for _ in range(TRIES):
            answer = yield from self._ask(HEALTH, IS_HEALTH)
            if answer and len(answer) == 3:
                break
        self._answers = answer is not None and len(answer) == 3
        if not answer or not self._answers:
            return False
        self._heard = True  # it doesn't answer while it scans
        self._works = answer[0] != BROKEN
        if not self._works:
            yield RESET
            yield from self._wait(RESTARTS)
        return self._works

    def _about(self, what: int, mode: int | None = None) -> Steps[bytes | None]:
        """The answer begins with the question."""
        for _ in range(TRIES):
            answer = yield from self._ask(asks(what, mode), IS_CONF)
            if answer and answer[:4] == struct.pack("<I", what):
                return answer[4:]
        return None

    def _choose(self) -> Steps[tuple[int, float] | None]:
        """The number of the way that's wanted, and how long each reading takes."""
        count = yield from self._about(MODES)
        if count is None or len(count) < 2:
            return None
        for mode in range(min(int.from_bytes(count[:2], "little"), 16)):
            sends = yield from self._about(SENDS, mode)
            if sends and sends[0] == DENSE:
                takes = yield from self._about(EACH_TAKES, mode)
                if takes is None or len(takes) != 4:
                    return None
                each = int.from_bytes(takes, "little") / 256e6
                if abs(each - EACH) > UNEVEN * EACH:
                    return None  # not a C1, or something is wrong with it
                return mode, each
        return None

    def _scan(self) -> Steps[None]:
        """Until it isn't wanted, or nothing good comes any more."""
        until = self._clock() + SPIN_UP
        while self._wanted:
            if self._found:
                self._scans, until = True, self._clock() + SILENT
            elif self._clock() >= until:
                self._quiet = True
                return
            yield b""


def stop(port: Port) -> None:
    """For when the program that turned it may have died. Twice, in case one is lost."""
    for _ in range(2):
        port.write(STOP)
        time.sleep(SETTLES)  # it has long gone out by then


if __name__ == "__main__":
    settings = tomllib.loads((Path(sys.argv[1]) / "robin.toml").read_text())
    if path := settings.get("lidar", PORT):
        with serial.Serial(path, BAUD, timeout=0, write_timeout=0.5) as its_port:
            stop(its_port)
