"""A simulated head: the board's real decisions (head-controller/sim/head.cpp), its
lights, and a serial wire that takes time and can lose bytes. Compiled on first use.

    head = Head()
    link = HeadLink(head, head.clock)   # the Pi's own code, unchanged
    link.send(Command(...)); head.step(40)
    head.right_eye, head.left_eye, head.mouth   # the colours the lights were last sent

The neck servos keep to the maker's rules. How they move, and what the head weighs on
them, are plausible guesses.
"""

import ctypes as C
from collections.abc import Iterator
from pathlib import Path

from compiled import Functions, Handle, Number, Text, Whole, compiled, load

from robin.head_link import Command, HeadLink, Rgb

HERE = Path(__file__).resolve().parent.parent / "head-controller"


def build() -> C.CDLL:
    core = ("board", "brows", "dynamixel", "face", "link", "linkage", "neck")
    sources = [HERE / "sim" / "head.cpp", *(HERE / "core" / f"{n}.cpp" for n in core)]
    out = compiled(HERE / "build" / "libhead.so", sources, HERE.glob("*/*.hpp"))
    functions: Functions = {
        "head_new": ([], Handle),
        "head_free": ([Handle], None),
        "head_set": ([Handle, Text, Number], Whole),
        "head_get": ([Handle, Text], Number),
        "head_step": ([Handle, Whole], None),
        "head_write": ([Handle, Text, Whole], None),
        "head_read": ([Handle, Text, Whole], Whole),
        "head_lights": ([Handle, Text], None),
        "face_cfg": ([Text], Number),
        "head_cfg": ([Text], Number),
        "linkage": ([Whole, Number, Number], Number),
    }
    return load(out, functions)


LIB = build()


def cfg(name: str) -> int:
    """A number from core/config.hpp, so that tests don't repeat it."""
    for find in (LIB.face_cfg, LIB.head_cfg):
        value = find(name.encode())
        if value == value:
            return int(value)
    raise KeyError(name)


def _dotted(name: str) -> bytes:
    joint, _, rest = name.partition("_")
    return (f"{joint}.{rest}" if joint in ("nod", "roll", "turn") else name).encode()


class Head:
    """Keyword arguments, and set(), turn the simulator's knobs (KNOBS in head.cpp).
    With nod_, roll_ or turn_ in front, that servo's: turn_hand=400 pushes the head
    round to its left, as hard as the servo does at 400 mA."""

    def __init__(self, **knobs: float) -> None:
        self._sim = C.c_void_p(LIB.head_new())
        for name, value in knobs.items():
            self.set(name, value)

    def __del__(self) -> None:
        LIB.head_free(self._sim)

    def set(self, name: str, value: float = 1) -> None:
        assert LIB.head_set(self._sim, _dotted(name), float(value)), name

    def get(self, name: str) -> float:
        value = LIB.head_get(self._sim, _dotted(name))
        assert value == value, f"no such reading: {name}"
        return value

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
        self.link = HeadLink(self.head, self.head.clock, first=1)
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
