"""The tool that numbers the servos, against one or two imaginary ones."""

import pytest
from neck_sim import NOD, Bench

from robin.neck_number import IDS, Numbered, number

SLOW, FAST = 1, 2  # register 8, for 57,600 and 115,200 baud


def give(bench: Bench, servo: int) -> Numbered:
    bench.too_long = bench.clock() + 30
    return number(bench, servo, bench.wait, bench.clock)


def state(bench: Bench) -> tuple[int, int]:
    return int(bench.get("reg7")), int(bench.get("reg8"))


@pytest.mark.parametrize("servo", IDS.values())
@pytest.mark.parametrize("as_new", [0, 1])
def test_a_new_servo_gets_its_number_and_speed(servo: int, as_new: int) -> None:
    bench = Bench(answers_as_new=as_new)
    assert give(bench, servo) == Numbered(True, "ok", 1, 57600)
    assert state(bench) == (servo, FAST)


@pytest.mark.parametrize("was", [0, 1, 3, 57, 252])
@pytest.mark.parametrize("speed", [SLOW, FAST])
def test_it_finds_any_number_at_either_speed(was: int, speed: int) -> None:
    bench = Bench(reg7=was, reg8=speed)
    baud = {SLOW: 57600, FAST: 115200}[speed]
    assert give(bench, 2) == Numbered(True, "ok", was, baud)
    assert state(bench) == (2, FAST)


def test_twice_does_no_harm() -> None:
    bench = Bench()
    give(bench, 3)
    assert give(bench, 3) == Numbered(True, "ok", 3, 115200)
    assert state(bench) == (3, FAST)


@pytest.mark.parametrize(
    "other_id,other_speed,why",
    [(1, SLOW, "garbled"), (2, SLOW, "several"), (1, FAST, "several")],
)
def test_two_servos_are_refused_and_left_alone(
    other_id: int, other_speed: int, why: str
) -> None:
    bench = Bench(
        second=1, other_id=other_id, other_speed=other_speed, pos=700, other_pos=3000
    )
    assert give(bench, 3).why == why
    assert state(bench) == (1, SLOW)


@pytest.mark.parametrize("seed", range(8))
def test_two_new_servos_at_the_same_angle_are_told_apart(seed: int) -> None:
    bench = Bench(second=1, both_wobble=seed)
    assert give(bench, 3).why == "garbled"
    assert state(bench) == (1, SLOW)


@pytest.mark.parametrize("skew", range(1, 160, 7))
def test_two_that_answer_out_of_step_arent_taken_for_silence(skew: int) -> None:
    bench = Bench(second=1, skew=skew, pos=700, other_pos=3000)
    assert give(bench, 3).why == "garbled"
    assert state(bench) == (1, SLOW)


def test_none_and_the_wrong_kind_are_said() -> None:
    assert give(Bench(deaf=1), 1).why == "none"
    bench = Bench(model=1190)
    assert give(bench, 2).why == "wrong_servo"
    assert state(bench) == (1, SLOW)


def test_a_power_cut_at_any_moment_can_be_recovered_from() -> None:
    left: set[tuple[int, int]] = set()
    start = 5000  # ms: just before the first change
    for ms in range(start, start + 700, 5):
        bench = Bench()
        bench.later(ms / 1000, unplugged=1)
        cut = give(bench, 2)
        while bench.changes:  # it was all over before the power went
            bench.wait(0.01)
        left.add(state(bench))
        bench.set("unplugged", 0)
        again = give(bench, 2)
        assert again.ok and state(bench) == (2, FAST), (ms, cut)
    assert left == {(1, SLOW), (2, SLOW), (2, FAST)}, "it was cut at every stage"


@pytest.mark.parametrize("register,speed", [(7, SLOW), (7, FAST), (8, SLOW)])
def test_a_servo_that_wont_change_is_said(register: int, speed: int) -> None:
    bench = Bench(ignore_reg=register, reg8=speed)
    assert give(bench, 2).why == "wont_change"


def test_it_stays_limp() -> None:
    bench = Bench(reg64=1)  # holding, and the board only just switched on
    give(bench, 2)
    assert bench.get("reg64") == 0 and bench.get("torque_ons") == 0
    stubborn = Bench(reg64=1, ignore_torque_off=1)
    assert give(stubborn, 2).why == "wont_go_limp"
    assert state(stubborn) == (1, SLOW)


def test_it_doesnt_interrupt_a_run_or_take_a_silly_number() -> None:
    bench = Bench()
    assert give(bench, 253).why == "bad_id_or_zero"
    bench.write(NOD.command())
    bench.step(300)
    assert give(bench, 2).why == "busy"


def test_the_neck_test_still_runs_afterwards() -> None:
    from dataclasses import replace

    for servo, speed in ((1, SLOW), (1, FAST), (2, FAST), (9, SLOW)):
        bench = Bench(reg7=servo, reg8=speed)
        assert bench.run(replace(NOD, servo=servo)).ok
    bench = Bench()
    give(bench, 2)
    assert bench.run(replace(NOD, servo=2)).ok


def test_a_restarted_board_lets_go_at_either_speed() -> None:
    for speed in (SLOW, FAST):
        bench = Bench(reg8=speed)
        bench.set("reg64", 1)
        bench.set("restart_board", 1)
        bench.step(400)
        assert bench.get("reg64") == 0
