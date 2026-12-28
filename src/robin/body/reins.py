"""How his two programs on the Pi talk: the main one, and drive.py, which alone has the
safety controller's port.

Each has a Unix socket that takes whole packets. Neither waits for the other, or
notices if it restarts. What isn't fetched in time is lost, and there's soon another.

    drive.py to the main program:  8 bytes of when, then what the Pico said, as it came
    the main program to drive.py:  one message of wire.py
"""

import socket
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Protocol as Interface

from robin.body.wire import BadMessage, Decoder, Driving, Message, Permit, encode
from robin.safety_link import Protocol, Status

# Each in the folder that systemd makes for that program, and removes with it.
# s that a Drive or a Permit lasts. He has to stand still 0.5 s after the last one, and
# the simulator's wheels need up to 0.15 after they're told 0. Whether the Wi-Fi is good
# enough for this is a guess, until it's measured where he'll live.
LASTS = 0.28
NEWS = Path("/run/robin/news")
ORDERS = Path("/run/robin-drive/orders")
WHEN = struct.Struct("<d")
MOST = 1024  # bytes of the Pico's in one packet. A Mac takes 2,048 in all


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


def tell(post: Post, now: float, said: bytes) -> None:
    """From drive.py. With nothing new from the Pico, it says that drive.py is alive."""
    for i in range(0, max(len(said), 1), MOST):
        post.send(WHEN.pack(now) + said[i : i + MOST])


def orders(post: Post) -> list[Message]:
    """For drive.py."""
    found: list[Message] = []
    for packet in post.read():
        try:
            found += Decoder().feed(packet)
        except BadMessage:
            pass  # from another version of the main program, which is about to go
    return found


class Reins(Protocol):
    """What the main program has instead of the port: the same status, and orders."""

    def __init__(self, post: Post, clock: Callable[[], float]) -> None:
        super().__init__(clock)
        self._post = post
        self.alive = clock()  # when drive.py last said anything
        self.at = 0.0  # when the latest status came out of the port

    def poll(self) -> list[Status]:
        found: list[Status] = []
        for packet in self._post.read():
            [at] = WHEN.unpack_from(packet)
            self.alive = self._clock()
            if new := self.feed(packet[WHEN.size :]):
                self.at = at
                found += new
        return found

    def say(self, m: Driving | Permit) -> None:
        self._post.send(encode(m))
