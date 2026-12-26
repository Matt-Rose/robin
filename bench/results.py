"""One small file for each run, with a pass or fail against limits fixed beforehand.

The summary goes in results/, which is public. The raw recording goes in raw/, which
stays on this Mac: it's large, and the summary holds its checksum."""

import gzip
import hashlib
import json
import math
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bench import BenchError
from bench.pico import Recording

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Calibration:
    """What each channel's counts mean, in volts. As designed, until a meter says
    otherwise."""

    volts_per_count: tuple[float, float, float] = (
        3.3 / 4095 * 115 / 15,
        3.3 / 4095 * 115 / 15,
        3.3 / 4095 * 2,
    )
    zero: tuple[float, float, float] = (0.0, 0.0, 0.0)  # counts
    measured: tuple[bool, bool, bool] = (False, False, False)

    def volts(self, channel: int, counts: float) -> float:
        return (counts - self.zero[channel]) * self.volts_per_count[channel]

    def from_meter(
        self, channel: int, low: tuple[float, float], high: tuple[float, float]
    ) -> Calibration:
        """low and high: counts, and what a handheld meter said, in volts."""
        if high[0] - low[0] < 100:
            raise ValueError(
                f"channel {channel} wasn't on the supply while calibrating"
            )
        slope = (high[1] - low[1]) / (high[0] - low[0])
        if not 0.9 < slope / Calibration().volts_per_count[channel] < 1.1:
            raise ValueError(f"channel {channel} is over 10% out: check its wiring")
        slopes, zeros = list(self.volts_per_count), list(self.zero)
        slopes[channel], zeros[channel] = slope, low[0] - low[1] / slope
        a, b, c = slopes
        x, y, z = zeros
        p, q, r = (m or i == channel for i, m in enumerate(self.measured))
        return Calibration((a, b, c), (x, y, z), (p, q, r))


@dataclass(frozen=True)
class Ask:
    """Something that only the person at the bench can say. Either a number, or one of
    these words."""

    question: str
    least: float | None = None  # a number below this fails
    words: tuple[str, ...] = ()
    wanted: str = ""  # any other of the words fails


@dataclass
class Result:
    test: str
    settings: dict[str, Any]
    limits: dict[str, float]
    simulated: bool
    measures: dict[str, Any] = field(default_factory=dict[str, Any])
    passed: bool = False
    error: str = ""
    firmware: str = "unknown"  # the commit that the safety Pico was loaded from
    asks: dict[str, Ask] = field(default_factory=dict[str, Ask])

    @property
    def verdict(self) -> bool | None:
        """None until the person has answered. They can't rescue one that failed."""
        return None if self.passed and self.asks else self.passed


def commit(within: str = ".") -> str:
    """Which code this is, and whether anything in that folder has changed since."""

    def git(*words: str) -> str:
        return subprocess.run(
            ["git", *words], cwd=HERE.parent, capture_output=True, text=True
        ).stdout.strip()

    code = git("rev-parse", "--short=12", "HEAD") or "unknown"
    return code + (
        " with changes" if git("status", "--porcelain", "--", within) else ""
    )


def save(
    result: Result, recordings: list[Recording], code: str, folder: Path = HERE
) -> Path:
    now = datetime.now(UTC)
    ms = now.microsecond // 1000
    name = f"{now:%Y-%m-%dT%H%M%S}.{ms:03}Z-{result.test}"
    raw = folder / "raw" / f"{name}.csv.gz"
    raw.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw, "xt") as file:
        for n, recording in enumerate(recordings):
            for t, three in recording.samples:
                file.write(f"{n},{t:.6f},sample,{','.join(map(str, three))}\n")
            for t, kind, value in recording.events:
                file.write(f"{n},{t:.6f},{kind.name.lower()},{value}\n")
    # A pretend result mustn't be taken for a real one.
    where = folder / ("raw" if result.simulated else "results")
    where.mkdir(parents=True, exist_ok=True)
    path = where / f"{name}.json"
    summary = {
        "test": result.test,
        "simulated": result.simulated,
        "utc": f"{now:%Y-%m-%d %H:%M:%S}",
        "commit": code,
        "firmware": result.firmware,
        "passed": result.verdict,
        "error": result.error,
        "limits": result.limits,
        "measures": result.measures,
        "asks": {name: vars(a) for name, a in result.asks.items()},
        "settings": result.settings,
        "raw": raw.name,
        "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
    }
    path.write_text(json.dumps(summary, indent=2) + "\n")
    return path


def answer(path: Path, said: dict[str, str]) -> bool:
    """Adds what the person said to a summary, once, and judges it by what the summary
    itself says was wanted."""
    summary = json.loads(path.read_text())
    asks = {name: Ask(**a) for name, a in summary.get("asks", {}).items()}
    if "said" in summary:
        raise BenchError("that one has been answered already")
    if not asks or said.keys() != asks.keys():
        raise BenchError(f"it wants an answer to each of: {', '.join(asks) or 'none'}")
    right = [_right(name, ask, said[name]) for name, ask in asks.items()]
    summary["said"] = said
    summary["passed"] = summary["passed"] is not False and all(right)
    path.write_text(json.dumps(summary, indent=2) + "\n")
    return summary["passed"]


def _right(name: str, ask: Ask, said: str) -> bool:
    if ask.words:
        if said not in ask.words:
            raise BenchError(f"{name} is one of: {', '.join(ask.words)}")
        return ask.wanted in ("", said)
    try:
        number = float(said)
    except ValueError:
        number = math.nan
    if not 0 <= number < 1000:
        raise BenchError(f"{name} is a number")
    return ask.least is None or number >= ask.least
