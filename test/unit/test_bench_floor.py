"""Working out how quickly he slows on the floor, against a simulated robot whose true
braking is known."""

import json
from pathlib import Path

import pytest
from floor_sim import Sensor, World
from room import Leg, Room
from safety_sim import Robot

from bench import BenchError
from bench.__main__ import main
from bench.experiments import config
from bench.floor import (
    STOPS,
    Film,
    Mounting,
    Recorded,
    Session,
    Stop,
    answer,
    measure,
)
from robin.braking_run import NotReady, Plan, Reading, Readings, ready, record_stop
from robin.safety_link import Hazard, State

FAST = Plan(250, "A", "full", simulated=True)
BACK = Plan(-100, "A", "full", simulated=True)


def world(sensor: Sensor | None = None, **knobs: float) -> World:
    made = World(Robot(**knobs), sensor or Sensor())
    made.sleep(0.5)
    return made


def learn(w: World) -> Mounting:
    return Mounting.learn(
        Recorded.parse(w.still(nose_up=False)), Recorded.parse(w.still(nose_up=True))
    )


def stop(w: World, plan: Plan = FAST, film: bool = False) -> Stop:
    mounting = learn(w)
    text = w.stop(plan)
    return measure("1", Recorded.parse(text), mounting, w.film() if film else None)


# ---- the rate ----


@pytest.mark.parametrize("plan", [FAST, BACK], ids=["forwards", "reverse"])
@pytest.mark.parametrize("brake", [900, 1500, 2500])
@pytest.mark.parametrize("seed", [1, 2])
def test_finds_the_true_rate(plan: Plan, brake: int, seed: int) -> None:
    found = stop(world(Sensor(seed), brake=brake, seed=seed), plan)
    assert found.why_not == ""
    assert found.rate == pytest.approx(brake, rel=0.05)
    assert not found.slid
    assert found.delay_ms == pytest.approx(12, abs=10)


@pytest.mark.parametrize("plan", [FAST, BACK], ids=["forwards", "reverse"])
def test_when_the_wheels_slide_they_alone_get_it_wrong(plan: Plan) -> None:
    found = stop(world(brake=3000, grip_left=1000, grip_right=1000), plan)
    assert found.wheels > 2 * 1000, "by his wheels he stopped in no time"
    assert found.rate == pytest.approx(1000, rel=0.05)
    assert found.slid


def test_if_one_wheel_grips_less_that_is_the_one_that_counts() -> None:
    straight = stop(world(brake=2000))
    assert straight.turned_deg == pytest.approx(0.18, abs=0.05), "one brakes 5 ms later"
    assert straight.rate == straight.middle
    for side in ("left", "right"):
        w = world(brake=2000)
        w.robot.set(f"grip_{side}", 1000)
        uneven = stop(w)
        assert uneven.why_not == ""
        assert uneven.turned_deg == pytest.approx(2.2, abs=0.3)
        assert uneven.rate == pytest.approx(1000, rel=0.07), "of the worse wheel"
        assert uneven.middle > 1250


@pytest.mark.parametrize("grip", [500, 700])
def test_one_wheel_sliding_on_long_after_the_other(grip: int) -> None:
    for side in ("left", "right"):
        w = world(brake=3000)
        w.robot.set(f"grip_{side}", grip)
        found = stop(w)
        assert found.why_not == ""
        assert found.rate == pytest.approx(grip, rel=0.05)


def test_the_film_finds_the_rate_by_itself() -> None:
    found = stop(world(brake=1200), film=True)
    assert found.film == pytest.approx(1200, rel=0.1)
    assert found.film_speed == pytest.approx(found.speed, rel=0.02)


# ---- the sensor ----


@pytest.mark.parametrize(
    ("ahead", "tilt"),
    [(("x", 1), ("pitch", 1)), (("y", -1), ("roll", 1)), (("x", -1), ("roll", -1))],
)
def test_however_the_sensor_is_fixed_on(
    ahead: tuple[str, int], tilt: tuple[str, int]
) -> None:
    w = world(Sensor(ahead=ahead, tilt=tilt, slope=-2), brake=1200)
    assert learn(w) == Mounting(*ahead, *tilt)
    assert stop(w).rate == pytest.approx(1200, rel=0.05)


def test_his_tilt_is_taken_out() -> None:
    nods = Sensor(nod=2, noise=2)
    assert abs(stop(world(nods)).unexplained) < 0.04
    hides_it = Sensor(nod=2, noise=2, tells_tilt=0)
    assert abs(stop(world(hides_it)).unexplained) > 0.1


def test_a_sensor_that_disagrees_with_his_speed_isnt_believed() -> None:
    found = stop(world(Sensor(nod=5, tells_tilt=0)))
    assert "by the BNO085 he lost" in found.why_not


def test_an_upside_down_sensor_is_refused() -> None:
    level = Recorded.parse(world(Sensor(slope=170)).still(nose_up=False))
    with pytest.raises(BenchError, match="right way up"):
        Mounting.learn(level, level)


def test_the_nose_has_to_go_up_far_enough() -> None:
    level = Recorded.parse(world().still(nose_up=False))
    with pytest.raises(BenchError, match="further"):
        Mounting.learn(level, level)


def test_an_angle_that_doesnt_match_the_acceleration_is_refused() -> None:
    w = world()
    level = Recorded.parse(w.still(nose_up=False))
    up = Recorded.parse(w.still(nose_up=True))
    up.sensor = [(t, r._replace(roll=2 * r.roll)) for t, r in up.sensor]
    with pytest.raises(BenchError, match="don't agree"):
        Mounting.learn(level, up)


def test_missing_readings_spoil_a_stop_only_if_there_are_many() -> None:
    assert stop(world(Sensor(lost=0.3))).why_not == (
        "readings from the BNO085 are missing"
    )


def test_a_reading_from_the_makers_own_datasheet() -> None:
    message = bytes.fromhex("AAAA DE 0100 92FF 2508 8DFE ECFF D103 000000 E7")
    expected = Reading(222, 1, -110, 2085, -371, -20, 977)
    readings = Readings()
    assert readings.feed(b"\xaa\x07" + message[:9]) == []
    assert readings.feed(message[9:]) == [expected]
    damaged = message[:8] + b"\x00" + message[9:]
    assert readings.feed(damaged + message) == [expected]


# ---- making a stop ----


def test_a_stop_is_the_safety_controllers_own() -> None:
    """He drives, the Pi goes quiet, and nothing else is ever sent."""
    w = world()
    text = w.stop(FAST)
    r = Recorded.parse(text)
    last = max(t for t, _ in r.sent)
    assert r.sent[-1][1] == 250
    assert w.clock() - last > 1.9
    assert w.robot.state == State.STOPPED
    assert w.robot.speed == 0
    assert w.robot.travel < 500, "README: he needs a metre"


def test_one_stop_after_another() -> None:
    w = world()
    for _ in range(2):
        w.stop(FAST)
        assert w.robot.state == State.STOPPED


def test_what_the_sensor_said_between_stops_is_thrown_away() -> None:
    w = world()
    mounting = learn(w)
    w.sleep(20)
    assert measure("1", Recorded.parse(w.stop(FAST)), mounting).why_not == ""
    w.sleep(20)
    assert learn(w) == mounting


def test_after_he_is_lifted_a_person_has_to_have_looked() -> None:
    w = world()
    w.stop(FAST)
    w.robot.set("bump_left", 1)
    w.sleep(0.5)
    with pytest.raises(NotReady, match="still there"):
        record_stop(w.link, w.sensor, FAST, w.clock, w.sleep, looked=True)
    w.robot.set("bump_left", 0)
    w.sleep(0.5)
    with pytest.raises(NotReady, match="another reason"):
        w.stop(FAST)
    record_stop(w.link, w.sensor, FAST, w.clock, w.sleep, looked=True)
    assert w.robot.travel > 500, "he drove again"


def test_after_somebody_held_him_too() -> None:
    w = world()
    w.stop(FAST)
    ready(w.link, w.clock, w.sleep)
    w.robot.room = Room(hand=[Leg(w.robot.x - 350, w.robot.y, 30)])  # against his tail
    for _ in range(50):
        w.link.drive(0, 0)
        w.sleep(0.02)
    assert w.robot.causes == Hazard.PUSHING
    w.robot.room = None
    with pytest.raises(NotReady, match="another reason: PUSHING"):
        w.stop(FAST)
    record_stop(w.link, w.sensor, FAST, w.clock, w.sleep, looked=True)
    assert w.robot.travel > 500, "he drove again"


def test_a_fault_isnt_cleared_even_so() -> None:
    w = world()
    w.stop(FAST)
    w.robot.set("dead_floor", 0)
    w.sleep(0.5)
    with pytest.raises(NotReady, match="FLOOR_SILENT"):
        record_stop(w.link, w.sensor, FAST, w.clock, w.sleep, looked=True)


def test_a_bump_while_he_is_stopping_spoils_it() -> None:
    w = world(brake=500)
    mounting = learn(w)
    sleep = w.sleep

    def knock(seconds: float) -> None:
        sleep(seconds)
        if w.robot.state == State.STOPPED and 50 < w.robot.speed < 180:
            w.robot.set("bump_left", 1)

    w.sleep = knock
    found = measure("1", Recorded.parse(w.stop(FAST)), mounting)
    assert "while he was stopping" in found.why_not


def test_a_stop_for_any_other_reason_is_left_for_a_person() -> None:
    w = world()
    w.stop(FAST)
    w.robot.set("bump_left", 1)
    w.robot.set("power_cycle", 1)
    with pytest.raises(NotReady):
        w.stop(FAST)
    assert w.robot.speed == 0


@pytest.mark.parametrize("when", [0.5, 2.0])
def test_he_goes_quiet_at_once_if_something_stops_him(when: float) -> None:
    w = world()
    began: list[float] = []
    sleep = w.sleep

    def press(seconds: float) -> None:
        sleep(seconds)
        if w.robot.state == State.RUN and not began:
            began.append(w.clock())
        if began and w.clock() > began[0] + when:
            w.robot.set("button", 1)

    w.sleep = press  # as the recorder sees it
    r = Recorded.parse(w.stop(FAST))
    assert max(t for t, _ in r.sent) < began[0] + when + 0.1
    assert any(speed for _, speed in r.sent) == (when > 1), "never sets off after it"
    found = measure("1", r, learn(world()))
    assert found.why_not in (
        "he never set off",
        "something else stopped him: STOP_BUTTON",
    )


def test_something_ahead_spoils_a_stop() -> None:
    assert "slowing him" in stop(world(wall_on=1, wall_x=520)).why_not


@pytest.mark.parametrize(
    "wrong", [{"floor": "kitchen"}, {"battery": "13.1"}, {"speed": 0}]
)
def test_what_a_plan_may_say(wrong: dict[str, object]) -> None:
    good: dict[str, object] = {"speed": 250, "floor": "A", "battery": "full"}
    with pytest.raises(ValueError):
        Plan(**(good | wrong))  # pyright: ignore[reportArgumentType]


# ---- the answer ----


def made_up(
    rate: float = 1800, film: float | None = None, n: int = STOPS, **plan: object
) -> list[Stop]:
    whole = {"speed": 250, "floor": "A", "battery": "full", "dusty": False} | plan
    return [
        Stop(str(i), whole, speed=248, rate=rate, middle=rate, wheels=rate, film=film)
        for i in range(n)
    ]


def full_set(rate: float = 1800, film: float = 1800) -> list[Stop]:
    return [
        stop
        for speed in (250, -100)
        for dusty, battery in ((False, "full"), (True, "full"), (False, "low"))
        for stop in made_up(
            rate,
            film if speed > 0 and not dusty and battery == "full" else None,
            speed=speed,
            dusty=dusty,
            battery=battery,
        )
    ]


def test_the_answer_is_the_slowest_stop_less_a_tenth() -> None:
    stops = full_set()
    stops[-1].rate = 1700
    found = answer([Session(stops, [])])
    assert found.missing == []
    assert found.decel == 1530
    assert "HE BRAKES WORSE" not in found.says


def test_worse_than_was_assumed_is_said_loudly() -> None:
    stops = full_set()
    stops[3].rate = config("decel") * 1.05
    assert "HE BRAKES WORSE THAN WAS ASSUMED" in answer([Session(stops, [])]).says


def test_no_answer_until_there_are_enough_of_every_kind() -> None:
    stops = full_set()
    for gone in ("reverse", "forwards"):
        fewer = [s for s in stops if s.kind != ("A", True, "full", gone)][:]
        found = answer([Session(fewer, [])])
        assert found.decel is None
        assert f"floor A, dusty wheels, {gone}: 10 more stops" in found.missing
    stops[0].why_not = "something ahead was slowing him"
    assert "clean wheels, forwards: 1 more" in answer([Session(stops, [])]).says


def test_the_low_battery_is_needed_on_one_floor_only() -> None:
    other = [
        s
        for speed in (250, -100)
        for dusty in (False, True)
        for s in made_up(
            film=1800 if speed > 0 else None, speed=speed, dusty=dusty, floor="B"
        )
    ]
    assert answer([Session(full_set() + other, [])]).decel == 1620
    without = [s for s in full_set() if s.plan["battery"] == "full"]
    assert len(answer([Session(without, [])]).missing) == 2


def test_a_floor_where_nothing_counted_isnt_forgotten() -> None:
    spoilt = made_up(floor="C")
    for s in spoilt:
        s.why_not = "by the BNO085 he lost 100 mm/s, and he was doing 250"
    found = answer([Session(full_set(), []), Session(spoilt, [])])
    assert found.decel is None
    assert "floor C, clean wheels, forwards: 10 more stops" in found.missing
    assert "floor C: film 3 more" in found.says


def test_a_slow_stop_isnt_counted_among_the_ten() -> None:
    stops = full_set()
    stops[0].plan = stops[0].plan | {"speed": 100}
    assert answer([Session(stops, [])]).decel is None


def test_no_answer_while_the_film_and_the_sensor_disagree() -> None:
    found = answer([Session(full_set(film=1500), [])])
    assert found.decel is None
    assert "THE FILM SAYS" in found.says


def test_every_floor_has_to_be_filmed_in_every_session() -> None:
    unfilmed = Session(made_up(n=1), [])
    found = answer([Session(full_set(), []), unfilmed])
    assert found.missing == [
        "floor A: film 3 more straight ones forwards at full speed"
    ]


# ---- as a person uses it ----


def test_a_session_from_start_to_finish(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = tmp_path / "saturday"
    session.mkdir()
    w = world()
    (session / "level.jsonl").write_text(w.still(nose_up=False))
    assert main(["stops", str(session)], tmp_path) == 1
    assert "nose up, first" in capsys.readouterr().out
    (session / "nose-up.jsonl").write_text(w.still(nose_up=True))

    run = session / "by the back door.jsonl"
    run.write_text(w.stop(FAST))
    read = [f"{n}:{mm}" for n, mm in w.film().frames.items()]
    assert main(["film", str(run), "--fps", "240", *read[:8]], tmp_path) == 1
    assert "at least 12" in capsys.readouterr().out
    assert main(["film", str(run), "--fps", "240", *read], tmp_path) == 0
    back = session / "second.jsonl"
    back.write_text(w.stop(BACK))
    assert main(["film", str(back), "--fps", "240", *read], tmp_path) == 1
    capsys.readouterr()

    assert main(["stops", str(session)], tmp_path) == 1, "it needs many more"
    assert "film 2 more" in capsys.readouterr().out
    assert not (tmp_path / "results").exists(), "a simulated one isn't published"
    (saved,) = (tmp_path / "raw").glob("*.json")
    summary = json.loads(saved.read_text())
    assert summary["simulated"]
    assert summary["stops"][0]["rate_by_film"] == pytest.approx(1500, rel=0.12)
    for private in ("saturday", "door"):
        assert private not in saved.read_text()


def test_a_film_has_to_show_all_of_it() -> None:
    w = world()
    w.stop(FAST)
    whole = w.film()
    late = {n: mm for n, mm in whole.frames.items() if n > 75}
    with pytest.raises(BenchError, match="before he slows"):
        Film(240, late).fit()
