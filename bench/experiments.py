"""The tests. Each has its limits written down here, before it's ever run. The motor's,
alone on the bench, are in motor_alone.py."""

import math
from statistics import mean
from typing import Any

from bench import BenchError, Refused
from bench.analysis import (
    Kind,
    braking,
    contact_closes,
    contact_opens,
    falls_below,
    frames,
    levels,
    pulses,
    time_constant,
)
from bench.motor_alone import MOTOR_ALONE
from bench.pico import HEALTHY, Output, Pulse, Recording
from bench.results import Calibration, Result
from bench.rig import Answers, Rig
from bench.run import Experiment, Measures, Run, config
from robin.safety_link import State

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


def _pulsed_long_enough(recording: Recording) -> bool:
    """For longer than the relay's hold takes to build up."""
    edges = pulses(recording)
    train = 0.0
    for a, b in zip(edges, edges[1:], strict=False):
        train = train + b - a if b - a < 0.02 else 0.0
    return train > 0.7


def _let_go(run: Run, way: str) -> tuple[float, float]:
    rig = run.rig
    rig.acknowledge()
    with run.record() as recording:
        rig.speeds = (0, 0)

        rig.wait_for(
            "the relay to be held closed", lambda: _pulsed_long_enough(recording), 4
        )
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


# ---- the gate of the relay's transistor ----


def gate(run: Run) -> tuple[bool, Measures]:
    """The bench Pico makes the pulse, so that it can stick. The safety Pico is held in
    reset throughout."""
    rig, limits, reset = run.rig, run.limits, HEALTHY & ~Output.RUNNING
    falls: dict[str, list[float]] = {"low": [], "high": []}
    with rig.powered("safety_board", 13.2, 1.0, run.answers, reset):
        pulsing = _pulsing(run)
        rig.pico.outputs = reset & ~Output.CHARGER_WIRE_CLEAR
        _, grounded = _pulsing(run)
        rig.pico.outputs = reset
        for _ in range(5):
            falls["low"].append(_falls(run, Pulse.LOW, 0.2))
            falls["high"].append(_falls(run, Pulse.HIGH, 0.8))
    ok = _healthy(pulsing, limits) and grounded <= limits["grounded_v"]
    for way, took in falls.items():
        ok &= limits[f"{way}_least_s"] <= min(took)
        ok &= max(took) <= limits[f"{way}_most_s"]
    return ok, {
        "pulsing_v": pulsing,
        "grounded_v": grounded,
        "falls_s, stuck low": falls["low"],
        "falls_s, stuck high": falls["high"],
    }


def gate_live(run: Run) -> tuple[bool, Measures]:
    """The same, with the safety Pico's own program pulsing."""
    rig = run.rig
    with rig.powered("safety_board", 13.2, 1.0, run.answers):
        rig.acknowledge()
        with run.record() as recording:
            rig.speeds = (0, 0)
            rig.wait_for(
                "it to pulse steadily", lambda: _pulsed_long_enough(recording), 4
            )
        rig.speeds = None
    last = pulses(recording)[-1]
    volts = _gate_volts(run, recording, last - 0.2, last)
    return _healthy(volts, run.limits), {"pulsing_v": volts}


def _healthy(volts: tuple[float, float], limits: dict[str, float]) -> bool:
    return limits["least_v"] <= volts[0] and volts[1] <= limits["most_v"]


def _gate_volts(
    run: Run, recording: Recording, start: float, end: float
) -> tuple[float, float]:
    """The least and the most. It ripples a little with each pulse."""
    seen = [v for t, v in levels(recording, 2) if start <= t <= end]
    low, high = (run.calibration.volts(2, v) for v in (min(seen), max(seen)))
    return round(low, 2), round(high, 2)


def _pulsing(run: Run) -> tuple[float, float]:
    rig = run.rig
    rig.pico.pulse = Pulse.PULSING
    rig.wait(0.7)
    with run.record() as recording:
        rig.wait(0.2)
    if len(pulses(recording)) < 30:
        raise BenchError("the bench Pico isn't pulsing")
    return _gate_volts(run, recording, 0, math.inf)


def _falls(run: Run, stuck: Pulse, wait: float) -> float:
    """From the pulse's last edge until the transistor is off for certain."""
    rig = run.rig
    rig.pico.pulse = Pulse.PULSING
    rig.wait(0.7)
    with run.record() as recording:
        rig.wait(0.1)
        rig.pico.pulse = stuck
        rig.pico.send()
        rig.wait(wait)
    last = [(t, v) for t, k, v in recording.events if k == Kind.PULSE][-1]
    if last[1] != (stuck is Pulse.HIGH):
        raise BenchError("the pulse didn't stick as it was asked to")
    off = run.limits["off_v"] / run.calibration.volts_per_count[2]
    took = falls_below(recording, 2, off + run.calibration.zero[2], last[0])
    if took is None:
        raise BenchError(f"the gate never fell to {run.limits['off_v']} V")
    return round(took, 4)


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
            wiring="Safety board with its sensors. Motors unplugged. Channel 0 on the"
            " motors' supply, after the relay. Debug probe connected.",
            profile="safety_board",
            volts=13.2,
            amps=1.0,
            # Least: the brake has to finish after a crash. Most: what the safety Pico
            # accepts as a healthy release. safety-controller/README.md, the relay.
            limits={"least_s": 0.243, "most_s": config("relay_latest") / 1000},
            timed=True,
            run=relay_open,
            halts=True,
        ),
        Experiment(
            "gate",
            "The gate of the relay's transistor: its voltage while pulsing and with the"
            " charger's wire grounded, and how soon it falls if the pulse sticks.",
            wiring="Safety board. No sensors needed. Motors unplugged. Channel 2 on the"
            " gate, through its follower. GP9 to the pulse through 1k. The relay's"
            " coil, or 91 ohm 5 W in its place.",
            profile="safety_board",
            volts=13.2,
            amps=1.0,
            # From hardware: work order 47, Notes. The transistor is off for certain at
            # 0.65 V, and on at 2.5. Calculated from the parts' tolerances, before
            # anything was measured.
            limits={"least_v": 2.6, "most_v": 4.6, "grounded_v": 0.65, "off_v": 0.65}
            | {"low_least_s": 0.030, "low_most_s": 0.050}
            | {"high_least_s": 0.170, "high_most_s": 0.270},
            timed=True,
            run=gate,
        ),
        Experiment(
            "gate-live",
            "The gate's voltage with the safety Pico's own program pulsing.",
            wiring="As gate, with its sensors.",
            profile="safety_board",
            volts=13.2,
            amps=1.0,
            limits={"least_v": 2.6, "most_v": 4.6},
            run=gate_live,
        ),
        Experiment(
            "battery",
            "The safety Pico's battery reading, against a calibrated one.",
            wiring="Safety board. Motors unplugged. Channel 1 on the supply.",
            profile="safety_board",
            volts=14.4,
            amps=1.0,
            limits={"error_v": 0.1},  # its lights change colour 0.5 V apart
            measures=1,
            run=battery,
        ),
        Experiment(
            "motors-answer",
            "From the relay closing to both motors answering.",
            wiring="Safety board with its sensors and motors, wheels off the ground."
            " Channel 0 on the motors' supply. Both sides of the motors' line.",
            profile="robot",
            volts=13.2,
            amps=3.2,
            # Arming gives up after 2 s, and its relay test may take 0.75 of them.
            limits={"most_s": 1.2},
            timed=True,
            run=motors_answer,
        ),
        Experiment(
            "brake",
            "From a brake frame to the motors slowing, and how fast they slow.",
            wiring="As motors-answer. HIS WHEELS TURN AT FULL SPEED.",
            profile="robot",
            volts=13.2,
            amps=3.2,
            # Stopping distances assume 10 ms, and each motor replies every 10.
            limits={"delay_s": 0.02},
            timed=True,
            run=brake,
        ),
        *MOTOR_ALONE,
    )
}
TIMING = Experiment(
    "timing",
    "The bench Pico's own clock and sampling, against a known resistor and capacitor.",
    wiring="Nothing powered. Capacitor from channel 0 to ground, with the resistor"
    " across it.",
    profile="",
    volts=0,
    amps=0,
    limits={"error": 0.06},  # a 5% capacitor and a 1% resistor
    run=timing,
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
    if experiment.at:
        settings["at_volts"] = experiment.at
    if experiment.halts and rig.halt is None:
        raise Refused(f"{experiment.name} needs the debug probe: --probe")
    result = Result(experiment.name, settings, dict(experiment.limits), simulated)
    result.firmware = firmware
    result.asks = dict(experiment.asks)
    recordings: list[Recording] = []
    try:
        result.passed, result.measures = experiment.run(
            Run(
                rig,
                answers,
                result.limits,
                calibration,
                recordings,
                settings,
                experiment.at,
            )
        )
    except Refused:
        raise  # nothing was run
    except Exception as e:  # the power is already off by now
        result.error = str(e) if isinstance(e, BenchError) else repr(e)
    return result, recordings
