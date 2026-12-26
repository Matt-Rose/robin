"""The debug probe, with a program that only pretends to be OpenOCD."""

import subprocess
import sys
from pathlib import Path

import pytest

from bench import BenchError, Refused
from bench.__main__ import Memory, load, loaded
from bench.experiments import EXPERIMENTS, perform
from bench.pico import Output
from bench.probe import DIFFERS, DONE, Job, Probe
from bench.results import Calibration
from bench.rig import Answers
from bench.simulated import PretendBench


class OpenOcd:
    """It can't reach a safety Pico that's held in reset, on whichever bench."""

    def __init__(
        self, says: str = DONE, code: int = 0, bench: PretendBench | None = None
    ) -> None:
        self.says, self.code, self.bench = says, code, bench
        self.asked: list[list[str]] = []

    def __call__(self, words: list[str]) -> subprocess.Popen[str]:
        self.asked.append([w for w in words if w not in ("-c", "-f")])
        code = self.code
        if self.bench and not int(self.bench.get("outputs")) & Output.RUNNING:
            code = 1
        program = f"print({self.says!r}); raise SystemExit({code})"
        return subprocess.Popen(
            [sys.executable, "-c", program], stdout=subprocess.PIPE, text=True
        )


def finish(job: Job) -> Job:
    while not job.finished():
        pass
    return job


def test_halting_stays_until_the_watchdog_has_restarted_it() -> None:
    ocd = OpenOcd()
    finish(Probe(start=ocd).halt())
    steps = ocd.asked[0]
    assert steps[steps.index("init") + 1 :][:2] == ["halt", "sleep 100"]


def test_loading_turns_the_watchdog_off_before_it_halts_anything() -> None:
    ocd = OpenOcd()
    finish(Probe(start=ocd).load(Path("/a b/x.elf")))
    steps = ocd.asked[0]
    off, program = steps[steps.index("init") + 1 :][:2]
    assert off == "mww 0x400d8000 0"
    assert program == "program {/a b/x.elf} verify reset"


def test_one_probe_of_several() -> None:
    ocd = OpenOcd()
    finish(Probe("E66", ocd).load(Path("x.elf")))
    steps = ocd.asked[0]
    assert steps.index("adapter serial E66") < steps.index("init")


@pytest.mark.parametrize(
    "ocd", [OpenOcd(code=1), OpenOcd("Error: no device found"), OpenOcd("")]
)
def test_a_failure_is_never_taken_for_success(ocd: OpenOcd) -> None:
    with pytest.raises(BenchError):
        finish(Probe(start=ocd).load(Path("x.elf")))
    with pytest.raises(BenchError):
        finish(Probe(start=ocd).compare(Path("x.elf")))


def _abc123(within: str = ".") -> str:
    return "abc123"


def test_a_result_names_what_is_really_loaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    firmware = tmp_path / "firmware"
    (firmware / "build").mkdir(parents=True)
    (firmware / "build" / "safety_controller.elf").write_text("built")
    monkeypatch.setattr("bench.__main__.FIRMWARE", firmware)
    monkeypatch.setattr("bench.__main__.commit", _abc123)
    bench = PretendBench()
    rig, memory = bench.rig(), Memory(tmp_path / "bench.json")
    good = Probe(start=OpenOcd(bench=bench))
    assert "unknown" in loaded(rig, good, memory, tmp_path)

    code = load(rig, good, memory, tmp_path, lambda: None)
    assert code == "abc123"
    again = Memory(tmp_path / "bench.json")
    assert loaded(rig, good, again, tmp_path) == code
    assert not bench.get("power"), "all with the power off"
    assert not int(bench.get("outputs")), "and back in reset after"
    other = Probe(start=OpenOcd(f"{DIFFERS}\n{DONE}", bench=bench))
    assert "unknown" in loaded(rig, other, memory, tmp_path)

    with pytest.raises(BenchError):
        load(rig, Probe(start=OpenOcd(code=1)), memory, tmp_path, lambda: None)
    assert "unknown" in loaded(rig, good, memory, tmp_path)


def test_a_test_that_halts_it_is_refused_without_a_probe() -> None:
    bench = PretendBench("safety_board")
    rig = bench.rig()
    rig.halt = None
    with pytest.raises(Refused, match="probe"):
        perform(
            EXPERIMENTS["relay-open"],
            rig,
            Answers(15, 2, False),
            Calibration(),
            True,
        )
    assert not bench.guardians, "and nothing was switched on"
