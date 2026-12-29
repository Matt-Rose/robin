"""How his two programs on the Pi talk: the main one, and drive.py, which alone has the
safety controller's port.

Each has a Unix socket that takes whole packets. Neither waits for the other, or
notices if it restarts. What isn't fetched in time is lost, and there's soon another.

    drive.py to the main program:  when, and how many bytes the Pico said; those, as
                                   they came; then messages of wire.py, about what's
                                   around him
    the main program to drive.py:  one message of wire.py
"""

import socket
import struct
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol as Interface

from robin.body.wire import (
    Around,
    BadMessage,
    Decoder,
    Devices,
    Driving,
    Gyro,
    InFront,
    Message,
    Permit,
    Slice,
    encode,
)
from robin.safety_link import Ahead, Part, Protocol, Status

# Each in the folder that systemd makes for that program, and removes with it.
# s that a Drive or a Permit lasts. He has to stand still 0.5 s after the last one, and
# the simulator's wheels need up to 0.15 after they're told 0. Whether the Wi-Fi is good
# enough for this is a guess, until it's measured where he'll live.
LASTS = 0.28
NEWS = Path("/run/robin/news")
ORDERS = Path("/run/robin-drive/orders")
WHEN = struct.Struct("<dH")
LATE = 0.5  # s. What's in front of him is worth nothing after that
MOST = 1024  # bytes of either kind in one packet. A Mac takes 2,048 in all


class Post(Interface):
    def send(self, packet: bytes, /) -> None: ...  # lost if nobody is there
    def read(self) -> list[bytes]: ...


class Socket:
    def __init__(self, mine: Path, theirs: Path) -> None:
        self._theirs = str(theirs)
        mine.unlink(missing_ok=True)  # from before a crash
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self._socket.setblocking(False)
        self._socket.bind(str(mine))

    def send(self, packet: bytes, /) -> None:
        try:
            self._socket.sendto(packet, self._theirs)
        except OSError:
            pass  # it isn't running, or is far behind

    def read(self) -> list[bytes]:
        found: list[bytes] = []
        try:
            while True:
                found.append(self._socket.recv(1 << 16))
        except OSError:
            return found

    def close(self) -> None:
        self._socket.close()


def tell(
    post: Post, now: float, said: bytes, around: Sequence[Around | Devices] = ()
) -> None:
    """From drive.py. With nothing new at all, it says that drive.py is alive."""
    packets = [said[i : i + MOST] for i in range(0, max(len(said), 1), MOST)]
    packets = [WHEN.pack(now, len(p)) + p for p in packets]
    room = MOST
    for m in map(encode, around):
        if len(m) > room:
            packets.append(WHEN.pack(now, 0))
            room = MOST
        packets[-1] += m
        room -= len(m)
    for p in packets:
        post.send(p)


def orders(post: Post) -> list[Message]:
    """For drive.py."""
    found: list[Message] = []
    for packet in post.read():
        try:
            found += Decoder().feed(packet)
        except BadMessage:
            pass  # from another version of the main program, which is about to go
    return found


class PicoClock:
    """When something was so on the Pi's clock, from the Pico's. What it says may be
    read late, because drive.py looks only every 19 ms, but never early. So the
    promptest of the last few sets the time for all."""

    def __init__(self) -> None:
        self._began: deque[float] = deque(maxlen=50)  # about 1 s of its reports

    def at(self, came: float, uptime_ms: int) -> float:
        """Long ago, if it has just restarted, until those have been replaced."""
        self._began.append(came - uptime_ms / 1000)
        return min(self._began) + uptime_ms / 1000


class Reins(Protocol):
    """What the main program has instead of the port: the same status, and orders. And
    what's around him. His lidar and gyro have no more to do with the Pico than that,
    but his depth sensors are the Pico's."""

    def __init__(self, post: Post, clock: Callable[[], float]) -> None:
        super().__init__(clock)
        self._post = post
        self.alive = clock()  # when drive.py last said anything
        self.at = 0.0  # when the latest status came out of the port
        self.around: list[Around] = []  # at the last poll
        self._its_clock = PicoClock()
        self._looked: dict[Part, Ahead] = {}  # what has been told of self.ahead
        self.devices: Devices | None = None  # not known yet

    def poll(self) -> list[Status]:
        found: list[Status] = []
        self.around = []
        for packet in self._post.read():
            at, size = WHEN.unpack_from(packet)
            self.alive = self._clock()
            if new := self.feed(packet[WHEN.size : WHEN.size + size]):
                self.at = at
                found += new
                for s in new:
                    self._its_clock.at(at, s.uptime_ms)
            self._look_ahead(at)
            for m in Decoder().feed(packet[WHEN.size + size :]):
                if isinstance(m, Slice | Gyro):
                    self.around.append(m)
                elif isinstance(m, Devices):
                    self.devices = m
        return found

    def _look_ahead(self, came: float) -> None:
        for sensor, seen in self.ahead.items():
            if seen is self._looked.get(sensor):
                continue
            self._looked[sensor] = seen
            at = self._its_clock.at(came, seen.uptime_ms)
            if came - at < LATE:
                self.around.append(InFront(at, sensor is Part.DEPTH_UP, seen.columns))

    def say(self, m: Driving | Permit) -> None:
        self._post.send(encode(m))
