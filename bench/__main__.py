"""Runs a test on the bench. See README.md.

python -m bench list
python -m bench run relay-open --trip 15 --fuse 2 --pretend
"""

import argparse
import json
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

import serial

from bench import BenchError
from bench.experiments import EXPERIMENTS, TIMING, Experiment, perform
from bench.floor import Film, Session, answer, save_answer
from bench.guardian import Guardian
from bench.ports import ComesAndGoes, Nothing
from bench.probe import Probe
from bench.results import HERE, Calibration, answer as add_answer, commit, save
from bench.rig import Answers, Rig, say
from bench.simulated import PretendBench

DIVIDER = 115e3  # ohms: what channel 0 itself puts across the capacitor
TIMING_LASTS = 24 * 3600.0  # s
LOW, HIGH = 12.0, 14.4  # V, to calibrate at
FIRMWARE = HERE.parent / "safety-controller" / "firmware"


class Memory:
    """What this Mac knows about this bench: its calibration, and when its timing was
    last checked. Not in the repository. A pretend bench has its own."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._d: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}

    def _write(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._d, indent=2) + "\n")

    @property
    def calibration(self) -> Calibration:
        if (c := self._d.get("calibration")) is None:
            return Calibration()
        return Calibration(
            tuple(c["volts_per_count"]), tuple(c["zero"]), tuple(c["measured"])
        )

    @calibration.setter
    def calibration(self, c: Calibration) -> None:
        self._d["calibration"] = vars(c)
        self._write()

    @property
    def counts(self) -> list[list[float]] | None:
        """Of channels 0 and 1, at LOW and then at HIGH."""
        return self._d.get("counts")

    @counts.setter
    def counts(self, counts: list[list[float]]) -> None:
        self._d["counts"] = counts
        self._write()

    @property
    def loaded(self) -> str | None:
        """The commit that this last loaded onto the safety Pico."""
        return self._d.get("loaded")

    @loaded.setter
    def loaded(self, code: str) -> None:
        self._d["loaded"] = code
        self._write()

    def timing_checked(self, passed: bool, now: float) -> None:
        self._d["timing"] = now if passed else None
        self._write()

    def why_not(self, experiment: Experiment, now: float) -> str | None:
        checked = self._d.get("timing")
        if experiment.timed and (checked is None or now - checked > TIMING_LASTS):
            return "check the timing first: python -m bench timing"
        channel = experiment.measures
        if channel is not None and not self.calibration.measured[channel]:
            return f"calibrate channel {channel} first: python -m bench calibrate"
        return None


def arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m bench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="the tests, their wiring and their limits")

    def command(name: str, help: str) -> argparse.ArgumentParser:
        c = commands.add_parser(name, help=help)
        c.add_argument("--pretend", action="store_true", help="on a simulated bench")
        return c

    def ports(c: argparse.ArgumentParser) -> None:
        for port in ("supply", "pico", "robot"):
            c.add_argument(f"--{port}", metavar="PORT")

    def answers(c: argparse.ArgumentParser) -> None:
        # No defaults: ask whoever is at the bench, every time.
        c.add_argument("--trip", type=float, required=True, help="V, on its panel")
        c.add_argument("--fuse", type=float, required=True, help="A")
        c.add_argument(
            "--attended", action="store_true", help="somebody is at the bench"
        )

    run = command("run", "one test")
    run.add_argument("test", choices=EXPERIMENTS)
    load = commands.add_parser("load", help="builds the safety Pico's, and loads it")
    load.add_argument("--pico", metavar="PORT", required=True)
    for c in (run, load):
        c.add_argument(
            "--probe", nargs="?", const="", metavar="SERIAL", help="the debug probe"
        )
    calibrate = command("calibrate", "reads channels 0 and 1 at two voltages")
    timing = command("timing", "checks the bench Pico against a known capacitor")
    timing.add_argument("--ohms", type=float, required=True)
    timing.add_argument("--microfarads", type=float, required=True)
    meter = command("meter", "what a handheld meter said while calibrating")
    meter.add_argument("channel", type=int, choices=(0, 1))
    meter.add_argument("low", type=float)
    meter.add_argument("high", type=float)
    said = commands.add_parser("answer", help="what the person saw, for one result")
    said.add_argument("result", type=Path)
    said.add_argument("said", nargs="+", type=named, metavar="NAME=ANSWER")
    stops = commands.add_parser("stops", help="his braking, from stops on the floor")
    stops.add_argument("folders", nargs="+", type=Path, help="one for each session")
    film = commands.add_parser("film", help="what somebody read off a film of one stop")
    film.add_argument("recording", type=Path)
    film.add_argument("--fps", type=float, required=True, help="as it was filmed")
    film.add_argument("frames", nargs="+", type=frame, metavar="FRAME:MM")
    for c in (run, calibrate, timing):
        ports(c)
    for c in (run, calibrate):
        answers(c)
    return parser.parse_args(argv)


def named(text: str) -> tuple[str, str]:
    name, said = text.split("=")
    return name, said


def frame(text: str) -> tuple[int, float]:
    number, mm = text.split(":")
    return int(number), float(mm)


def stops(folders: list[Path], folder: Path) -> int:
    sessions = [Session.read(f, n) for n, f in enumerate(folders, 1)]
    for session in sessions:
        for stop, path in zip(session.stops, session.files, strict=True):
            line = f"{stop.name:>5}  {path.name:30} {stop.plan['speed']:5} mm/s  "
            if stop.why_not:
                print(f"{line}DOESN'T COUNT: {stop.why_not}")
                continue
            film = "" if stop.film is None else f"  by film {stop.film:.0f}"
            slid = "  HIS WHEELS SLID" if stop.slid else ""
            print(
                f"{line}{stop.rate:5.0f} mm/s^2  by wheels {stop.wheels:.0f}{film}"
                f"  began {stop.delay_ms:.0f} ms late  turned {stop.turned_deg:.1f} deg"
                f"{slid}"
            )
    found = answer(sessions)
    print(found.says)
    saved = save_answer(sessions, found, commit(), folder, datetime.now(UTC))
    print(f"saved: {saved}")
    return 0 if found.decel is not None else 1


def make_rig(a: argparse.Namespace) -> Rig:
    if getattr(a, "pretend", False):
        experiment = EXPERIMENTS.get(getattr(a, "test", ""))
        bench = PretendBench(experiment.profile if experiment else "robot")
        if a.command == "timing":
            bench.set("rc_ms", time_constant(a) * 1000)
        if a.command == "calibrate":
            bench.set("probe_supply", 1)
        if experiment and experiment.name.startswith("motor-pulls"):
            bench.set("cord", 1)
        return bench.rig()
    alone = a.command in ("timing", "load")  # they need only the bench Pico
    experiment = EXPERIMENTS.get(getattr(a, "test", ""))
    robot = not alone and (experiment is None or experiment.profile != "motor")
    if not (a.pico and (alone or a.supply) and (a.robot or not robot)):
        sys.exit(
            "say which ports: --supply, --pico and --robot, or --pretend. A motor"
            " alone has no --robot"
        )

    def port(path: str, baud: int) -> serial.Serial:
        return serial.Serial(path, baud, timeout=0, write_timeout=0.5)

    return Rig(
        Nothing() if alone else port(a.supply, 9600),
        port(a.pico, 115200),
        ComesAndGoes(lambda: port(a.robot, 115200), time.monotonic)
        if robot
        else Nothing(),
        time.monotonic,
        time.sleep,
        lambda: Guardian(a.supply),
        say,
        None if getattr(a, "probe", None) is None else Probe(a.probe).halt,
    )


def time_constant(a: argparse.Namespace) -> float:
    return a.microfarads * 1e-6 / (1 / a.ohms + 1 / DIVIDER)


def calibrate(
    rig: Rig, answers: Answers, tell: Callable[[str], object]
) -> list[list[float]]:
    counts: list[list[float]] = []
    tell("Channels 0 and 1 must both be on the supply for this.")
    with rig.powered("safety_board", LOW, 1.0, answers):
        for name, volts in (("low", LOW), ("high", HIGH)):
            rig.set_volts("safety_board", volts, 1.0)
            tell(f"Read the meter now, and write it down as the {name} one.")
            rig.wait(20)
            with rig.record() as recording:
                rig.wait(0.5)
            counts.append(
                [mean(three[c] for _, three in recording.samples) for c in (0, 1)]
            )
    return counts


def load(
    rig: Rig, probe: Probe, memory: Memory, folder: Path, build: Callable[[], None]
) -> str:
    """Keeps a copy, so that later runs can check that it's still what is loaded."""
    code = commit("safety-controller")
    build()
    copy = folder / "raw" / "loaded.elf"
    copy.parent.mkdir(parents=True, exist_ok=True)
    memory.loaded = "unknown: the last load failed"
    shutil.copyfile(FIRMWARE / "build" / "safety_controller.elf", copy)
    with rig.awake():
        rig.wait_for("the debug probe", probe.load(copy).finished, 60)
    memory.loaded = code
    return code


def loaded(rig: Rig, probe: Probe, memory: Memory, folder: Path) -> str:
    """The commit that's on the safety Pico now, for the result."""
    if (code := memory.loaded) is None:
        return "unknown: not loaded by this tool"
    with rig.awake():
        job = probe.compare(folder / "raw" / "loaded.elf")
        rig.wait_for("the debug probe", job.finished, 60)
    return "unknown: it isn't what this tool loaded last" if job.differs else code


def build_firmware() -> None:
    done = subprocess.run(
        ["pixi", "run", "firmware"], cwd=HERE.parent, capture_output=True, text=True
    )
    if done.returncode:
        raise BenchError(f"it didn't build:\n{done.stdout[-2000:]}{done.stderr[-500:]}")


def _stop(*_: object) -> None:
    sys.exit(1)  # so that everything switches off on the way out


def main(argv: list[str], folder: Path = HERE) -> int:
    a = arguments(argv)
    if a.command == "list":
        for e in EXPERIMENTS.values():
            print(f"{e.name}\n  {e.what}\n  Wiring: {e.wiring}")
            if e.at:
                print(f"  At the motor: {', '.join(map(str, e.at))} V.")
            print(f"  {e.volts} V, {e.amps} A at most, as {e.profile}.")
            print(f"  Limits: {e.limits}\n")
        return 0
    signal.signal(signal.SIGTERM, _stop)
    memory = Memory(
        folder
        / "raw"
        / ("pretend.json" if getattr(a, "pretend", False) else "bench.json")
    )
    try:
        return act(a, memory, folder)
    except (BenchError, OSError, ValueError) as e:
        print(f"STOPPED: {e}")
        return 1


def act(a: argparse.Namespace, memory: Memory, folder: Path) -> int:
    if a.command == "stops":
        return stops(a.folders, folder)
    if a.command == "film":
        print(f"saved: {Film(a.fps, dict(a.frames)).save(a.recording)}")
        return 0
    if a.command == "answer":
        passed = add_answer(a.result, dict(a.said))
        print("PASS" if passed else "FAIL")
        return 0 if passed else 1
    if a.command == "meter":
        if memory.counts is None:
            raise BenchError("calibrate first: python -m bench calibrate")
        channel: int = a.channel
        low, high = memory.counts
        memory.calibration = memory.calibration.from_meter(
            channel, (low[channel], a.low), (high[channel], a.high)
        )
        return 0
    if a.command == "load":
        probe = Probe(a.probe or "")
        print(f"loaded {load(make_rig(a), probe, memory, folder, build_firmware)}")
        return 0
    if a.command == "calibrate":
        answers = Answers(a.trip, a.fuse, a.attended)
        memory.counts = calibrate(make_rig(a), answers, print if a.pretend else say)
        print("now: python -m bench meter CHANNEL LOW HIGH")
        return 0

    if a.command == "timing":
        experiment, answers = TIMING, Answers(0, 0, False)
        settings = {"time_constant_s": time_constant(a)}
    else:
        experiment, answers = EXPERIMENTS[a.test], Answers(a.trip, a.fuse, a.attended)
        settings = {}
        if why := memory.why_not(experiment, time.time()):
            raise BenchError(why)
    rig, firmware = make_rig(a), "unknown: no debug probe"
    if a.pretend:
        firmware = "pretend"
    elif getattr(a, "probe", None) is not None:
        firmware = loaded(rig, Probe(a.probe), memory, folder)
    result, recordings = perform(
        experiment,
        rig,
        answers,
        memory.calibration,
        a.pretend,
        firmware,
        **settings,
    )
    if a.command == "timing":
        memory.timing_checked(result.passed, time.time())
    path = save(result, recordings, commit(), folder)
    verdict = {True: "PASS", False: "FAIL", None: "NOT YET"}[result.verdict]
    print(
        f"{'PRETEND ' if a.pretend else ''}{verdict} {experiment.name} {result.error}"
    )
    print(json.dumps(result.measures, indent=2))
    print(f"limits: {result.limits}\nsaved: {path}")
    if result.verdict is None:
        print("ask the person at the bench, then: python -m bench answer FILE")
        for name, ask in result.asks.items():
            print(f"  {name}=  {ask.question} {'/'.join(ask.words)}")
        return 2
    return 0 if result.verdict else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
