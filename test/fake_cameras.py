"""A pretend Linux with his two cameras plugged into it.

`src/robin/body/eyes.py` runs against this unchanged. The layouts are written out again
here as offsets, from compiling the kernel's own header, so that a mistake in v4l2.py
isn't made twice. Each picture is a real one, with a different middle for each eye and a
count (fake_pictures.py), and a note of when it was really taken, and at which size.
"""

import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from fake_pictures import black, picture

from robin.body.eyes import LENSES, Eyes
from robin.body.v4l2 import Size
from robin.body.wire import Eye

RIGHT = {(1920, 1080), (2560, 1440), (3840, 2160)}
LEFT = {(1280, 720), (1920, 1080), (3840, 2160), (4656, 3496)}
SHOWS = struct.Struct("<dIII")  # when the light fell on it, its size, its number
HEAVY = 100_000  # bytes
FRAME = 1 / 30
AGE = 0.06  # s from the light to the stamp
GONE = OSError(19, "No such device")
BAD = OSError(22, "Invalid argument")
MJPG = 0x47504A4D


def shows(jpeg: bytes) -> tuple[float, Size, int]:
    """By the note beside the picture, which isn't in the picture itself."""
    when, wide, high, number = SHOWS.unpack_from(jpeg, 6)
    return when, (wide, high), number


def _noted(jpeg: bytes, when: float, size: Size, number: int) -> bytes:
    """With a note of what it shows, as a comment, and as heavy as a real one."""
    more = min(65_000, HEAVY - len(jpeg))
    note = SHOWS.pack(when, *size, number) + bytes(max(0, more))
    return jpeg[:2] + b"\xff\xfe" + (len(note) + 2).to_bytes(2) + note + jpeg[2:]


@dataclass
class PretendCamera:
    able: set[Size]
    can_focus: bool = False
    middle: str = "grey"  # what it sees there
    # what's wrong with it
    stalled: bool = False
    damaged: bool = False  # flagged so by the kernel
    torn: bool = False  # not flagged, but its end is missing
    smaller: bool = False  # makes another size than it was asked for
    other_clock: bool = False
    ahead: float = 0.0  # s that its stamps are in the future, as Linux's own test one's
    covered: bool = False  # by a hand or a sticker: all black
    frozen: bool = False  # the same picture again and again, with a new time on it
    slow: float = 0.05  # s from starting to its first picture
    unsure: int = 0  # how many more times it fails to say what it can do
    # what has happened to it
    focused: bool = False
    streaming: bool = False
    size: Size = (0, 0)
    sizes: list[Size] = field(default_factory=list[Size])  # each time that it started
    asked: int = 0  # how often it was asked what it can do
    count: int = 0  # of its pictures
    same: tuple[float, int, bool] | None = None  # while frozen: when, count, covered?
    leftover: float = 0.0  # when its last picture was taken: it hands that over first


class _Memory:
    def __init__(self) -> None:
        self.data = b""
        self.closed = False

    def __getitem__(self, part: slice) -> bytes:
        assert not self.closed
        return self.data[part]

    def close(self) -> None:
        self.closed = True


@dataclass
class _File:
    camera: PretendCamera
    path: str
    memory: list[_Memory] = field(default_factory=list[_Memory])
    free: list[int] = field(default_factory=list[int])
    full: list[tuple[int, float, bool]] = field(
        default_factory=list[tuple[int, float, bool]]
    )
    next: float = 0.0
    last: float = 0.0


class PretendLinux:
    def __init__(self) -> None:
        self.right = PretendCamera(set(RIGHT), middle="red")
        self.left = PretendCamera(set(LEFT), can_focus=True, middle="blue")
        self._lock = threading.RLock()
        self._mark = 0
        self._files: dict[int, _File] = {}
        self._paths: dict[str, tuple[PretendCamera, int]] = {}
        self.plug(self.right, 0)
        self.plug(self.left, 2)

    # ---- somebody's hands ----

    def plug(self, camera: PretendCamera, number: int) -> None:
        with self._lock:
            self._mark += 1
            self._paths[f"/dev/video{number}"] = camera, self._mark

    def unplug(self, camera: PretendCamera) -> None:
        with self._lock:
            camera.streaming = False
            self._paths = {p: c for p, c in self._paths.items() if c[0] is not camera}

    def open_files(self) -> int:
        return len(self._files)

    # ---- the kernel ----

    def cameras(self) -> dict[str, int]:
        with self._lock:
            found = {path: mark for path, (_, mark) in self._paths.items()}
            # Each has a second entry, for notes about its pictures.
            return found | {_second(path): mark for path, mark in found.items()}

    def open(self, path: str, /) -> int:
        with self._lock:
            first = {_second(p): p for p in self._paths}.get(path, path)
            if first not in self._paths:
                raise FileNotFoundError(2, "No such file or directory")
            fd = max(self._files, default=2) + 1
            self._files[fd] = _File(self._paths[first][0], path)
            return fd

    def close(self, file: int, /) -> None:
        with self._lock:
            f = self._files.pop(file)
            assert all(m.closed for m in f.memory), "closed, but still in memory"
            if f.memory:
                f.camera.streaming = False

    def _file(self, file: int) -> _File:
        f = self._files[file]
        if all(c is not f.camera for c, _ in self._paths.values()):
            raise GONE
        return f

    def map(self, file: int, length: int, offset: int, /) -> Any:
        f = self._file(file)
        assert length == 20_000_000 and offset % 4096 == 0
        return f.memory[offset // 4096]

    def wait(self, file: int, seconds: float, /) -> bool:
        end = time.monotonic() + seconds
        while True:
            with self._lock:
                try:
                    f = self._file(file)
                except OSError:
                    return True  # there's something: the news that it has gone
                self._fill(f)
                if f.full:
                    return True
            if (left := end - time.monotonic()) <= 0:
                return False
            time.sleep(min(left, 0.004))

    def _fill(self, f: _File) -> None:
        c, now = f.camera, time.monotonic()
        while c.streaming and f.next <= now:
            stamp, f.next = f.next, f.next + FRAME
            if c.stalled or not f.free:
                continue
            i = f.free.pop(0)
            when, c.leftover = c.leftover or stamp - AGE, 0.0
            f.last = stamp - AGE
            c.count = c.count % 65_535 + 1
            seen_now = when, c.count, c.covered
            c.same = (c.same or seen_now) if c.frozen else None
            when, count, dark = c.same or seen_now
            seen = black(c.size) if dark else picture(c.size, c.middle, count)
            whole = _noted(seen, when, c.size, count)
            f.memory[i].data = whole[:-2] if c.torn else whole + bytes(7)
            f.full.append((i, stamp, c.damaged))

    def ask(self, file: int, request: int, data: bytearray, /) -> None:
        assert len(data) == request >> 16 & 0x3FFF, "the wrong size for this request"
        number = request & 0xFF
        assert request >> 8 & 0xFF == ord("V")
        with self._lock:
            f = self._file(file)
            assert request >> 30 == (1 if number in (18, 19) else 3)
            answer = getattr(self, f"_ask_{number}", None)
            assert answer, f"request {number} isn't pretended"
            answer(f, data)

    def _ask_74(self, f: _File, data: bytearray) -> None:  # one of its sizes
        i, packed = struct.unpack_from("<II", data)
        f.camera.asked += i == 0
        able = sorted(f.camera.able)
        if f.path not in self._paths:
            raise OSError(25, "Inappropriate ioctl for device")
        if i and f.camera.unsure:
            f.camera.unsure -= 1
            raise OSError(5, "Input/output error")
        if packed != MJPG or i >= len(able):
            raise BAD
        struct.pack_into("<III", data, 8, 1, *able[i])

    def _ask_5(self, f: _File, data: bytearray) -> None:  # this size, please
        kind, wide, high, packed = struct.unpack_from("<I4xIII", data)
        assert kind == 1 and packed == MJPG
        if f.camera.streaming:
            raise OSError(16, "Device or resource busy")
        f.camera.size = wide, high
        if f.camera.smaller:
            f.camera.size = 640, 480
        struct.pack_into("<II", data, 8, *f.camera.size)

    def _ask_28(self, f: _File, data: bytearray) -> None:  # a setting
        which, value = struct.unpack("<Ii", data)
        assert which == 0x9A090C
        if not f.camera.can_focus:
            raise BAD
        f.camera.focused = value == 1

    def _ask_8(self, f: _File, data: bytearray) -> None:  # room for pictures
        count, kind, memory = struct.unpack_from("<III", data)
        assert (kind, memory) == (1, 1)
        f.memory = [_Memory() for _ in range(count)]

    def _ask_9(self, f: _File, data: bytearray) -> None:  # where is that room?
        i = self._buffer(data)
        struct.pack_into("<Q", data, 64, i * 4096)
        struct.pack_into("<I", data, 72, 20_000_000)

    def _ask_15(self, f: _File, data: bytearray) -> None:  # use it again
        i = self._buffer(data)
        assert i < len(f.memory) and i not in f.free
        f.free.append(i)

    def _ask_18(self, f: _File, data: bytearray) -> None:  # start
        assert data == b"\1\0\0\0" and f.free
        f.camera.streaming = True
        f.camera.sizes.append(f.camera.size)
        f.next = time.monotonic() + f.camera.slow + FRAME

    def _ask_19(self, f: _File, data: bytearray) -> None:  # stop
        assert data == b"\1\0\0\0"
        f.camera.streaming = False
        f.camera.leftover = f.last

    def _ask_17(self, f: _File, data: bytearray) -> None:  # the next picture
        self._buffer(data)
        if not f.full:
            raise BlockingIOError(11, "Resource temporarily unavailable")
        i, stamp, damaged = f.full.pop(0)
        stamp += f.camera.ahead
        flags = (0 if f.camera.other_clock else 0x2000) | (0x40 if damaged else 0)
        struct.pack_into("<I4xII", data, 0, i, len(f.memory[i].data), flags)
        struct.pack_into("<qq", data, 24, int(stamp), int(stamp % 1 * 1e6))

    @staticmethod
    def _buffer(data: bytearray) -> int:
        i, kind = struct.unpack_from("<II", data)
        assert kind == 1 and struct.unpack_from("<I", data, 60) == (1,)
        return i


def _second(path: str) -> str:
    return f"/dev/video{int(path[10:]) + 1}"


class LooseEyes(Eyes):
    """The robot's own eyes, on a pretend Linux, and somebody who can pull them out."""

    def __init__(self) -> None:
        self.linux = PretendLinux()
        self._pulled = False
        super().__init__(self.linux)

    @property
    def pulled(self) -> bool:
        return self._pulled

    @pulled.setter
    def pulled(self, on: bool) -> None:
        self._pulled = on
        for i, camera in enumerate((self.linux.right, self.linux.left)):
            if on:
                self.linux.unplug(camera)
            else:
                self.linux.plug(camera, 2 * i)

    @property
    def running(self) -> bool:
        return self.linux.right.streaming or self.linux.left.streaming


assert LENSES[Eye.RIGHT].still in RIGHT and LENSES[Eye.LEFT].still in LEFT
