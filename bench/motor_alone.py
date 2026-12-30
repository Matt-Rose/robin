"""One motor on the bench by itself. Is a 12.8 V battery enough for him, or does he need
19.2 V? The steps and their limits are hardware's: work order 31, Notes.

Voltages here are the motor's. The supply is set higher, because of the diode."""

from dataclasses import dataclass, field
from statistics import mean

from bench import BenchError
from bench.analysis import braking, levels, time_to_stop
from bench.pico import Motor, Output, Recording, Turn
from bench.results import Ask
from bench.rig import Rig
from bench.run import Experiment, Measures, Run

DIODE = 0.5  # V. HARDWARE.md, "The bench rig"
AMPS = 3.2
SPEEDS = (48, 95)  # rpm: 250 and 500 mm/s
STOPS = ((48, 20), (95, 5))  # from each speed, how many times
STEADY = 2.0  # s, by when it should be at its speed
SPEED_LOOP = 2  # the only mode in which it brakes


@dataclass
class Watched:
    rpm: list[tuple[float, int]] = field(default_factory=list[tuple[float, int]])
    amps: list[tuple[float, float]] = field(default_factory=list[tuple[float, float]])
    own: list[tuple[float, float]] = field(default_factory=list[tuple[float, float]])

    def most_amps(self, until: float = 1e9) -> float:
        return max(a for t, a in self.amps if t <= until)

    def steady_amps(self) -> float:
        return round(mean(a for t, a in self.amps if t > STEADY), 3)

    def own_amps(self) -> float:
        """What the motor itself says, once it's steady. The safety controller goes by
        this one, to notice that he's pushing on something."""
        return round(mean(a for t, a in self.own if t > STEADY), 3)

    def furthest_from(self, rpm: int) -> float:
        """The worst whole second, as a fraction of the speed asked for."""
        seconds: dict[int, list[int]] = {}
        for t, v in self.rpm:
            if t > STEADY:
                seconds.setdefault(int(t), []).append(v)
        return max((mean(v) / rpm - 1 for v in seconds.values()), key=abs)


def _watch(rig: Rig, seconds: float, answers: bool = True) -> Watched:
    """The supply takes a sixth of a second to say its current, so shorter peaks are
    missed. The motor speaks only when it's spoken to."""
    seen, began = Watched(), rig.clock()
    while (at := rig.clock() - began) < seconds:
        volts, amps = rig.supply.reading()
        if answers and rig.motor().age > 100:  # perhaps because it has no power
            volts, _ = rig.supply.reading()
        if volts < rig.supply.volts - 0.3:
            raise BenchError(
                f"the supply has fallen to {volts} V: it's holding the current down, or"
                " it has tripped"
            )
        seen.amps.append((at, amps))
        if answers:
            motor = _motor(rig)
            seen.rpm.append((at, motor.rpm))
            seen.own.append((at, motor.ma / 1000))
    return seen


def _motor(rig: Rig) -> Motor:
    motor = rig.motor()
    if motor.age > 100:
        raise BenchError("the motor has stopped answering")
    return motor


def _wakes(rig: Rig) -> Measures:
    """Nothing has been said to it since its power came on. Asking changes nothing."""
    rig.pico.motor(Turn.ASK)
    rig.wait_for("the motor to answer. Is it ID 1?", lambda: rig.motor().age < 100, 2)
    first = _motor(rig)
    rig.wait(1)
    later = _motor(rig)
    turned = abs((later.at - first.at + 128) % 256 - 128)
    if later.mode != SPEED_LOOP:
        raise BenchError(f"it woke in mode {later.mode}, where it wouldn't brake")
    return {
        "wakes_in_mode": later.mode,
        "moves_as_it_wakes": turned > 2 or later.rpm != 0,
    }


def _check_volts(run: Run, volts: float) -> float:
    with run.record() as recording:
        run.rig.wait(0.1)
    found = run.calibration.volts(0, mean(v for _, v in levels(recording, 0)))
    if abs(found - volts) > 0.4:
        raise BenchError(
            f"channel 0 says {found:.2f} V and the motor should have about {volts}."
            " Is it on the motor's side of the diode?"
        )
    return round(found, 2)


def runs(run: Run) -> tuple[bool, Measures]:
    rig, found, wrong = run.rig, Measures(), list[str]()
    for volts in run.at:
        stops: list[tuple[int, Recording]] = []
        with rig.powered("motor", volts + DIODE, AMPS, run.answers, Output(0)):
            one = _wakes(rig) | {"volts_at_rest": _check_volts(run, volts)}
            for rpm in SPEEDS:
                rig.pico.motor(Turn.SPEED, rpm)
                seen = _watch(rig, 10)
                one[f"{rpm} rpm"] = {
                    "error": round(seen.furthest_from(rpm), 3),
                    "amps_starting": seen.most_amps(1),
                    "amps_steady": seen.steady_amps(),
                    "amps_most": seen.most_amps(),
                    "own_amps": seen.own_amps(),
                }
            for rpm, times in STOPS:
                stops += [(rpm, _stop_from(run, rpm)) for _ in range(times)]
            one["errors"] = _motor(rig).errors
        highest = max(v for _, r in stops for _, v in levels(r, 0))
        one["volts_most"] = round(run.calibration.volts(0, highest), 2)
        for rpm, times in STOPS:
            told = [r for v, r in stops if v == rpm]
            one[f"braking from {rpm} rpm"] = {
                "times": times,
                "begins_s": _spread([braking(r, 1).delay for r in told]),
                "stops_s": _spread([time_to_stop(r, 1) for r in told]),
            }
        found[f"{volts} V"] = one
        wrong += _faults(one, volts, run.limits)
    return not wrong, found | {"wrong": wrong}


def _stop_from(run: Run, rpm: int) -> Recording:
    rig = run.rig
    rig.pico.motor(Turn.SPEED, rpm)
    rig.wait(1.2)
    with run.record() as recording:
        rig.wait(0.4)
        rig.pico.motor(Turn.BRAKE)
        rig.wait_for("the wheel to stop", lambda: _motor(rig).rpm == 0, 3)
        rig.wait(0.05)
    return recording


def _spread(values: list[float]) -> Measures:
    return {
        "least": round(min(values), 3),
        "mean": round(mean(values), 3),
        "most": round(max(values), 3),
    }


def _faults(one: Measures, volts: float, limits: dict[str, float]) -> list[str]:
    if volts < limits["judged_from_v"]:
        return []
    wrong = list[str]()
    for rpm in SPEEDS:
        if abs(one[f"{rpm} rpm"]["error"]) > limits["speed_error"]:
            wrong.append(f"{volts} V: it can't hold {rpm} rpm")
        if one[f"{rpm} rpm"]["amps_most"] >= limits["below_a"]:
            wrong.append(f"{volts} V: too much current at {rpm} rpm")
    if one["errors"]:
        wrong.append(f"{volts} V: it reported error {one['errors']:#04x}")
    if one["volts_most"] >= limits["below_v"]:
        wrong.append(f"{volts} V: braking lifted the voltage too far")
    return wrong


def pulls(run: Run) -> tuple[bool, Measures]:
    rig, found, wrong = run.rig, Measures(), list[str]()
    first = run.at[0] + DIODE
    with rig.powered("motor", first, AMPS, run.answers, Output(0)):
        found |= _wakes(rig)
        for volts in run.at:
            if volts != run.at[0]:
                rig.set_volts("motor", volts + DIODE, AMPS)
            _check_volts(run, volts)
            rig.announce(f"Pulling at {volts} volts. Read the scale.")
            rig.pico.motor(Turn.SPEED, 10)
            seen = _watch(rig, 3)
            rig.pico.motor(Turn.BRAKE)
            still_turning = max(abs(v) for t, v in seen.rpm if t > STEADY)
            most = seen.most_amps()
            found[f"{volts} V"] = {
                "amps_most": most,
                "own_amps": seen.own_amps(),
                "errors_so_far": _motor(rig).errors,
            }
            if still_turning > 3:
                wrong.append(f"{volts} V: the wheel wasn't held")
            if volts >= run.limits["judged_from_v"] and most >= run.limits["below_a"]:
                wrong.append(f"{volts} V: too much current")
            rig.wait(10)
    return not wrong, found | {"wrong": wrong}


def goes_quiet(run: Run) -> tuple[bool, Measures]:
    """Silence is asked for, so the bench Pico doesn't brake it. It still would if this
    Mac went quiet too, and it still cuts the power."""
    rig, volts = run.rig, run.at[0]
    with rig.powered("motor", volts + DIODE, AMPS, run.answers, Output(0)):
        woke = _wakes(rig)
        _check_volts(run, volts)
        rig.pico.motor(Turn.SPEED, 48)
        before = _watch(rig, 4)
        rig.announce("Watch the wheel. It's hearing nothing now.")
        rig.pico.motor(Turn.NOTHING)
        during = _watch(rig, 3, answers=False)
        rig.pico.motor(Turn.ASK)
        rig.wait_for("the motor to answer", lambda: rig.motor().age < 30, 1)
        after = rig.motor().rpm
        rig.pico.motor(Turn.BRAKE)
        rig.wait(2)

        rig.pico.motor(Turn.SPEED, 48)
        rig.wait(3)
        rig.announce("Now pull out the motor's data cable, and watch the wheel.")
        rig.wait_for("the cable to come out", lambda: rig.motor().age > 200, 40)
        unplugged = _watch(rig, 3, answers=False)
    return True, woke | {
        "amps_running": before.steady_amps(),
        "told nothing": {
            "amps": [a for _, a in during.amps],
            "rpm_after": after,
        },
        "cable out": {"amps": [a for _, a in unplugged.amps]},
    }


_LIMITS = {"speed_error": 0.05, "below_a": 3.0, "below_v": 20.0, "judged_from_v": 12.0}
_NEWTONS = 18.0  # 0.9 Nm at the tyre: 1.5 times what a 15 mm step should need
_KG = round(_NEWTONS / 9.81 + 0.005, 2)  # luggage scales say kg
_FREE = "One motor, clamped, its wheel clear of everything. NO SAFETY BOARD. Channel 0"
_BOARD = " on the motor's side of the diode. The motor's data cable on the RS485 board."


def _runs(name: str, at: tuple[float, ...]) -> Experiment:
    quiet = "Would it do in a quiet room, at {} rpm?"
    return Experiment(
        name,
        "Speed, current and braking at each voltage. HIS WHEEL TURNS.",
        wiring=_FREE + _BOARD,
        profile="motor",
        volts=max(at) + DIODE,
        amps=AMPS,
        limits=_LIMITS,
        timed=True,
        measures=0,
        run=runs,
        at=at,
        asks={
            f"quiet_{rpm}": Ask(quiet.format(rpm), words=("yes", "no"), wanted="yes")
            for rpm in SPEEDS
        },
    )


def _pulls(name: str, at: tuple[float, ...]) -> Experiment:
    return Experiment(
        name,
        "How hard it pulls when it's held still, at each voltage.",
        wiring="One motor, clamped. NO SAFETY BOARD. A cord round its tyre to a luggage"
        " scale fixed to the bench, already taut. Channel 0" + _BOARD,
        profile="motor",
        volts=max(at) + DIODE,
        amps=AMPS,
        limits={k: _LIMITS[k] for k in ("below_a", "judged_from_v")}
        | {"least_kg": _KG},
        measures=0,
        run=pulls,
        at=at,
        asks={
            f"kg_{volts}": Ask(
                f"What did the scale say at {volts} V, in kg?",
                least=_KG if volts >= _LIMITS["judged_from_v"] else None,
            )
            for volts in at
        },
    )


_DOES = ("holds", "coasts", "brakes")
MOTOR_ALONE = (
    _runs("motor-runs", (11.0, 12.0, 12.8, 14.6)),
    _pulls("motor-pulls", (11.0, 12.0, 12.8, 14.6)),
    Experiment(
        "motor-quiet",
        "What it does when it stops hearing anything. HIS WHEEL TURNS, AND MAY GO ON"
        " TURNING. Nobody touches it until it has stopped.",
        wiring=_FREE
        + _BOARD
        + " Somebody ready to pull that cable out when they're told.",
        profile="motor",
        volts=12.8 + DIODE,
        amps=AMPS,
        limits={},
        measures=0,
        run=goes_quiet,
        at=(12.8,),
        asks={
            "told_nothing": Ask("What did the wheel do, told nothing?", words=_DOES),
            "cable_out": Ask("And with its cable out?", words=_DOES),
        },
    ),
    _runs("motor-runs-19v", (19.0,)),
    _pulls("motor-pulls-19v", (19.0,)),
)
