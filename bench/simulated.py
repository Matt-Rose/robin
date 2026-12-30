"""A pretend bench: the supply, the bench Pico and the robot, on a clock of its own."""

import ctypes as C
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from bench.pico import Output
from bench.ports import ComesAndGoes
from bench.rig import Rig

HERE = Path(__file__).resolve().parent
ROBOT = HERE.parent / "safety-controller"


def _build() -> C.CDLL:
    """Compiled on first use, and again when anything it's made of changes."""
    out = HERE / "build" / "libbench.so"
    out.parent.mkdir(exist_ok=True)
    source = [
        HERE / "sim" / "sim.cpp",
        HERE / "core" / "bench.cpp",
        *sorted((ROBOT / "core").glob("*.cpp")),
    ]
    made_of = [
        *source,
        HERE / "core" / "bench.hpp",
        *(ROBOT / "sim").glob("*"),
        *(ROBOT / "core").glob("*.hpp"),
    ]
    if not out.exists() or out.stat().st_mtime < max(
        f.stat().st_mtime for f in made_of
    ):
        options = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC"]
        # Swapped in whole, because another test process may be loading it.
        part = out.with_suffix(f".{os.getpid()}")
        subprocess.run(["c++", *options, "-o", part, *source], check=True)
        part.replace(out)
    lib = C.CDLL(str(out))
    lib.bench_new.restype = C.c_void_p
    signatures = {
        "bench_free": ([C.c_void_p], None),
        "bench_step": ([C.c_void_p, C.c_int], None),
        "bench_feed": ([C.c_void_p, C.c_char_p, C.c_int], None),
        "bench_read": ([C.c_void_p, C.c_char_p, C.c_int], C.c_int),
        "bench_robot_feed": ([C.c_void_p, C.c_char_p, C.c_int], None),
        "bench_robot_read": ([C.c_void_p, C.c_char_p, C.c_int], C.c_int),
        "bench_set": ([C.c_void_p, C.c_char_p, C.c_double], C.c_int),
        "bench_get": ([C.c_void_p, C.c_char_p], C.c_double),
    }
    for name, (arguments, result) in signatures.items():
        function = getattr(lib, name)
        function.argtypes, function.restype = arguments, result
    return lib


class PretendSupply:
    """Its serial port, and what it does to the voltage. As awkward as the real one."""

    def __init__(self) -> None:
        self.volts_set, self.amps_set = 30.0, 5.0  # as the last person left it
        self.output = True
        self.trips = {"OVP": False, "OCP": False}
        self.trip_level = 15.0  # on the panel. It can't be read from here
        self.idle = 0.15  # A
        self.motor = 0.0  # A more, for a motor alone
        self.rush = 1.4  # A more, for a moment, to charge what's on the bench
        self._rush_until = 0.0
        self.trip_bit = 0x80  # another version uses 0x20
        self.always_on = 0x20  # perhaps the panel's lock
        self.volts = 0.0
        self.log: list[str] = []
        self.dead = False  # it says nothing
        self.gone = False  # its lead has been pulled out
        self.stuck: set[str] = set()  # commands that it ignores
        self.slip = 0.0  # what it sets differs from what it's told
        self._now, self._busy = 0.0, 0.0
        self._reply = b""

    def read(self, size: int, /) -> bytes:
        if self.gone:
            raise OSError("no such port")
        out, self._reply = self._reply[:size], self._reply[size:]
        return out

    def write(self, data: bytes, /) -> None:
        if self.gone:
            raise OSError("no such port")
        text = data.decode()
        if self.dead or self._now < self._busy:
            return  # it's still thinking about the last one, so this one is lost
        self._busy = self._now + 0.05
        self.log.append(text)
        if text in self.stuck:
            return
        if m := re.fullmatch(r"VSET1:(\d\d\.\d\d)", text):
            if float(m[1]) > self.volts_set:
                self._rush_until = self._now + 0.1
            self.volts_set = float(m[1]) + self.slip
        elif m := re.fullmatch(r"ISET1:(\d\.\d\d\d)", text):
            self.amps_set = float(m[1])
        elif m := re.fullmatch(r"(OVP|OCP)([01])", text):
            self.trips[m[1]] = m[2] == "1"
        elif m := re.fullmatch(r"OUT([01])", text):
            self.output = m[1] == "1"
            self._rush_until = self._now + 0.1
        elif text == "VSET1?":
            self._reply = f"{self.volts_set:05.2f}".encode()
        elif text == "ISET1?":
            self._reply = f"{self.amps_set:05.3f}".encode() + b"K"  # a known fault
        elif text == "VOUT1?":
            self._reply = f"{self.volts:05.2f}".encode()
        elif text == "IOUT1?":
            self._reply = f"{min(self.load, self.amps_set):05.3f}".encode()
        elif text == "STATUS?":
            self._reply = bytes(
                [
                    (self.load <= self.amps_set)
                    | (self.trip_bit if any(self.trips.values()) else 0)
                    | self.always_on
                    | self.output << 6
                ]
            )

    @property
    def load(self) -> float:
        rushing = self.output and self._now < self._rush_until
        return self.idle + self.motor + self.rush * rushing

    def tick(self, now: float) -> None:
        self._now = now
        if self.output and self.trips["OVP"] and self.volts > self.trip_level:
            self.output = False
        if self.output and self.trips["OCP"] and self.load > self.amps_set:
            self.output = False
        target = self.volts_set if self.output else 0.0
        if self.load > self.amps_set:
            target *= self.amps_set / self.load
        self.volts += (target - self.volts) * 0.02


class _Port:
    def close(self) -> None:
        pass

    def __init__(
        self,
        feed: Callable[[bytes, int], None],
        read: Callable[[C.Array[C.c_char], int], int],
        there: Callable[[], bool] = lambda: True,
    ) -> None:
        self._there = there
        self._feed, self._read = feed, read
        self.unplugged = False  # nothing gets through
        self.gone = False  # its lead has been pulled out of the Mac

    def write(self, data: bytes, /) -> None:
        if self.gone or not self._there():
            raise OSError("no such port")
        if not self.unplugged:
            self._feed(data, len(data))

    def read(self, size: int, /) -> bytes:
        buffer = C.create_string_buffer(size)
        got = self._read(buffer, size)
        if self.gone or not self._there():
            raise OSError("no such port")
        return b"" if self.unplugged else buffer.raw[:got]


class PretendGuardian:
    def __init__(self, alive: bool = True) -> None:
        self.alive, self.told = alive, False

    def done(self) -> None:
        self.told = True


class PretendHalt:
    """OpenOCD takes a while to get to it, and stays a while after."""

    def __init__(self, bench: PretendBench) -> None:
        self._bench, self._began, self._halted = bench, bench.now, False

    def finished(self) -> bool:
        waited = self._bench.now - self._began
        if waited >= 0.3 and not self._halted:
            self._halted = True
            self._bench.set("hang_main", 1)
        return waited >= 0.4


class PretendBench:
    """Everything on it, and a person who presses the button when they're asked to."""

    LIB: C.CDLL | None = None

    def __init__(self, wired: str = "robot") -> None:
        """wired: the profile that it's wired up for."""
        lib = PretendBench.LIB = PretendBench.LIB or _build()
        self._lib, self._world = lib, C.c_void_p(lib.bench_new())
        w = self._world
        self.supply = PretendSupply()
        self.pico = _Port(
            lambda b, n: lib.bench_feed(w, b, n), lambda b, n: lib.bench_read(w, b, n)
        )
        self.robot = _Port(
            lambda b, n: lib.bench_robot_feed(w, b, n),
            lambda b, n: lib.bench_robot_read(w, b, n),
            lambda: bool(int(self.get("outputs")) & Output.RUNNING),  # it's his own USB
        )
        self.now = 0.0
        self._ms = 0
        self.said: list[str] = []
        self.somebody, self.presses_after = True, 2.5
        self._press_at, self._press_for = 1e9, 0.3
        self.unplug_at = 1e9
        self.guardians: list[PretendGuardian] = []
        self.guardian_alive = True
        self.alone = wired == "motor"
        if self.alone:
            self.set("alone", 1)
            self.supply.idle, self.supply.trip_level = 0.02, 20.0
        if wired != "robot":
            self.set("cut_rs485_left", 1)
            self.set("cut_rs485_right", 1)

    def __del__(self) -> None:
        self._lib.bench_free(self._world)

    def set(self, name: str, value: float) -> None:
        assert self._lib.bench_set(self._world, name.encode(), value), name

    def get(self, name: str) -> float:
        value = self._lib.bench_get(self._world, name.encode())
        assert value == value, name
        return value

    def press_for(self, seconds: float) -> None:
        self._press_at, self._press_for = self.now, seconds

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(seconds, 1e-4)
        while self._ms < self.now * 1000:
            self._ms += 1
            if self.alone:
                self.supply.motor = self.get("amps")
                if self._ms / 1000 > self.unplug_at:
                    self.set("cable_out", 1)
            self.supply.tick(self._ms / 1000)
            self.set("volts", self.supply.volts)
            self.set("press", 0 < self._ms / 1000 - self._press_at < self._press_for)
            self._lib.bench_step(self._world, 1)

    def speak(self, words: str) -> Callable[[], bool]:
        self.said.append(words)
        finished = self.now + 1
        if "cable" in words:
            self.unplug_at = self.now + 3
        elif self.somebody:
            self._press_at = self.now + self.presses_after
        return lambda: self.now > finished

    def halt(self) -> PretendHalt:
        return PretendHalt(self)

    def guardian(self) -> PretendGuardian:
        self.guardians.append(PretendGuardian(self.guardian_alive))
        return self.guardians[-1]

    def _open_robot(self) -> _Port:
        self.robot.write(b"")
        return self.robot

    def rig(self) -> Rig:
        return Rig(
            self.supply,
            self.pico,
            ComesAndGoes(self._open_robot, self.clock),
            self.clock,
            self.sleep,
            self.guardian,
            self.speak,
            self.halt,
        )
