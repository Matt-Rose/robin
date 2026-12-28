"""Recording a stop: the Pi's half against the simulated robot, and the Mac's half
against a pretend Pi."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from room_sim import PretendGyro
from safety_sim import Robot

from robin.body.braking import attended, record
from robin.braking_run import NotReady, Plan, record_stop
from robin.safety_link import Link

braking = pytest.importorskip("braking")

PLAN = '{"speed": 200, "floor": "A", "battery": "full", "dusty": false}'


class Floor:
    def __init__(self, speaks: bool = True) -> None:
        self.robot = Robot(battery_mv=13_200)
        self.gyro = PretendGyro(
            lambda: (self.robot.x, self.robot.y, self.robot.heading),
            lambda: self.robot.carried,
        )
        self.gyro.dumb = not speaks

    def read(self, size: int, /) -> bytes:
        return self.robot.read()

    def write(self, data: bytes, /) -> None:
        self.robot.feed(data)

    def clock(self) -> float:
        return self.robot.t / 1000

    def sleep(self, seconds: float) -> None:
        for _ in range(round(seconds * 1000)):
            self.robot.step(1)
            self.gyro.step()

    def record(self, what: str, looked: bool = False) -> list[dict[str, object]]:
        text = record(
            what,
            looked,
            lambda: Link(self, self.clock, self.sleep),
            self.gyro,
            self.gyro,
            self.clock,
            self.sleep,
        )
        return [json.loads(line) for line in text.splitlines()]


def test_one_call_is_one_stop_with_the_gyro_in_it() -> None:
    f = Floor()
    lines = f.record(PLAN)
    assert lines[0]["stop"] == json.loads(PLAN) | {"simulated": False}
    assert sum("sensor" in x for x in lines) > 400
    assert f.robot.travel > 200 and f.robot.speed == 0
    assert f.gyro.resets == 1
    f.record(PLAN)
    assert f.gyro.resets == 1, "it spoke already"


def test_standing_still_needs_no_wheels() -> None:
    f = Floor()
    assert f.record("nose-up")[0] == {"still": "nose up"}
    assert f.robot.travel == 0


def test_with_a_silent_gyro_he_never_sets_off() -> None:
    f = Floor(speaks=False)
    with pytest.raises(NotReady, match="gyro"):
        f.record(PLAN)
    assert f.robot.travel == 0


def test_when_the_mac_goes_he_stops_at_once() -> None:
    ours, its = os.pipe()
    f = Floor()
    with open(ours) as stdin:
        slept = attended(f.sleep, stdin)

        def hang_up(seconds: float) -> None:
            nonlocal its
            if its and f.robot.travel > 50:
                os.close(its)
                its = 0
            slept(seconds)

        plan, link = Plan(**json.loads(PLAN)), Link(f, f.clock, hang_up)
        f.gyro.set(True)
        f.gyro.set(False)
        f.sleep(1)
        with pytest.raises(NotReady, match="nobody"):
            record_stop(link, f.gyro, plan, f.clock, hang_up)
    f.sleep(1)
    assert 50 < f.robot.travel < 150 and f.robot.speed == 0


def test_what_the_pi_reads_from_the_mac_stays_open_until_its_done() -> None:
    script = "import select, sys; print(select.select([sys.stdin], [], [], 0.3)[0])"
    assert braking.held([sys.executable, "-c"], script).stdout == "[]\n"


def test_if_he_cant_be_reached_somebody_is_told(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    codes = [255, 0, 255, 255, 255]

    def run(command: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        return subprocess.CompletedProcess(command, codes.pop(0))

    monkeypatch.setattr(braking.deploy.subprocess, "run", run)
    braking.deploy.again(["ssh"], "robin-drive")
    assert not capsys.readouterr().out and len(codes) == 3
    braking.deploy.again(["ssh"], "robin-drive")
    assert "still be stopped: robin-drive" in capsys.readouterr().out


class Pi:
    def __init__(self, *codes: int) -> None:
        self.codes = list(codes)
        self.asked: list[str] = []

    def __call__(self, command: str) -> subprocess.CompletedProcess[str]:
        self.asked.append(command)
        code = self.codes.pop(0) if self.codes else 0
        out = "" if code else '{"a": 1}\n'
        return subprocess.CompletedProcess(command, code, out, "he was lifted")


def test_each_stop_is_started_by_somebody_and_kept_before_the_next(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = ["what?", "", "", "l", "q"]
    pi = Pi(0, 1, 0)
    kept: list[int] = []

    def ask(_: str) -> str:
        kept.append(len(list(tmp_path.glob("*.jsonl"))))
        return answers.pop(0)

    braking.stops(pi, ask, tmp_path, json.loads(PLAN))
    assert len(pi.asked) == 3
    assert [x.endswith(" looked") for x in pi.asked] == [False, False, True]
    assert kept == [0, 0, 1, 1, 2]
    assert "he was lifted" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "A-200-full-01.jsonl",
        "A-200-full-02.jsonl",
    ]


def test_a_recording_that_was_cut_off_isnt_kept(tmp_path: Path) -> None:
    def pi(command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, '{"a": 1}\n{"b"', "")

    assert not braking.one(pi, tmp_path, "level", "level", False)
    assert not list(tmp_path.iterdir())


def test_level_and_nose_up_are_both_recorded(tmp_path: Path) -> None:
    pi = Pi(1)

    def ask(_: str) -> str:
        return ""

    braking.still(pi, ask, tmp_path)
    assert len(pi.asked) == 3 and len(list(tmp_path.iterdir())) == 2
