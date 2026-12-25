"""Linux's own camera interface, and only what a USB camera needs of it.

Pictures come as the camera made them: nothing is decoded. The numbers and layouts are
from the kernel's videodev2.h, for 64-bit Linux. `Kernel` is handed in, so that tests
can pretend to be one. Every fault is an OSError.
"""

import errno
import fcntl
import mmap
import os
import select
import struct
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Protocol as Interface

type Size = tuple[int, int]

JPEG = int.from_bytes(b"MJPG", "little")

S_FMT = 0xC0D05605
REQBUFS = 0xC0145608
QUERYBUF = 0xC0585609
QBUF = 0xC058560F
DQBUF = 0xC0585611
STREAMON = 0x40045612
STREAMOFF = 0x40045613
S_CTRL = 0xC008561C
FRAMESIZES = 0xC02C564A
FOCUS_AUTO = 0x9A090C

_FORMAT = struct.Struct("<I4x3I188x")  # kind; width, height, how it's packed
_REQUEST = struct.Struct("<5I")
_BUFFER = struct.Struct("<5I4x2q16s2IQ2Ii4x")
_CONTROL = struct.Struct("<Ii")
_FRAMESIZE = struct.Struct("<5I24x")
_CAPTURE, _MAPPED = 1, 1  # what the buffers are for, and where they are
_DISCRETE = 1
_BAD, _MONOTONIC = 0x40, 0x2000  # a buffer's flags
_BUFFERS = 4


class Kernel(Interface):
    def cameras(self) -> dict[str, int]: ...  # path: changes if it's plugged in anew
    def open(self, path: str, /) -> int: ...
    def close(self, file: int, /) -> None: ...
    def ask(self, file: int, request: int, data: bytearray, /) -> None: ...
    def map(self, file: int, length: int, offset: int, /) -> Any: ...
    def wait(self, file: int, seconds: float, /) -> bool: ...  # is there something?


class Linux:
    """The real one."""

    def cameras(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for name in os.listdir("/dev"):
            if name.startswith("video") and name[5:].isdigit():
                with suppress(OSError):
                    found[f"/dev/{name}"] = os.stat(f"/dev/{name}").st_ctime_ns
        return found

    def open(self, path: str, /) -> int:
        return os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)

    def close(self, file: int, /) -> None:
        os.close(file)

    def ask(self, file: int, request: int, data: bytearray, /) -> None:
        fcntl.ioctl(file, request, data)

    def map(self, file: int, length: int, offset: int, /) -> Any:
        # Otherwise Python keeps a copy of the file, and the camera stays open.
        return mmap.mmap(
            file, length, mmap.MAP_SHARED, mmap.PROT_READ, offset=offset, trackfd=False
        )

    def wait(self, file: int, seconds: float, /) -> bool:
        poll = select.poll()
        poll.register(file, select.POLLIN)
        return bool(poll.poll(seconds * 1000))


@dataclass(frozen=True)
class Frame:
    jpeg: bytes  # empty if it was damaged on its way
    stamp: float  # s, on time.monotonic()'s clock. See eyes.py for what it means


def sizes(kernel: Kernel, path: str, packed: int = JPEG) -> set[Size]:
    """Which sizes this camera can make, packed like that. A camera also has a second
    entry in /dev, for notes about its pictures. That one has none."""
    file = kernel.open(path)
    try:
        found: set[Size] = set()
        for i in range(200):
            data = bytearray(_FRAMESIZE.pack(i, packed, 0, 0, 0))
            try:
                kernel.ask(file, FRAMESIZES, data)
            except OSError as e:
                if e.errno in (errno.EINVAL, errno.ENOTTY):  # no more, or none at all
                    break
                raise  # it may answer the next time
            _, _, kind, wide, high = _FRAMESIZE.unpack(data)
            if kind == _DISCRETE:
                found.add((wide, high))
        return found
    finally:
        kernel.close(file)


class Camera:
    """One camera, running from here on until close()."""

    def __init__(
        self,
        kernel: Kernel,
        path: str,
        size: Size,
        focus: bool = False,
        packed: int = JPEG,
    ) -> None:
        self._kernel = kernel
        self._maps: list[Any] = []
        self._file = kernel.open(path)
        try:
            self._start(size, focus, packed)
        except BaseException:
            self.close()
            raise

    def _start(self, size: Size, focus: bool, packed: int) -> None:
        data = bytearray(_FORMAT.pack(_CAPTURE, *size, packed))
        self._kernel.ask(self._file, S_FMT, data)
        _, *got = _FORMAT.unpack(data)
        if got != [*size, packed]:  # it gives the nearest that it can
            raise OSError(f"the camera can't do {size[0]} x {size[1]}")
        if focus:
            with suppress(OSError):  # not every camera can
                self._kernel.ask(
                    self._file, S_CTRL, bytearray(_CONTROL.pack(FOCUS_AUTO, 1))
                )
        data = bytearray(_REQUEST.pack(_BUFFERS, _CAPTURE, _MAPPED, 0, 0))
        self._kernel.ask(self._file, REQBUFS, data)
        for i in range(_REQUEST.unpack(data)[0]):
            data = _buffer(i)
            self._kernel.ask(self._file, QUERYBUF, data)
            *_, offset, length, _, _ = _BUFFER.unpack(data)
            self._maps.append(self._kernel.map(self._file, length, offset))
            self._kernel.ask(self._file, QBUF, _buffer(i))
        self._kernel.ask(self._file, STREAMON, bytearray(struct.pack("<i", _CAPTURE)))

    def frame(self, wait: float) -> Frame | None:
        """The next one. None: it didn't come within so many seconds."""
        if not self._kernel.wait(self._file, wait):
            return None
        data = _buffer(0)
        try:
            self._kernel.ask(self._file, DQBUF, data)
        except BlockingIOError:
            return None
        i, _, used, flags, _, s, us, *_ = _BUFFER.unpack(data)
        if not flags & _MONOTONIC:
            raise OSError("the camera's times are on another clock")
        jpeg = b"" if flags & _BAD else bytes(self._maps[i][:used])
        self._kernel.ask(self._file, QBUF, _buffer(i))
        return Frame(jpeg, s + us / 1e6)

    def close(self) -> None:
        """It stops at once, and may be gone already."""
        with suppress(OSError):
            stop = bytearray(struct.pack("<i", _CAPTURE))
            self._kernel.ask(self._file, STREAMOFF, stop)
        for m in self._maps:
            m.close()
        self._maps.clear()
        with suppress(OSError):
            self._kernel.close(self._file)


def _buffer(i: int) -> bytearray:
    return bytearray(
        _BUFFER.pack(i, _CAPTURE, 0, 0, 0, 0, 0, b"", 0, _MAPPED, 0, 0, 0, 0)
    )
