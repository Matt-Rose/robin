"""A simulated head: the board's real decisions (head-controller/sim/head.cpp), its
lights, and a serial wire that takes time and can lose bytes. Compiled on first use.

    head = Head()
    link = HeadLink(head, head.clock)   # the Pi's own code, unchanged
    link.send(Command(...)); head.step(40)
    head.right_eye, head.left_eye, head.mouth   # the colours the lights were last sent

The neck isn't in it yet (work order 17).
"""

import ctypes as C
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

from robin.head_link import Command, HeadLink, Rgb

HERE = Path(__file__).resolve().parent.parent / "head-controller"


def build() -> C.CDLL:
    out = HERE / "build" / "libhead.so"
    out.parent.mkdir(exist_ok=True)
    src = [HERE / "sim" / "head.cpp"]
    src += [HERE / "core" / f"{name}.cpp" for name in ("board", "face", "link")]
    newest = max(f.stat().st_mtime for f in [*src, *(HERE / "core").glob("*.hpp")])
    if not out.exists() or out.stat().st_mtime < newest:
        options = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC"]
        compiler = os.environ.get("CXX", "c++")
        subprocess.run([compiler, *options, "-o", out, *src], check=True)
    lib = C.CDLL(str(out))
    lib.head_new.restype = C.c_void_p
    lib.head_free.argtypes = [C.c_void_p]
    lib.head_set.argtypes = [C.c_void_p, C.c_char_p, C.c_double]
    lib.head_get.argtypes = [C.c_void_p, C.c_char_p]
    lib.head_get.restype = C.c_double
    lib.head_step.argtypes = [C.c_void_p, C.c_int]
    lib.head_write.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    lib.head_read.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    lib.head_lights.argtypes = [C.c_void_p, C.c_char_p]
    lib.face_cfg.argtypes = [C.c_char_p]
    lib.face_cfg.restype = C.c_double
    return lib


LIB = build()


def cfg(name: str) -> int:
    """A number from core/config.hpp, so that tests don't repeat it."""
    value = LIB.face_cfg(name.encode())
    assert value == value, f"no such number: {name}"
    return int(value)


class Head:
    """Keyword arguments, and set(), turn the simulator's knobs (KNOBS in head.cpp)."""

    def __init__(self, **knobs: float) -> None:
        self._sim = C.c_void_p(LIB.head_new())
        for name, value in knobs.items():
            self.set(name, value)

    def __del__(self) -> None:
        LIB.head_free(self._sim)

    def set(self, name: str, value: float = 1) -> None:
        assert LIB.head_set(self._sim, name.encode(), float(value)), name

    def step(self, ms: int = 1) -> None:
        LIB.head_step(self._sim, ms)

    def clock(self) -> float:
        return LIB.head_get(self._sim, b"t") / 1000

    # ---- the serial port, as the Pi's program sees it ----
    def read(self, size: int = 1, /) -> bytes:
        buffer = C.create_string_buffer(size)
        n = LIB.head_read(self._sim, buffer, size)
        return buffer.raw[:n]

    def write(self, data: bytes, /) -> int:
        LIB.head_write(self._sim, data, len(data))
        return len(data)

    def discard(self) -> None:
        """Throw away everything the Pi hasn't read."""
        while self.read(1 << 16):
            pass

    # ---- what people see ----
    @property
    def lights(self) -> list[Rgb]:
        buffer = C.create_string_buffer(72)
        LIB.head_lights(self._sim, buffer)
        b = buffer.raw
        return [(b[i], b[i + 1], b[i + 2]) for i in range(0, 72, 3)]

    @property
    def right_eye(self) -> list[Rgb]:
        return self.lights[0:8]

    @property
    def left_eye(self) -> list[Rgb]:
        return self.lights[8:16]

    @property
    def mouth(self) -> list[Rgb]:
        return self.lights[16:24]


class Pi:
    """The Pi's side, sending every 40 ms."""

    def __init__(self, **knobs: float) -> None:
        self.head = Head(**knobs)
        self.link = HeadLink(self.head, self.head.clock)
        self.sending = True

    def watch(self, c: Command, ms: int) -> Iterator[list[Rgb]]:
        """Send `c` for this long, and yield the lights every 10 ms."""
        for i in range(ms // 10):
            if i % 4 == 0 and self.sending:
                self.link.send(c)
            self.head.step(10)
            self.link.poll()
            yield self.head.lights

    def show(self, c: Command, ms: int = 200) -> list[Rgb]:
        """Send `c` for this long. What the lights then show."""
        for _ in self.watch(c, ms):
            pass
        return self.head.lights
