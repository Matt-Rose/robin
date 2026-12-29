"""One motor alone on the bench: the bench Pico's rules for it, and the tests that
decide the battery."""

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from bench import BenchError
from bench.__main__ import arguments, main, make_rig
from bench.experiments import EXPERIMENTS, perform
from bench.pico import BenchPico, Flag, Kind, Recording, Turn
from bench.results import Calibration, Result, answer, save
from bench.rig import Answers
from bench.simulated import PretendBench

THERE = Answers(trip_volts=20.0, fuse_amps=5.0, attended=True)


class Alone:
    """Talks straight to the bench Pico, with a motor on it and the power on."""

    def __init__(self, volts: float = 13.0) -> None:
        self.world = PretendBench("motor")
        self.world.somebody = False
        self.pico = BenchPico(self.world.pico, self.world.clock)
        self.world.supply.volts_set = volts
        self.talk(1)
        self.pico.profile, self.pico.batch = self.pico.profiles["motor"].index, 1
        self.talk(0.1)
        self.world.press_for(0.2)
        self.talk(0.3)
        self.pico.power = True
        self.talk(1)
        assert self.world.get("power") == 1

    def talk(self, seconds: float) -> None:
        for _ in range(round(seconds / 0.05)):
            self.pico.send()
            self.world.sleep(0.05)
            self.pico.poll()

    def drive(self, rpm: int, seconds: float = 0.6) -> None:
        self.pico.motor(Turn.SPEED, rpm)
        self.talk(seconds)

    @property
    def rpm(self) -> float:
        return self.world.get("rpm")

    @property
    def held(self) -> bool:
        assert self.pico.state is not None
        return Flag.HELD in self.pico.state.flags

    def said_to_it(self, seconds: float) -> set[bytes]:
        """The start of each message to the motor, while the Mac goes on talking."""
        self.pico.recording = recording = Recording()
        self.talk(seconds)
        self.pico.recording = None
        line = bytes(v for _, k, v in recording.events if k == Kind.TO_MOTORS)
        return {line[i : i + 10] for i in range(0, len(line) - 9, 10)}


@pytest.fixture
def bench() -> Alone:
    return Alone()


def test_nothing_is_said_to_it_until_it_is_asked_for(bench: Alone) -> None:
    assert bench.said_to_it(0.5) == set()
    bench.pico.motor(Turn.ASK)
    assert len(said := bench.said_to_it(0.3)) == 1
    assert said.pop()[:2] == b"\x01\x74"
    assert bench.pico.state is not None and bench.pico.state.motor.mode == 2


def test_it_turns_and_says_so(bench: Alone) -> None:
    bench.drive(-48)
    assert bench.rpm == pytest.approx(-48, abs=1)
    assert bench.pico.state is not None
    motor = bench.pico.state.motor
    assert motor.rpm == pytest.approx(-48, abs=1) and motor.age < 15


def test_where_it_is_does_not_depend_on_how_it_was_asked(bench: Alone) -> None:
    """The two answers keep it in different places."""
    bench.drive(48, 0.35)
    bench.pico.motor(Turn.BRAKE)
    bench.talk(0.5)
    found: list[int] = []
    for turn in (Turn.BRAKE, Turn.ASK):
        bench.pico.motor(turn)
        bench.talk(0.2)
        assert bench.pico.state is not None
        found.append(bench.pico.state.motor.at)
    assert found[0] > 20 and found[1] == pytest.approx(found[0], abs=1)


def test_a_quiet_mac_has_it_braked_long_before_the_power_goes(bench: Alone) -> None:
    bench.world.set("when_quiet", 0)  # or it would stop anyway
    bench.drive(48)
    bench.world.sleep(0.2)
    assert bench.rpm > 40
    bench.world.sleep(0.2)
    assert bench.rpm == 0 and bench.world.get("power") == 1


def test_it_does_not_start_again_when_the_mac_comes_back(bench: Alone) -> None:
    bench.drive(48)
    bench.world.sleep(0.5)
    bench.talk(0.5)  # still asking for 48
    assert bench.rpm == 0 and bench.held
    bench.pico.motor(Turn.BRAKE)
    bench.talk(0.1)
    assert not bench.held
    bench.drive(48)
    assert bench.rpm > 40


def test_silence_lasts_only_while_the_mac_asks_for_it(bench: Alone) -> None:
    bench.world.set("when_quiet", 0)
    bench.drive(48)
    bench.pico.motor(Turn.NOTHING)
    bench.talk(3)
    assert bench.rpm > 40
    bench.world.sleep(0.5)
    assert bench.rpm == 0


@pytest.mark.parametrize("ways", [1, -1])
@pytest.mark.parametrize(("volts", "most"), [(13.0, 140), (19.4, 100)])
def test_above_14_6_volts_it_is_never_asked_for_more_than_100_rpm(
    volts: float, most: int, ways: int
) -> None:
    bench = Alone(volts)
    bench.drive(ways * most)
    assert abs(bench.rpm) == pytest.approx(most, abs=2) and not bench.held
    bench.pico.motor(Turn.BRAKE)
    bench.talk(0.5)
    if most == 100:
        bench.drive(ways * 101)
        assert bench.rpm == 0 and bench.held


def test_a_voltage_that_rises_while_it_is_fast_has_it_braked(bench: Alone) -> None:
    bench.drive(130)
    assert bench.rpm > 120
    bench.world.supply.volts_set = 17.0
    bench.talk(1)
    assert bench.rpm == 0 and bench.held


def test_with_no_reading_it_is_never_asked_for_more_than_100_rpm(bench: Alone) -> None:
    """Channel 0 may not be connected, and then the voltage could be anything."""
    bench.world.set("probe_loose", 1)
    bench.drive(48)
    assert bench.rpm > 40
    bench.drive(120)
    assert bench.held


def test_a_motor_on_the_robot_is_never_spoken_to() -> None:
    bench = Alone()
    bench.drive(48)
    bench.pico.profile = bench.pico.profiles["robot"].index
    bench.talk(0.1)
    assert bench.said_to_it(0.3) == set()


# ---- the tests ----


def run(
    name: str, at: tuple[float, ...] = (12.0,), motor: dict[str, float] | None = None
) -> tuple[Result, PretendBench]:
    experiment = EXPERIMENTS[name]
    world = PretendBench("motor")
    if "pulls" in name:
        world.set("cord", 1)
    for knob, value in (motor or {}).items():
        world.set(knob, value)
    result, _ = perform(
        replace(experiment, at=at), world.rig(), THERE, Calibration(), True
    )
    assert not world.supply.output and world.get("power") == 0
    return result, world


def test_a_healthy_motor_passes_at_every_voltage() -> None:
    result, world = run("motor-runs", EXPERIMENTS["motor-runs"].at)
    assert result.passed, (result.error, result.measures)
    assert result.verdict is None  # the person hasn't said if it's quiet enough
    assert list(result.measures) == ["11.0 V", "12.0 V", "12.8 V", "14.6 V", "wrong"]
    assert len(world.said) == 4  # each time the power goes on needs a press
    one = result.measures["12.8 V"]
    assert one["wakes_in_mode"] == 2 and not one["moves_as_it_wakes"]
    # It loses 600 rpm a second, after 3 ms.
    for rpm, times in ((48, 20), (95, 5)):
        braked = one[f"braking from {rpm} rpm"]
        assert braked["times"] == times
        assert braked["begins_s"]["mean"] == pytest.approx(0.003, abs=0.004)
        assert braked["stops_s"]["most"] == pytest.approx(rpm / 600, abs=0.015)


def test_19_volts_passes_too_and_braking_lifts_it() -> None:
    result, _ = run("motor-runs-19v", (19.0,), motor={"slows": 6000})
    assert result.passed, (result.error, result.measures)
    one = result.measures["19.0 V"]
    assert one["volts_at_rest"] + 0.15 < one["volts_most"] < 20
    assert one["braking from 48 rpm"]["stops_s"]["most"] < 0.03  # it takes 11 ms


@pytest.mark.parametrize(
    ("motor", "why"),
    [
        ({"per_volt": 7.4}, "can't hold 95 rpm"),
        ({"tracks": 1.07}, "can't hold 48 rpm"),
        ({"trouble": 4}, "error 0x04"),
    ],
    ids=str,
)
def test_what_fails_a_running_motor(motor: dict[str, float], why: str) -> None:
    result, _ = run("motor-runs", motor=motor)
    assert not result.passed and result.verdict is False
    assert why in " ".join(result.measures["wrong"]), result.error


def test_braking_that_lifts_the_voltage_to_the_limit_fails() -> None:
    experiment = EXPERIMENTS["motor-runs-19v"]
    limits = experiment.limits | {"below_v": 19.3}
    world = PretendBench("motor")
    world.set("slows", 6000)
    result, _ = perform(
        replace(experiment, limits=limits), world.rig(), THERE, Calibration(), True
    )
    assert result.measures["wrong"] == ["19.0 V: braking lifted the voltage too far"]
    assert experiment.limits["below_v"] == 20.0  # the supply's trip


def test_11_volts_is_only_for_information() -> None:
    result, _ = run("motor-runs", (11.0,), motor={"per_volt": 7.4})
    assert result.passed
    assert result.measures["11.0 V"]["95 rpm"]["error"] < -0.05


def test_a_motor_that_moves_as_it_wakes_is_reported() -> None:
    result, _ = run("motor-quiet", motor={"wakes_turning": 3})
    assert result.measures["moves_as_it_wakes"]


@pytest.mark.parametrize(
    ("motor", "why"),
    [
        ({"wakes_as": 1}, "wouldn't brake"),
        ({"cable_out": 1}, "answer"),
        ({"deaf": 1}, "wasn't running|didn't stop"),
        ({"gain": 0.9}, "channel 0 says"),
    ],
    ids=str,
)
def test_a_test_that_can_not_be_done_says_why(
    motor: dict[str, float], why: str
) -> None:
    result, _ = run("motor-runs", motor=motor)
    assert not result.passed and re.search(why, result.error), result.error


def test_a_cable_that_falls_out_stops_it() -> None:
    world = PretendBench("motor")
    world.unplug_at = 12  # s, while it's turning at 48 rpm
    result, _ = perform(
        EXPERIMENTS["motor-runs"], world.rig(), THERE, Calibration(), True
    )
    assert not result.passed and "stopped answering" in result.error


def test_how_hard_it_pulls_is_for_the_person_to_say() -> None:
    result, world = run("motor-pulls", EXPERIMENTS["motor-pulls"].at)
    assert result.passed, (result.error, result.measures)
    assert result.verdict is None
    assert list(result.asks) == ["kg_11.0", "kg_12.0", "kg_12.8", "kg_14.6"]
    assert [a.least for a in result.asks.values()] == [None, 1.84, 1.84, 1.84]
    assert result.measures["12.8 V"]["amps_most"] == pytest.approx(1.92, abs=0.02)
    assert sum("scale" in words for words in world.said) == 4


@pytest.mark.parametrize("says", [1, 0.5])
def test_the_motors_own_current_is_recorded_beside_the_scale(says: float) -> None:
    """Pulling 38 N, by the maker's figures, takes 2.55 A. Is it what the motor says?"""
    result, _ = run("motor-pulls", motor={"says": says})
    assert result.passed, "whatever it says: a person works out what an amp is worth"
    own = result.measures["12.0 V"]["own_amps"]
    assert own == pytest.approx(says * 38 * 0.05035 / 0.75, abs=0.01)


def test_the_motors_own_current_as_it_runs() -> None:
    result, _ = run("motor-runs")
    for rpm in "48 rpm", "95 rpm":
        assert result.measures["12.0 V"][rpm]["own_amps"] == pytest.approx(
            0.1, abs=0.01
        )


def test_backwards_its_current_is_too(bench: Alone) -> None:
    bench.drive(-48, 2)
    assert bench.pico.state and bench.pico.state.motor.ma == pytest.approx(-100, abs=2)


def test_a_pull_stops_before_the_motor_shuts_itself_off() -> None:
    result, _ = run("motor-pulls")
    assert result.measures["12.0 V"]["errors_so_far"] == 0


@pytest.mark.parametrize(
    ("motor", "why"),
    [({"stalled_amps": 3.05}, "too much current"), ({"cord": 0}, "wasn't held")],
    ids=str,
)
def test_what_fails_a_pull(motor: dict[str, float], why: str) -> None:
    result, _ = run("motor-pulls", motor=motor)
    assert not result.passed and why in " ".join(result.measures["wrong"])


def test_a_supply_that_gives_up_stops_it() -> None:
    result, _ = run("motor-pulls", motor={"stalled_amps": 4})
    assert not result.passed and "the supply has fallen" in result.error


@pytest.mark.parametrize(("does", "rpm"), [(0, 48), (1, 0), (2, 0)])
def test_going_quiet(does: int, rpm: int) -> None:
    result, world = run("motor-quiet", (12.8,), motor={"when_quiet": does})
    assert result.passed, result.error
    assert result.measures["told nothing"]["rpm_after"] == pytest.approx(rpm, abs=1)
    assert any("data cable" in words for words in world.said)
    assert world.get("cable_out") == 1
    assert set(result.asks) == {"told_nothing", "cable_out"}


class Watched(PretendBench):
    """Remembers how fast the wheel was still going when the power went."""

    def __init__(self) -> None:
        super().__init__("motor")
        self.rpm_with_power = 0.0

    def sleep(self, seconds: float) -> None:
        super().sleep(seconds)
        if self.get("power"):
            self.rpm_with_power = self.get("rpm")


def test_a_test_that_breaks_brakes_the_wheel_before_the_power_goes() -> None:
    world = Watched()
    rig = world.rig()
    with pytest.raises(KeyboardInterrupt):
        with rig.powered("motor", 13.0, 3.2, THERE):
            rig.pico.motor(Turn.SPEED, 95)
            rig.wait(1)
            assert world.get("rpm") > 90
            rig.pico.motor(Turn.NOTHING)
            raise KeyboardInterrupt
    assert world.rpm_with_power == 0 and world.get("power") == 0


def test_the_tool_notices_that_the_bench_pico_has_braked_it() -> None:
    world = PretendBench("motor")
    rig = world.rig()
    with pytest.raises(BenchError, match="has braked the motor"):
        with rig.powered("motor", 19.4, 3.2, THERE):
            rig.pico.motor(Turn.SPEED, 150)
            rig.wait(1)


# ---- what the person says ----


def waiting(folder: Path, passed: bool = True) -> Path:
    asks = EXPERIMENTS["motor-pulls"].asks | EXPERIMENTS["motor-runs"].asks
    result = Result("motor-pulls", {}, {}, simulated=False, passed=passed, asks=asks)
    return save(result, [], "abc123", folder)


GOOD = {"kg_11.0": "1.2", "kg_12.0": "1.84", "kg_12.8": "2.5", "kg_14.6": "3"} | {
    "quiet_48": "yes",
    "quiet_95": "yes",
}


@pytest.mark.parametrize(
    ("change", "passed"),
    [({}, True), ({"kg_12.0": "1.83"}, False), ({"quiet_95": "no"}, False)],
    ids=str,
)
def test_an_answer_settles_it(
    tmp_path: Path, change: dict[str, str], passed: bool
) -> None:
    path = waiting(tmp_path)
    assert json.loads(path.read_text())["passed"] is None
    assert answer(path, GOOD | change) is passed
    summary: dict[str, Any] = json.loads(path.read_text())
    assert summary["passed"] is passed and summary["said"] == GOOD | change


def test_an_answer_can_not_rescue_one_that_failed(tmp_path: Path) -> None:
    assert answer(waiting(tmp_path, passed=False), GOOD) is False


@pytest.mark.parametrize(
    "change",
    [{"kg_12.0": "nan"}, {"kg_12.0": "-2"}, {"quiet_48": "maybe"}, {"extra": "1"}],
    ids=str,
)
def test_an_answer_that_makes_no_sense_changes_nothing(
    tmp_path: Path, change: dict[str, str]
) -> None:
    path = waiting(tmp_path)
    before = path.read_text()
    with pytest.raises(BenchError):
        answer(path, GOOD | change)
    assert path.read_text() == before


def test_an_answer_is_given_once(tmp_path: Path) -> None:
    path = waiting(tmp_path)
    answer(path, GOOD)
    with pytest.raises(BenchError, match="already"):
        answer(path, GOOD | {"quiet_48": "no"})


def test_a_motor_session_from_start_to_finish(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def bench(*words: str) -> int:
        return main(list(words), tmp_path)

    there = ["--trip", "20", "--fuse", "5", "--attended", "--pretend"]
    assert bench("run", "motor-pulls", *there) == 1
    assert "calibrate channel 0" in capsys.readouterr().out
    bench("calibrate", "--trip", "15", "--fuse", "2", "--pretend")
    bench("meter", "0", "12.0", "14.4", "--pretend")
    assert bench("run", "motor-pulls", *there) == 2
    assert "NOT YET" in capsys.readouterr().out
    [path] = (tmp_path / "raw").glob("*motor-pulls.json")
    said = [f"kg_{v}=2.4" for v in ("11.0", "12.0", "12.8", "14.6")]
    assert bench("answer", str(path), *said) == 0
    assert "PASS" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("test", "refused"), [("brake", SystemExit), ("motor-runs", OSError)]
)
def test_only_a_motor_alone_needs_no_robot_port(
    test: str, refused: type[BaseException]
) -> None:
    """An OSError is from opening the ports, so it had what it needed."""
    set_by_hand = ["--trip", "15", "--fuse", "5"]
    ports = ["--supply", "/dev/no-such", "--pico", "/dev/no-such"]
    with pytest.raises(refused):
        make_rig(arguments(["run", test, *set_by_hand, *ports]))
