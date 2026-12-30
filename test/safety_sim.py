"""A simulated robot, with a simulated Pi talking to it over the real link format.

The physics is C++ (safety-controller/sim), wrapped around the same decision code the
Pico runs. It is compiled on first use.
"""

import ctypes as C
from collections.abc import Callable
from pathlib import Path

from compiled import Functions, Handle, Number, Text, Whole, compiled, load
from room import Leg, Room, Step

from robin.safety_link import Hazard, Protocol, State, Status

HERE = Path(__file__).resolve().parent.parent / "safety-controller"


FUNCTIONS: Functions = {
    "sim_new": ([], Handle),
    "sim_free": ([Handle], None),
    "sim_set": ([Handle, Text, Number], Whole),
    "sim_get": ([Handle, Text], Number),
    "sim_step": ([Handle, Whole], None),
    "sim_room": ([Handle, *[C.POINTER(Number), Whole] * 2], None),
    "sim_touched": ([Handle, Whole], Number),
    "sim_feed": ([Handle, Text, Whole], None),
    "sim_read": ([Handle, Text, Whole], Whole),
    "sim_lights": ([Handle, Text], None),
    "cfg_get": ([Text], Number),
    "mem_new": ([], Handle),
    "mem_free": ([Handle], None),
    "mem_add": ([Handle, Whole, *[Number] * 3], None),
    "mem_look": ([Handle, Whole, Number, Whole, Whole], None),
    "mem_carry": ([Handle, Number, Number], None),
    "mem_room": ([Handle, Number, Number, C.POINTER(Whole)], Number),
    "mem_count": ([Handle], Whole),
}


def build() -> C.CDLL:
    sim = HERE / "sim"
    sources = [sim / "sim.cpp", sim / "parts_sim.cpp", *(HERE / "core").glob("*.cpp")]
    out = compiled(HERE / "build" / "libsim.so", sources, HERE.glob("*/*.hpp"))
    return load(out, FUNCTIONS)


LIB = build()


def cfg(name: str) -> float:
    """A number from core/config.hpp, so that tests don't repeat it."""
    value = LIB.cfg_get(name.encode())
    if value != value:  # nan, which would make a test prove nothing
        raise KeyError(f"cfg_get in parts_sim.cpp doesn't know {name}")
    return value


class Memory:
    """The controller's memory of obstacles, by itself. mm, in the robot's frame."""

    def __init__(self, *points: tuple[float, float]) -> None:
        self._memory = C.c_void_p(LIB.mem_new())
        for x, y in points:
            self.add(x, y)

    def __del__(self) -> None:
        LIB.mem_free(self._memory)

    def __len__(self) -> int:
        return LIB.mem_count(self._memory)

    def add(self, x: float, y: float, z: float = 200) -> None:
        LIB.mem_add(self._memory, 0, x, y, z)

    def see_wall(self, x: float, sensor: int = 0, column: int = -1) -> None:
        """One picture, of a flat wall at x, or of a strip of it in one column of zones.
        Sensor 0 looks up, 1 looks down."""
        LIB.mem_look(self._memory, sensor, x, 0, column)

    def see_no_obstacle(self, mm: int) -> None:
        """One picture, of something that far off but too low or high to matter."""
        LIB.mem_look(self._memory, 0, 0, mm, -1)

    def see_nothing(self, sensor: int = 0, sure: bool = True) -> None:
        """One picture, with no echo at all, or none that can be trusted."""
        LIB.mem_look(self._memory, sensor, 0, 0 if sure else 0xFFFF, -1)

    def carry(self, left: float, right: float) -> None:
        LIB.mem_carry(self._memory, left, right)

    def room(self, v: float, w: float = 0) -> float:
        """How far the faster wheel may go. 4000: nothing in the way."""
        return self.room_and_view(v, w)[0]

    def room_and_view(self, v: float, w: float = 0) -> tuple[float, bool]:
        """The same, and whether he can see what's in the way."""
        in_view = C.c_int()
        return LIB.mem_room(self._memory, v, w, C.byref(in_view)), bool(in_view.value)


class Robot:
    """Keyword arguments, and set(), turn the simulator's knobs (sim/knobs.hpp)."""

    def __init__(self, **knobs: float) -> None:
        self._sim = C.c_void_p(LIB.sim_new())
        self.pi = Protocol(clock=lambda: self.t / 1000)
        self.left = self.right = 0.0
        self.enable = False
        self.ack = 0
        self.overrule = False
        self.show_depth = False
        self.pi_alive = True
        self.room: Room | None = None  # what's around him, for all his senses
        self._told: tuple[Room | None, int] = None, 0
        self._numbers: dict[str, int] = {}  # of the room's things, by name
        for name, value in knobs.items():
            self.set(name, value)

    def __del__(self) -> None:
        LIB.sim_free(self._sim)

    def set(self, name: str, value: float) -> None:
        known = LIB.sim_set(
            self._sim, name.replace("cfg_", "cfg.").encode(), float(value)
        )
        assert known, f"no such knob: {name}"

    def __getattr__(self, name: str) -> float:
        """What is really happening: speed, x, contact... (Sim::get in sim.cpp)."""
        if name.startswith("_"):
            raise AttributeError(name)
        value = LIB.sim_get(self._sim, name.encode())
        if value != value:
            raise AttributeError(name)
        return value

    def _word(self, name: str) -> int:
        return int(LIB.sim_get(self._sim, name.encode()))

    @property
    def wheels(self) -> tuple[float, float]:
        return (
            LIB.sim_get(self._sim, b"left"),
            LIB.sim_get(self._sim, b"right"),
        )

    @property
    def state(self) -> State | None:
        """The controller's own idea of its state. None while the Pico is rebooting."""
        value = self._word("state")
        return State(value) if value >= 0 else None

    @property
    def hazards(self) -> Hazard:
        return Hazard(self._word("hazards"))

    @property
    def causes(self) -> Hazard:
        return Hazard(self._word("causes"))

    @property
    def tolerated(self) -> Hazard:
        return Hazard(self._word("tolerated"))

    @property
    def status(self) -> Status:
        """The latest status the Pi has received."""
        assert self.pi.status is not None, "nothing heard from the Pico yet"
        return self.pi.status

    @property
    def touched(self) -> dict[str, float]:
        """The room's things that any part of him has touched so far, and how many mm it
        went into each at worst. He only feels what meets his bumper."""
        deep = {n: LIB.sim_touched(self._sim, i) for n, i in self._numbers.items()}
        return {name: mm for name, mm in deep.items() if mm > 0}

    def run(
        self,
        ms: float,
        until: Callable[[Robot], bool] | None = None,
        step: int = 10,
    ) -> int | None:
        """Advance time, the Pi sending every 20 ms. Returns ms, or None on timeout."""
        done = 0
        while done < ms:
            if self.pi_alive and int(self.t) % 20 < step:
                self.feed(
                    self.pi.command(
                        int(self.left),
                        int(self.right),
                        self.enable,
                        self.ack,
                        self.overrule,
                        self.show_depth,
                    )
                )
            self.step(step)
            done += step
            self.pi.feed(self.read())
            if until and until(self):
                return done
        return None if until else done

    def run_to_stop(self, ms: float = 20000, step: int = 10) -> int | None:
        return self.run(ms, lambda r: r.state == State.STOPPED, step)

    def step(self, ms: int) -> None:
        """Advance time and nothing else, for a Pi that isn't this one."""
        if self._told != (self.room, self.room.changes if self.room else 0):
            self._tell(self.room or Room())
        LIB.sim_step(self._sim, ms)

    def _tell(self, room: Room) -> None:
        self._told = self.room, room.changes
        pieces: list[float] = []
        steps: list[float] = []
        for name, thing in room.things():
            number = self._numbers.setdefault(name, len(self._numbers))
            for p in thing:
                if isinstance(p, Step):
                    steps += p.x1, p.y1, p.x2, p.y2, p.drop
                elif isinstance(p, Leg):
                    pieces += p.x, p.y, p.x, p.y, p.radius, p.bottom, p.top, number
                else:
                    pieces += p.x1, p.y1, p.x2, p.y2, 0, p.bottom, p.top, number
        LIB.sim_room(
            self._sim,
            (C.c_double * len(pieces))(*pieces),
            len(pieces) // 8,
            (C.c_double * len(steps))(*steps),
            len(steps) // 5,
        )

    def lights(self) -> list[str]:
        """Colour names, battery first. Blinking and pulsing need several looks."""
        strip = self._strip()
        names: list[str] = []
        for i in range(8):
            red, green, blue = strip[3 * i : 3 * i + 3]
            assert blue == 0
            if red and green:
                names.append("amber")
            else:
                names.append("red" if red else "green" if green else "off")
        return names

    def light_level(self, i: int) -> int:
        return max(self._strip()[3 * i : 3 * i + 3])

    def _strip(self) -> bytes:
        buffer = C.create_string_buffer(24)
        LIB.sim_lights(self._sim, buffer)
        return buffer.raw

    def feed(self, data: bytes) -> None:
        LIB.sim_feed(self._sim, data, len(data))

    def read(self) -> bytes:
        buffer = C.create_string_buffer(65536)
        n = LIB.sim_read(self._sim, buffer, 65536)
        return buffer.raw[:n]

    # ---- things the Pi does ----
    def drive(self, left: float, right: float | None = None) -> None:
        self.left, self.right = left, left if right is None else right

    def start(self) -> Robot:
        """From parked to running at zero speed."""
        self.run(300)
        self.drive(0)
        self.enable = True
        running = self.run(3000, lambda r: r.state == State.RUN)
        assert running, (self.state, self.causes)
        return self

    def cruise(
        self, left: float = 1000, right: float | None = None, ms: float = 1500
    ) -> Robot:
        self.start()
        self.drive(left, right)
        self.run(ms)
        return self

    def clear(self, ms: float = 1500, overrule: bool = False) -> bool:
        """Acknowledge whatever the last status said. True if it let go."""
        self.enable = False
        self.drive(0)
        self.overrule = overrule
        done = 0
        while done < ms and self.state == State.STOPPED:
            self.ack = self.status.stop_id
            self.run(20)
            done += 20
        self.ack, self.overrule = 0, False
        return self.state != State.STOPPED
