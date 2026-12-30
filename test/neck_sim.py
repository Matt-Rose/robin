"""The neck test's board with an imaginary servo on it (head-controller/sim).

It has read() and write(), like the real USB port, so the Mac's program runs on it
unchanged. Compiled on first use.
"""

import ctypes as C
import io
import json
from pathlib import Path
from typing import Any

from compiled import Functions, Handle, Number, Text, Whole, compiled, load

from robin.neck_test import Plan, Result, run

HERE = Path(__file__).resolve().parent.parent / "head-controller"
NOD = Plan("nod", -35, 35, times=2, seconds=1.0)


def build() -> C.CDLL:
    core = ("dynamixel", "neck_test", "number")
    sources = [HERE / "sim" / "sim.cpp", *(HERE / "core" / f"{n}.cpp" for n in core)]
    out = compiled(HERE / "build" / "libneck.so", sources, HERE.glob("*/*.hpp"))
    functions: Functions = {
        "neck_new": ([], Handle),
        "neck_free": ([Handle], None),
        "neck_set": ([Handle, Text, Number], Whole),
        "neck_get": ([Handle, Text], Number),
        "neck_step": ([Handle, Whole], None),
        "neck_write": ([Handle, Text, Whole], None),
        "neck_read": ([Handle, Text, Whole], Whole),
    }
    return load(out, functions)


LIB = build()


class Bench:
    """Keyword arguments, and set(), turn the simulator's knobs (KNOBS in sim.cpp).
    reg<address> is one of the servo's own registers."""

    def __init__(self, **knobs: float) -> None:
        self._sim = C.c_void_p(LIB.neck_new())
        self.interrupt_at = float("inf")  # when the person presses Ctrl-C, s
        self.too_long = float("inf")
        self.changes: list[tuple[float, dict[str, float]]] = []
        self.said: list[str] = []
        self.records: list[dict[str, Any]] = []
        for name, value in knobs.items():
            self.set(name, value)
        self.step(400)  # switched on, and past the first "go limp"

    def __del__(self) -> None:
        LIB.neck_free(self._sim)

    def set(self, name: str, value: float) -> None:
        assert LIB.neck_set(self._sim, name.encode(), float(value)), name

    def get(self, name: str) -> float:
        value = LIB.neck_get(self._sim, name.encode())
        assert value == value, f"no such reading: {name}"
        return value

    def later(self, seconds: float, **knobs: float) -> None:
        """Turn knobs this long after now, while something else is running."""
        self.changes.append((self.clock() + seconds, knobs))

    def step(self, ms: int) -> None:
        LIB.neck_step(self._sim, ms)

    # ---- the USB port ----
    def read(self) -> bytes:
        buffer = C.create_string_buffer(65536)
        n = LIB.neck_read(self._sim, buffer, 65536)
        return buffer.raw[:n]

    def write(self, data: bytes) -> None:
        LIB.neck_write(self._sim, data, len(data))

    # ---- the world, as the Mac's program sees it ----
    def clock(self) -> float:
        return self.get("t") / 1000

    def wait(self, seconds: float) -> None:
        self.step(max(1, round(seconds * 1000)))
        assert self.clock() < self.too_long, "the run never ended"
        for change in [c for c in self.changes if c[0] <= self.clock()]:
            self.changes.remove(change)
            for name, value in change[1].items():
                self.set(name, value)
        if self.clock() >= self.interrupt_at:
            self.interrupt_at = float("inf")
            raise KeyboardInterrupt

    def run(self, plan: Plan = NOD) -> Result:
        file = io.StringIO()
        expected = (2 * plan.times + 5) * (plan.seconds + 0.5)
        self.too_long = self.clock() + 1.2 * expected + 30
        result = run(self, plan, file, self.wait, self.clock, self.said.append)
        self.records = [json.loads(line) for line in file.getvalue().splitlines()]
        return result

    @property
    def sweeps(self) -> list[dict[str, Any]]:
        return [r for r in self.records if r["kind"] == "sweep"]

    @property
    def end(self) -> dict[str, Any]:
        return next(r for r in self.records if r["kind"] == "end")
