"""The tests that the bench runs, against robots whose true answers are known."""

import json
from pathlib import Path

import pytest

from bench.__main__ import TIMING_LASTS, Memory
from bench.experiments import EXPERIMENTS, TIMING, config, perform
from bench.results import Calibration, Result, save
from bench.rig import Answers
from bench.simulated import PretendBench


def run(
    name: str, calibration: Calibration | None = None, **robot: float
) -> tuple[Result, PretendBench]:
    experiment = EXPERIMENTS[name]
    world = PretendBench(experiment.profile)
    for knob, value in robot.items():
        world.set(knob, value)
    answers = Answers(15.0, 2.0 if experiment.profile == "safety_board" else 5.0, True)
    result, _ = perform(
        experiment, world.rig(), answers, calibration or Calibration(), True
    )
    assert not world.supply.output and world.get("power") == 0
    return result, world


@pytest.mark.parametrize(("hold", "falls"), [(250, 100), (250, 15), (300, 30)])
def test_the_relays_hold(hold: float, falls: float) -> None:
    result, _ = run("relay-open", relay_hold=hold, rail_falls=falls)
    assert result.passed, result.error
    # The pump holds for another 40 ms after the last pulse.
    for way in ("held in reset", "halted"):
        holds = result.measures[f"hold_s, {way}"]
        assert len(holds) == 5
        assert holds == pytest.approx([(hold + 40) / 1000] * 5, abs=0.003)
    assert result.measures["supply_falls_v_s"] == pytest.approx(falls, rel=0.1)


def test_a_relay_that_lets_go_too_soon_fails() -> None:
    result, _ = run("relay-open", relay_hold=195)
    assert not result.passed


def test_a_relay_that_is_stuck_fails() -> None:
    result, _ = run("relay-open", relay_welded=1)
    assert not result.passed and result.error


def test_a_healthy_gate() -> None:
    result, world = run("gate")
    assert result.passed, (result.error, result.measures)
    assert result.measures["falls_s, stuck low"] == pytest.approx([0.040] * 5, abs=1e-3)
    assert result.measures["falls_s, stuck high"] == pytest.approx(
        [0.225] * 5, abs=2e-3
    )
    low, high = result.measures["pulsing_v"]
    assert low == pytest.approx(3.0, abs=0.1) and high == pytest.approx(3.7, abs=0.05)
    assert result.measures["grounded_v"] == pytest.approx(0.2, abs=0.02)
    assert world.get("fights") == 0


@pytest.mark.parametrize(
    ("knob", "value"),
    [
        ("gate_volts", 3.0),  # it dips under 2.6 between pulses
        ("gate_volts", 4.8),
        ("gate_grounded", 0.75),
        ("gate_low_ms", 27),
        ("gate_low_ms", 54),
        ("gate_high_ms", 160),
        ("gate_high_ms", 280),
    ],
)
def test_what_fails_a_gate(knob: str, value: float) -> None:
    result, _ = run("gate", None, **{knob: value})
    assert not result.passed and not result.error


def test_a_gate_that_never_lets_go_fails() -> None:
    result, _ = run("gate", gate_high_ms=5000)
    assert not result.passed and "never fell" in result.error


@pytest.mark.parametrize(("volts", "passes"), [(3.7, True), (3.3, True), (3.0, False)])
def test_the_gate_with_his_own_program_pulsing(volts: float, passes: bool) -> None:
    result, _ = run("gate-live", gate_volts=volts)
    assert result.passed is passes and not result.error
    assert result.measures["pulsing_v"][1] == pytest.approx(volts, abs=0.05)


def test_the_battery_reading() -> None:
    result, _ = run("battery")
    assert result.passed, result.error
    assert list(result.measures["error_v, by supply"]) == [
        "14.4",
        "13.2",
        "12.5",
        "12.0",
    ]


def test_a_wrong_calibration_shows_in_the_battery_reading() -> None:
    result, _ = run("battery", gain=1.02)
    assert not result.passed
    assert result.measures["error_v, by supply"]["13.2"] == pytest.approx(
        -0.26, abs=0.03
    )


@pytest.mark.parametrize("boot", [300, 600])
def test_the_motors_starting(boot: float) -> None:
    result, _ = run("motors-answer", motor_boot=boot)
    assert result.passed, result.error
    # They're asked every 10 ms, and the answer takes a few more.
    took = [boot / 1000 + 0.01] * 3
    assert result.measures["both_answer_s"] == pytest.approx(took, abs=0.012)


def test_a_motor_that_never_answers_fails() -> None:
    result, _ = run("motors-answer", cut_rs485_left=1)
    assert not result.passed and result.error


@pytest.mark.parametrize("rate", [900, 1500])
def test_the_brake(rate: float) -> None:
    result, world = run("brake", brake=rate)
    assert result.passed, result.error
    rates = result.measures["rate_mm_s2, wheels off the ground"]
    assert rates == pytest.approx([rate] * 6, rel=0.05)
    # The simulated motors brake at once.
    assert result.measures["delay_s"] == pytest.approx([0.003] * 6, abs=0.006)
    assert len(world.said) == 1  # one batch, one press


def test_motors_that_stop_almost_at_once_have_braked() -> None:
    result, _ = run("brake", brake=12000)
    assert result.passed, result.error
    # Only bounds, from replies 10 ms apart: no sooner, and no slower.
    assert all(0 < d < 0.02 for d in result.measures["delay_s"])
    assert all(
        4000 < r < 13000 for r in result.measures["rate_mm_s2, wheels off the ground"]
    )


def test_a_test_that_fails_keeps_its_recording() -> None:
    experiment, world = EXPERIMENTS["motors-answer"], PretendBench("safety_board")
    result, recordings = perform(
        experiment, world.rig(), Answers(15.0, 5.0, True), Calibration(), True
    )
    assert result.error and len(recordings) == 1 and recordings[0].samples


def test_motors_that_ignore_the_brake_fail() -> None:
    result, _ = run("brake", motor_mode=1)
    assert not result.passed


@pytest.mark.parametrize(("error", "passes"), [(0.0, True), (0.1, False)])
def test_the_timing_check(error: float, passes: bool) -> None:
    world = PretendBench()
    world.set("rc_ms", 53.5)
    world.set("clock_error", error)
    answers = Answers(0, 0, False)
    result, _ = perform(
        TIMING, world.rig(), answers, Calibration(), True, time_constant_s=0.0535
    )
    assert result.passed is passes, result
    assert "OUT1" not in world.supply.log


def test_two_meter_readings_calibrate_a_channel() -> None:
    true = Calibration()
    counts = [(v / true.volts_per_count[1]) * 1.03 + 6 for v in (12.0, 14.4)]
    found = true.from_meter(1, (counts[0], 12.0), (counts[1], 14.4))
    assert found.measured == (False, True, False)
    assert found.volts(1, counts[0]) == pytest.approx(12.0)
    assert found.volts(1, (counts[0] + counts[1]) / 2) == pytest.approx(13.2)
    assert found.volts_per_count[0] == true.volts_per_count[0]
    with pytest.raises(ValueError, match="wiring"):
        true.from_meter(1, (counts[0], 12.0), (counts[1], 13.0))
    with pytest.raises(ValueError, match="wasn't on the supply"):
        true.from_meter(0, (0.2, 12.0), (0.2, 14.4))


def test_a_number_from_the_safety_controller() -> None:
    assert config("wheel_radius") == 50.35


def test_a_result_is_a_public_summary_and_a_private_recording(tmp_path: Path) -> None:
    result = Result("brake", {"volts": 13.2}, {"delay_s": 0.02}, simulated=False)
    summary = json.loads(save(result, [], "abc123", tmp_path).read_text())
    assert (tmp_path / "raw" / summary["raw"]).exists()
    assert summary["commit"] == "abc123"
    assert [p.parent.name for p in tmp_path.rglob("*.json")] == ["results"]
    assert str(Path.home()) not in json.dumps(summary)


def test_a_pretend_result_never_lands_among_the_real_ones(tmp_path: Path) -> None:
    save(Result("brake", {}, {}, simulated=True), [], "abc123", tmp_path)
    assert not (tmp_path / "results").exists()


def test_timing_tests_wait_for_the_timing_check(tmp_path: Path) -> None:
    memory, brake = Memory(tmp_path / "bench.json"), EXPERIMENTS["brake"]
    assert "timing" in (memory.why_not(brake, 0) or "")
    memory.timing_checked(True, 1000)
    memory = Memory(tmp_path / "bench.json")  # it's remembered
    assert memory.why_not(brake, 1000 + TIMING_LASTS) is None
    assert memory.why_not(brake, 1001 + TIMING_LASTS)
    memory.timing_checked(False, 2000)
    assert memory.why_not(brake, 2001)


def test_measuring_a_voltage_waits_for_a_calibration(tmp_path: Path) -> None:
    memory, battery = Memory(tmp_path / "bench.json"), EXPERIMENTS["battery"]
    assert "calibrate" in (memory.why_not(battery, 0) or "")
    per_volt = 1 / Calibration().volts_per_count[1]
    memory.calibration = Calibration().from_meter(
        1, (12 * per_volt, 12.0), (14.4 * per_volt, 14.4)
    )
    assert Memory(tmp_path / "bench.json").why_not(battery, 0) is None
    memory.calibration = Calibration().from_meter(
        0, (12 * per_volt, 12.0), (14.4 * per_volt, 14.4)
    )
    assert memory.why_not(battery, 0)  # that's another channel
