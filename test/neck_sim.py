"""The neck test's board with an imaginary servo on it (head-controller/sim).

It has read() and write(), like the real USB port, so the Mac's program runs on it
unchanged. Compiled on first use.
"""

import ctypes as C
import io
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from robin.neck_test import Plan, Result, run

HERE = Path(__file__).resolve().parent.parent / "head-controller"
NOD = Plan("nod", -35, 35, times=2, seconds=1.0)


def build() -> C.CDLL:
    out = HERE / "build" / "libneck.so"
    out.parent.mkdir(exist_ok=True)
    src = [HERE / "sim" / "sim.cpp"]
    src += [
        HERE / "core" / f"{name}.cpp" for name in ("dynamixel", "neck_test", "number")
    ]
    newest = max(f.stat().st_mtime for f in [*src, *HERE.glob("*/*.hpp")])
    if not out.exists() or out.stat().st_mtime < newest:
        options = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC"]
        compiler = os.environ.get("CXX", "c++")
        # Swapped in whole, because another test process may be loading it.
        part = out.with_suffix(f".{os.getpid()}")
        subprocess.run([compiler, *options, "-o", part, *src], check=True)
        part.replace(out)
    lib = C.CDLL(str(out))
    lib.neck_new.restype = C.c_void_p
    lib.neck_free.argtypes = [C.c_void_p]
    lib.neck_set.argtypes = [C.c_void_p, C.c_char_p, C.c_double]
    lib.neck_get.argtypes = [C.c_void_p, C.c_char_p]
    lib.neck_get.restype = C.c_double
    lib.neck_step.argtypes = [C.c_void_p, C.c_int]
    lib.neck_write.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    lib.neck_read.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    return lib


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
