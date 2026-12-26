"""Switching the bench on and off, and keeping everything talking meanwhile."""

import subprocess
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

from bench import BenchError, Refused
from bench.pico import (
    HEALTHY,
    BenchPico,
    Flag,
    Motor,
    Output,
    Profile,
    Pulse,
    Recording,
    Turn,
)
from bench.supply import CONSTANT_VOLTAGE, GAP, Port, Supply
from robin.safety_link import Link, Status

CAP_VOLTS, CAP_AMPS = 20.0, 5.0  # whatever a profile says
UNATTENDED_AMPS = 2.0  # the largest fuse with nobody at the bench
PRESS_WITHIN = 60.0  # s
WARNING = (
    "Stand clear. The bench is about to switch on, and things may move."
    " Press the button when it's safe."
)


@dataclass(frozen=True)
class Answers:
    """What a person at the bench says they've set. The software can't see either."""

    trip_volts: float  # the over-voltage level, on the supply's own panel
    fuse_amps: float
    attended: bool


class Watcher(Protocol):
    @property
    def alive(self) -> bool: ...
    def done(self) -> None: ...


class Work(Protocol):
    def finished(self) -> bool: ...


def say(words: str) -> Callable[[], bool]:
    """Starts saying it, and returns a way to ask whether it has finished."""
    process = subprocess.Popen(["say", words])

    def finished() -> bool:
        if process.poll():
            raise BenchError("the Mac couldn't speak its warning")
        return process.returncode is not None

    return finished


class Rig:
    def __init__(
        self,
        supply: Port,
        pico: Port,
        robot: Port,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
        guardian: Callable[[], Watcher],
        speak: Callable[[str], Callable[[], bool]] = say,
        halt: Callable[[], Work] | None = None,
    ) -> None:
        self.clock, self._sleep = clock, sleep
        self.supply = Supply(supply, self.wait)
        self.pico = BenchPico(pico, clock)
        self.robot = Link(robot, clock, self.wait)
        self.speeds: tuple[int, int] | None = None  # None: parked
        self.halt = halt  # the safety Pico, by the probe. Probe.halt
        self._guardian, self._speak = guardian, speak
        self._watching = False  # the power should be on
        self._closing = False  # switching off comes before anything else that's wrong
        self._sent = self._drove = -1e9

    def wait(self, seconds: float) -> None:
        """Every wait goes through here, or the bench would think the Mac had died."""
        until = self.clock() + seconds
        while True:
            now = self.clock()
            try:
                self._talk(now)
            except OSError, BenchError:
                if not self._closing:
                    raise
            if self._watching:
                self._still_on(now)
            if now >= until:
                return
            self._sleep(min(0.005, until - now))

    def _talk(self, now: float) -> None:
        if now - self._sent >= 0.1:
            self._sent = now
            self.pico.send()
        self.pico.poll()
        if now - self._drove >= 0.02:
            self._drove = now
            self.robot.drive(*self.speeds) if self.speeds else self.robot.park()

    def wait_for(self, what: str, true: Callable[[], bool], within: float) -> None:
        until = self.clock() + within
        while not true():
            if self.clock() > until:
                raise BenchError(f"waited {within:g} s for {what}")
            self.wait(0.01)

    def _still_on(self, now: float) -> None:
        state = self.pico.state
        if state is None or now - self.pico.heard > 0.5:
            raise BenchError("the bench Pico has gone quiet")
        if Flag.OVER in state.flags:
            raise BenchError(
                "the bench Pico has cut the power: the voltage was too high"
            )
        if Flag.POWER not in state.flags:
            raise BenchError("the bench Pico has cut the power")
        if Flag.HELD in state.flags:
            raise BenchError(
                "the bench Pico has braked the motor: too fast for that voltage, or"
                " this Mac went quiet"
            )

    def status(self) -> Status:
        if self.robot.status is None:
            raise BenchError("nothing heard from the safety Pico")
        return self.robot.status

    def motor(self) -> Motor:
        """One that's alone on the bench."""
        if self.pico.state is None:
            raise BenchError("the bench Pico has said nothing")
        return self.pico.state.motor

    def announce(self, words: str) -> None:
        """To the person, without waiting for it to finish."""
        self._speak(words)

    # ---- power ----

    def check(self, name: str, volts: float, amps: float, answers: Answers) -> None:
        """Refuses anything that isn't allowed, before anything is switched on."""
        self.wait_for("the bench Pico", lambda: self.pico.ready, 3)
        profile = self._within(name, volts, amps)
        if abs(answers.trip_volts - profile.trip_volts) > 0.05:
            raise Refused(
                f"set the supply's over-voltage level to {profile.trip_volts} V on its"
                f" panel for {name}. It's said to be at {answers.trip_volts} V"
            )
        if profile.needs_press and not answers.attended:
            raise Refused(f"{name} needs somebody at the bench")
        if not answers.attended and answers.fuse_amps > UNATTENDED_AMPS:
            raise Refused(
                f"fit a fuse of {UNATTENDED_AMPS:g} A or less to leave it alone"
            )

    def _within(self, name: str, volts: float, amps: float) -> Profile:
        profile = self.pico.profiles.get(name)
        if profile is None:
            raise Refused(f"there's no profile called {name}")
        if not 0 < volts <= min(profile.max_volts, CAP_VOLTS):
            raise Refused(f"{volts} V isn't within {name}'s {profile.max_volts} V")
        if not 0 < amps <= min(profile.max_amps, CAP_AMPS):
            raise Refused(f"{amps} A isn't within {name}'s {profile.max_amps} A")
        return profile

    @contextmanager
    def powered(
        self,
        name: str,
        volts: float,
        amps: float,
        answers: Answers,
        outputs: Output = HEALTHY,
    ) -> Generator[None]:
        """The bench is on inside this, and off after it, however it ends. Each time
        is one batch of movements, with a warning and a press of its own."""
        self.check(name, volts, amps, answers)
        watcher = self._guardian()
        try:
            self.supply.off()
            self.supply.set(volts, amps)
            self.supply.arm_over_voltage()
            self._ask_the_pico(name, outputs)
            self.supply.on()
            self._settle(volts)
            self.supply.arm_over_current()
            if not watcher.alive:
                raise BenchError("the guardian has died")
            yield
        finally:
            self._off(watcher)

    def _ask_the_pico(self, name: str, outputs: Output) -> None:
        """Closes the relay in the supply's lead, while there's nothing on it yet."""
        profile, pico = self.pico.profiles[name], self.pico
        pico.power, pico.profile, pico.outputs = False, profile.index, outputs
        pico.turn, pico.rpm, pico.driven = Turn.NOTHING, 0, False
        pico.pulse = Pulse.LISTEN

        def flag(f: Flag) -> bool:
            s = pico.state
            return s is not None and s.batch == pico.batch and f in s.flags

        def ready() -> bool:
            """It has heard the new batch, and has seen the power asked to be off."""
            return flag(Flag.LINK_UP) and not (flag(Flag.POWER) or flag(Flag.NEEDS_OFF))

        if profile.needs_press:
            self.wait_for("the spoken warning", self._speak(WARNING), 30)
        pico.batch = pico.batch % 255 + 1  # so a press during the warning doesn't count
        self.wait_for("the bench Pico to take the profile", ready, 1)
        if profile.needs_press:
            try:
                self.wait_for("the button", lambda: flag(Flag.PERMITTED), PRESS_WITHIN)
            except BenchError:
                raise Refused("nobody pressed the button") from None
        pico.power = True
        self.wait_for("the supply's relay", lambda: flag(Flag.POWER), 1)
        self._watching = True

    def _settle(self, volts: float) -> None:
        until = self.clock() + 5
        last = -1.0
        while self.clock() < until:
            now, _ = self.supply.reading()
            if abs(now - volts) < 0.05 and abs(now - last) < 0.02:
                if not self.supply.status() & CONSTANT_VOLTAGE:
                    break
                return
            last = now
        raise BenchError(
            f"the supply didn't settle at {volts} V: something draws too much"
        )

    @contextmanager
    def awake(self) -> Generator[None]:
        """The safety Pico is out of reset inside this, with the power off, so that the
        debug probe can reach it."""
        self.wait_for("the bench Pico", lambda: self.pico.ready, 3)
        self.pico.power, self.pico.outputs = False, Output.RUNNING
        try:
            self.wait(0.5)
            yield
        finally:
            self.pico.outputs = Output(0)
            self.wait(0.2)

    def _off(self, watcher: Watcher) -> None:
        self._watching, self._closing = False, True
        self.speeds = None
        self.pico.recording = None
        self._sent = -1e9  # so the wait tells it at once: it's quicker than the supply
        try:
            if self.pico.driven:  # without power, its wheel would only coast
                self.pico.turn = Turn.BRAKE
                self.wait(0.5)
        finally:
            self._cut(watcher)

    def _cut(self, watcher: Watcher) -> None:
        self.pico.power, self.pico.pulse = False, Pulse.LISTEN
        self._sent = -1e9
        try:
            self.wait(0)
            self.wait(GAP)  # the supply may be busy with a command that was cut short
            self.supply.off()
            watcher.done()  # not reached if that failed, so the guardian goes on trying
        finally:
            self.pico.outputs, self.pico.turn = Output(0), Turn.NOTHING
            self.wait(0.1)
            self._closing = False

    def set_volts(self, name: str, volts: float, amps: float) -> None:
        """Another voltage, with the power on."""
        self._within(name, volts, amps)
        self.supply.disarm_over_current()  # the board's capacitors draw a rush
        self.supply.set(volts, amps)
        self._settle(volts)
        self.supply.arm_over_current()

    # ---- recording ----

    @contextmanager
    def record(self) -> Generator[Recording]:
        """A recording with a hole in it isn't one."""
        before = self.pico.state.dropped if self.pico.state else 0
        self.pico.recording = recording = Recording()
        self.pico.send()
        yield recording
        self.wait(0.1)
        self.pico.recording = None
        self.pico.send()
        self.wait(0.1)
        times = [t for t, _ in recording.samples]
        holes = any(b - a > 0.00025 for a, b in zip(times, times[1:], strict=False))
        if self.pico.state is None or self.pico.state.dropped != before or holes:
            raise BenchError("part of the recording was lost")
        if not times:
            raise BenchError("nothing was recorded")

    # ---- the robot ----

    def acknowledge(self) -> None:
        """Clears whatever stop is there from switching on."""
        self.wait_for("the safety Pico", lambda: self.robot.status is not None, 5)

        def clear() -> bool:
            s = self.status()
            return s.stop_id == 0 or self.robot.clear()

        self.wait_for("the safety Pico to clear its stop", clear, 15)
