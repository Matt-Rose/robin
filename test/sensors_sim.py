"""The Pico's real sensor program (firmware/sensors.cpp), with pretend sensors on a
pretend bus (safety-controller/sim/pretend_bus.hpp). Its own knobs are listed there."""

import ctypes as C
import os
import shutil
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path

from robin.safety_link import Part

HERE = Path(__file__).resolve().parent.parent / "safety-controller"
# What sensors.cpp includes, and pretend_bus.hpp stands in for.
STAND_INS = """hardware/gpio.h hardware/i2c.h pico/critical_section.h pico/multicore.h
pico/time.h pico/types.h vl53l4cd_class.h vl53l5cx_class.h""".split()
PARTS = [p for p in Part if p <= Part.BATTERY]


@cache
def build() -> Path:
    flags = os.environ.get("SIM_FLAGS", "").split()
    suffix = "".join(flags).replace("=", "-").replace(",", "-")
    out = HERE / "build" / f"libsensors{suffix}.so"
    src = HERE / "sim" / "sensors_sim.cpp"
    used = [src, HERE / "sim" / "pretend_bus.hpp", *(HERE / "core").glob("*.hpp")]
    used += [*(HERE / "firmware").glob("*.?pp"), Path(__file__)]
    if out.exists() and out.stat().st_mtime >= max(f.stat().st_mtime for f in used):
        return out
    out.parent.mkdir(exist_ok=True)
    part = out.with_suffix(f".{os.getpid()}")
    with tempfile.TemporaryDirectory() as folder:
        for name in STAND_INS:
            header = Path(folder) / name
            header.parent.mkdir(exist_ok=True)
            header.write_text(f'#include "{HERE}/sim/pretend_bus.hpp"\n')
        compiler = os.environ.get("CXX", "c++")
        options = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC", *flags]
        if sys.platform == "linux":  # or GCC lets every copy share one set of globals
            options.append("-fno-gnu-unique")
        command = [compiler, *options, "-pthread", "-I", folder, "-o", part, src]
        subprocess.run(command, check=True)
    part.replace(out)
    return out


class Sensors:
    """Started, and nothing has happened yet. Keyword arguments and set() turn knobs."""

    def __init__(self, **knobs: float) -> None:
        with tempfile.TemporaryDirectory() as folder:  # a copy has globals of its own
            self._lib = C.CDLL(shutil.copy(build(), folder))
        self._lib.bus_set.argtypes = [C.c_char_p, C.c_double]
        for name, value in knobs.items():
            self.set(name, value)
        self._lib.bus_start()

    def __del__(self) -> None:
        self._lib.bus_stop()

    def set(self, name: str, value: float) -> None:
        assert self._lib.bus_set(name.encode(), value), f"no such knob: {name}"

    def restart(self) -> None:
        """The Pico crashes and starts again. The sensors kept their power."""
        self._lib.bus_restart()

    def run(self, ms: int) -> None:
        self._lib.bus_step(ms)

    def dip(self, ms: int) -> None:
        """The 5 V goes, and comes back."""
        self.set("power", 0)
        self.run(ms)
        self.set("power", 1)

    def reading(self, ms: int = 400) -> set[Part]:
        """The parts that say something new in that time."""
        before = {p: self._lib.bus_count(int(p)) for p in PARTS}
        self.run(ms)
        return {p for p in PARTS if self._lib.bus_count(int(p)) != before[p]}

    def until_all_read(self, ms: int = 60_000) -> int:
        """How long it takes, to 0.1 s."""
        for done in range(0, ms, 100):
            if self.reading(100) >= {*PARTS} - {Part.BATTERY} and self.sees_floor():
                return done
        raise AssertionError(f"still silent: {set(PARTS) - self.reading()}")

    def sees_floor(self) -> bool:
        return all(self._lib.bus_floor_mm(i) == 100 + i for i in range(8))

    def starts(self, part: Part) -> int:
        """How often it has been set up and started."""
        return self._lib.bus_starts(int(part))

    @property
    def clocks(self) -> int:
        """That a stuck sensor has had."""
        return self._lib.bus_clocks()

    @property
    def mux_resets(self) -> int:
        return self._lib.bus_mux_resets()

    @property
    def battery_averages(self) -> bool:
        return bool(self._lib.bus_averages())

    @property
    def battery_mv(self) -> int:
        return self._lib.bus_mv()
