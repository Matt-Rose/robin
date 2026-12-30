"""What a test is, and what it's given to run with."""

import re
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bench import BenchError
from bench.pico import Recording
from bench.results import Ask, Calibration
from bench.rig import Answers, Rig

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
    at: tuple[float, ...] = ()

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
    run: Callable[[Run], tuple[bool, Measures]]
    timed: bool = False  # it means nothing unless the bench Pico's timing is checked
    measures: int | None = None  # the channel that it needs calibrated
    halts: bool = False  # so it needs the debug probe
    at: tuple[float, ...] = ()  # V at the motor, if it's done at more than one
    asks: dict[str, Ask] = field(default_factory=dict[str, Ask])
