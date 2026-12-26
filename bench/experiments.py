"""The tests. Each has its limits written down here, before it's ever run."""

import math
import re
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from bench import BenchError, Refused
from bench.analysis import (
    Kind,
    braking,
    contact_closes,
    contact_opens,
    frames,
    pulses,
    time_constant,
)
from bench.pico import Output, Recording
from bench.results import Calibration, Result
from bench.rig import Answers, Rig
from robin.safety_link import State

CONFIG = Path(__file__).parent.parent / "safety-controller" / "core" / "config.hpp"
Measures = dict[str, Any]


def config(name: str) -> float:
    """A number that the safety controller uses. Its one home is there."""
    found = re.search(rf"\b{name} = ([\d.]+)", CONFIG.read_text())
    if not found:
        raise BenchError(f"{name} isn't in config.hpp")
    return float(found[1])


@dataclass
class Run:
    rig: Rig
    answers: Answers
    limits: dict[str, float]
    calibration: Calibration
    recordings: list[Recording]
    settings: dict[str, Any]

    @contextmanager
    def record(self) -> Generator[Recording]:
        with self.rig.record() as recording:
            self.recordings.append(recording)  # now, or a test that fails would lose it
            yield recording


@dataclass(frozen=True)
class Experiment:
    name: str
    what: str
    wiring: str
    profile: str
    volts: float
    amps: float
    limits: dict[str, float]
    needs_motors: bool
    timed: bool  # it means nothing unless the bench Pico's timing has been checked
    measures: int | None  # the channel that it needs calibrated
    run: Callable[[Run], tuple[bool, Measures]]
    halts: bool = False  # so it needs the debug probe


# ---- the relay lets go by itself ----


def relay_open(run: Run) -> tuple[bool, Measures]:
    rig, found = run.rig, dict[str, list[tuple[float, float]]]()
    with rig.powered("safety_board", 13.2, 1.0, run.answers):
        for way in ("held in reset", "halted"):
            found[way] = [_let_go(run, way) for _ in range(5)]
    holds = [h for some in found.values() for h, _ in some]
    falls = [f for some in found.values() for _, f in some]
    ok = run.limits["least_s"] <= min(holds) and max(holds) <= run.limits["most_s"]
    measures: Measures = {
        f"hold_s, {way}": [round(h, 4) for h, _ in some] for way, some in found.items()
    }
    # The safety Pico times its relay by this fall. README: over 7 V/s.
    return ok, measures | {"supply_falls_v_s": round(min(falls), 1)}


def _let_go(run: Run, way: str) -> tuple[float, float]:
    rig = run.rig
    rig.acknowledge()
    with run.record() as recording:
        rig.speeds = (0, 0)

        def full() -> bool:
            """It has pulsed for longer than the relay's hold takes to build up."""
            edges = pulses(recording)
            train = 0.0
            for a, b in zip(edges, edges[1:], strict=False):
                train = train + b - a if b - a < 0.02 else 0.0
            return train > 0.7

        rig.wait_for("the relay to be held closed", full, 4)
        if way == "halted":
            assert rig.halt is not None, "refused before it began"
            rig.wait_for("the debug probe", rig.halt().finished, 10)
        else:
            rig.pico.outputs &= ~Output.RUNNING
        rig.speeds = None
        rig.wait(1.0)
    last = pulses(recording)[-1]
    rig.pico.outputs |= Output.RUNNING
    rig.robot.status = None  # what it said before that doesn't count
    opening = contact_opens(recording, last)
    return opening.at - last, opening.falls * 13.2


# ---- its battery reading ----


def battery(run: Run) -> tuple[bool, Measures]:
    rig, errors = run.rig, dict[str, float]()
    with rig.powered("safety_board", 14.4, 1.0, run.answers):
        for volts in (14.4, 13.2, 12.5, 12.0):
            rig.set_volts("safety_board", volts, 1.0)
            _steady(rig)
            with run.record() as recording:
                rig.wait(0.3)
            true = run.calibration.volts(
                1, mean(three[1] for _, three in recording.samples)
            )
            errors[f"{volts}"] = round(rig.status().battery_mv / 1000 - true, 3)
    ok = all(abs(e) <= run.limits["error_v"] for e in errors.values())
    return ok, {"error_v, by supply": errors}


def _steady(rig: Rig) -> None:
    """Its reading is smoothed over about 5 s."""
    until = rig.clock() + 90
    rig.wait(3)
    while rig.clock() < until:
        before = rig.status().battery_mv
        rig.wait(3)
        if abs(rig.status().battery_mv - before) <= 3:
            return
    raise BenchError("the battery reading never settled")


# ---- the motors start up ----


def motors_answer(run: Run) -> tuple[bool, Measures]:
    rig, took = run.rig, list[float]()
    with rig.powered("robot", 13.2, 3.2, run.answers):
        for _ in range(3):
            rig.acknowledge()
            with run.record() as recording:
                rig.speeds = (0, 0)
                rig.wait_for(
                    "it to be ready to drive",
                    lambda: rig.status().state is State.RUN,
                    4,
                )
            replies = frames(recording, Kind.FROM_MOTORS)
            if {f.motor for f in replies} != {1, 2}:
                raise BenchError("a motor didn't answer")
            closed = contact_closes(recording)
            first = [
                min(f.start for f in replies if f.motor == motor and f.start > closed)
                for motor in (1, 2)
            ]
            took.append(round(max(first) - closed, 4))
            rig.speeds = None
            rig.wait(1.5)
    return max(took) <= run.limits["most_s"], {"both_answer_s": took}


# ---- the brake ----


def brake(run: Run) -> tuple[bool, Measures]:
    rig, delays, rates = run.rig, list[float](), list[float]()
    speed = int(config("v_forward"))
    with rig.powered("robot", 13.2, 3.2, run.answers):
        for _ in range(3):
            rig.acknowledge()
            rig.speeds = (0, 0)
            rig.wait_for(
                "it to be ready to drive", lambda: rig.status().state is State.RUN, 4
            )
            rig.speeds = (speed, speed)
            rig.wait(2)
            with run.record() as recording:
                rig.wait(0.5)
                rig.pico.outputs &= ~Output.LEFT_RELEASED  # as if he'd bumped it
                rig.pico.send()
                rig.wait(1)
            rig.speeds = None
            rig.pico.outputs |= Output.LEFT_RELEASED
            per_rpm = 2 * math.pi * config("wheel_radius") / 60  # mm/s
            for motor in (1, 2):
                b = braking(recording, motor)
                delays.append(round(b.delay, 4))
                rates.append(round(b.rate * per_rpm))
            rig.wait(0.5)
    return max(delays) <= run.limits["delay_s"], {
        "delay_s": delays,
        "rate_mm_s2, wheels off the ground": rates,
    }


# ---- the bench itself ----


def timing(run: Run) -> tuple[bool, Measures]:
    """No power: the bench Pico charges a known capacitor and lets it go."""
    rig, expected = run.rig, float(run.settings["time_constant_s"])
    rig.pico.outputs = Output.TIMING_CHECK
    rig.wait(6 * expected + 0.1)
    with run.record() as recording:
        rig.wait(0.05)
        rig.pico.outputs = Output(0)
        rig.pico.send()
        rig.wait(3 * expected)
    found = time_constant(recording)
    error = found / expected - 1
    return abs(error) <= run.limits["error"], {
        "time_constant_s": round(found, 5),
        "error": round(error, 4),
    }


EXPERIMENTS = {
    e.name: e
    for e in (
        Experiment(
            "relay-open",
            "How long the relay holds with the safety Pico held in reset, or halted.",
            "Safety board with its sensors. Motors unplugged. Channel 0 on the motors'"
            " supply, after the relay. Debug probe connected.",
            "safety_board",
            13.2,
            1.0,
            # Least: the brake has to finish after a crash. Most: what the safety Pico
            # accepts as a healthy release. safety-controller/README.md, the relay.
            {"least_s": 0.243, "most_s": config("relay_latest") / 1000},
            False,
            True,
            None,
            relay_open,
            halts=True,
        ),
        Experiment(
            "battery",
            "The safety Pico's battery reading, against a calibrated one.",
            "Safety board. Motors unplugged. Channel 1 on the supply.",
            "safety_board",
            14.4,
            1.0,
            {"error_v": 0.1},  # its lights change colour 0.5 V apart
            False,
            False,
            1,
            battery,
        ),
        Experiment(
            "motors-answer",
            "From the relay closing to both motors answering.",
            "Safety board with its sensors and motors, wheels off the ground. Channel 0"
            " on the motors' supply. Both sides of the motors' line.",
            "robot",
            13.2,
            3.2,
            # Arming gives up after 2 s, and its relay test may take 0.75 of them.
            {"most_s": 1.2},
            True,
            True,
            None,
            motors_answer,
        ),
        Experiment(
            "brake",
            "From a brake frame to the motors slowing, and how fast they slow.",
            "As motors-answer. HIS WHEELS TURN AT FULL SPEED.",
            "robot",
            13.2,
            3.2,
            # Stopping distances assume 10 ms, and each motor replies every 10.
            {"delay_s": 0.02},
            True,
            True,
            None,
            brake,
        ),
    )
}
TIMING = Experiment(
    "timing",
    "The bench Pico's own clock and sampling, against a known resistor and capacitor.",
    "Nothing powered. Capacitor from channel 0 to ground, with the resistor across it.",
    "",
    0,
    0,
    {"error": 0.06},  # a 5% capacitor and a 1% resistor
    False,
    False,
    None,
    timing,
)


def perform(
    experiment: Experiment,
    rig: Rig,
    answers: Answers,
    calibration: Calibration,
    simulated: bool,
    firmware: str = "unknown",
    **settings: Any,
) -> tuple[Result, list[Recording]]:
    """Runs it, and always comes back with a result: a test that broke has failed."""
    settings |= {
        "profile": experiment.profile,
        "volts": experiment.volts,
        "amps": experiment.amps,
        "said_to_be": vars(answers),
        "calibration": vars(calibration),
    }
    if experiment.halts and rig.halt is None:
        raise Refused(f"{experiment.name} needs the debug probe: --probe")
    result = Result(experiment.name, settings, dict(experiment.limits), simulated)
    result.firmware = firmware
    recordings: list[Recording] = []
    try:
        result.passed, result.measures = experiment.run(
            Run(rig, answers, result.limits, calibration, recordings, settings)
        )
    except Refused:
        raise  # nothing was run
    except Exception as e:  # the power is already off by now
        result.error = str(e) if isinstance(e, BenchError) else repr(e)
    return result, recordings
