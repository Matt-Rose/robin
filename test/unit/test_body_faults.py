"""What's wrong with him: from each simulated fault to the list that the agent gets.

Both boards run their real decisions, his real program listens, and the Mac's real
memory adds it up. Design: body/README.md, "What's wrong with him"."""

from collections.abc import Callable
from dataclasses import replace
from itertools import count
from pathlib import Path

import pytest
from body_sim import World
from safety_sim import Robot

from robin.body.faults import (
    CANNOT,
    DAY,
    KEEP,
    LATELY,
    MANY,
    NORMAL,
    OFTEN,
    SEEN,
    Faults,
    Sure,
    Wrong,
)
from robin.body.neck import TRIES
from robin.body.symptoms import (
    COUNTS,
    LAST,
    LASTS,
    MENDED,
    MOTORS,
    NAMES,
    STARTING,
    STOPS,
    Found,
    Safety,
    Symptoms,
)
from robin.body.wire import Eye, Missed, Seen, Trouble
from robin.safety_link import Hazard, Part, State

READY = int(1000 * (STARTING + LASTS)) + 200  # ms until he says what's wrong
OVER = int(1000 * MENDED) + 1300  # ms from its end until it's off the list


class House:
    """A body, and the Mac's memory of it."""

    def __init__(self, folder: Path, pico: Robot | None = None, start: int = 0) -> None:
        self.w = World(pico=pico)
        self.pico = pico or Robot()
        self.faults = Faults(folder / "faults.json", self.time)
        self._heard = 0
        self.run(start)

    def time(self) -> float:
        return 1e9 + self.w.clock()

    def run(self, ms: int) -> None:
        for _ in range(0, ms, 100):
            self.w.run(100)
            told = self.w.got(Trouble)
            for m in told[self._heard :]:
                self.faults.hear("r", m)
            self._heard = len(told)

    def acknowledge(self) -> None:
        """By whoever drives it. His own program can't."""
        p = self.pico
        p.enable = False
        p.drive(0)
        p.ack = p.status.stop_id
        self.run(1500)
        p.ack = 0

    @property
    def wrong(self) -> list[Wrong]:
        return self.faults.wrong("r")

    @property
    def names(self) -> list[tuple[str, str, str]]:
        return [(x.part, x.side, x.sure.value) for x in self.wrong]


@pytest.fixture
def house(tmp_path: Path) -> House:
    return House(tmp_path, start=READY)


@pytest.fixture
def driven(tmp_path: Path) -> Callable[..., House]:
    """With the safety controller, and something else that drives it."""

    def make(driving: bool = True, **knobs: float) -> House:
        h = House(tmp_path, Robot(**knobs), start=READY)
        if driving:
            h.pico.enable = True
            h.run(3000)
            h.pico.drive(200)
            h.run(500)
        return h

    return make


# ---- each fault, by its name and side, and off the list again ----


def test_a_healthy_one_has_nothing_wrong(driven: Callable[..., House]) -> None:
    h = driven()
    assert h.pico.state == State.RUN
    h.w.say_name()
    h.run(5000)
    assert h.wrong == [] and not h.w.wrong
    told = h.w.got(Trouble)
    assert len(told) == 1 and not told[0].unsure


@pytest.mark.parametrize("how", ["cut_to_board", "cut_to_pi", "unplugged"])
def test_the_head(how: str, house: House) -> None:
    def fault(on: bool) -> None:
        if how == "unplugged":
            house.w.unplugged = on
        else:
            house.w.head.set(how, on)

    fault(True)
    house.run(3000)
    assert house.names == [("head", "", "broken")]
    assert "asleep" in house.wrong[0].cannot
    fault(False)
    house.run(OVER)
    assert house.wrong == []


@pytest.mark.parametrize("eye", Eye)
def test_an_eye(eye: Eye, house: House) -> None:
    house.w.cameras.gone = {eye}
    house.run(2000)
    [x] = house.wrong
    assert (x.part, x.side, x.sure, x.times) == ("eye", eye, Sure.BROKEN, 1)
    assert x.seen == SEEN["gone"] and "see with that eye" in x.cannot
    assert x.since == pytest.approx(house.time() - 2, abs=0.2)
    house.w.cameras.gone = set()
    house.run(OVER)
    assert house.wrong == []


def test_the_microphones_and_the_sound_chip(house: House) -> None:
    house.w.microphones.chip = False
    house.run(2000)
    assert house.names == [("sound chip", "", "broken")]
    house.w.microphones.here = False
    house.run(10_000)  # it can't be asked now, but nobody has mended it
    assert house.names == [("microphones", "", "broken"), ("sound chip", "", "broken")]
    house.w.microphones.here = house.w.microphones.chip = True
    house.run(OVER)
    assert house.wrong == []


@pytest.mark.parametrize("asleep", [True, False])
@pytest.mark.parametrize("knob", ["deaf", "mute"])
@pytest.mark.parametrize(
    ("joint", "side"), [("nod", "nod"), ("roll", "tilt"), ("turn", "turn")]
)
def test_a_silent_neck_servo(
    joint: str, side: str, knob: str, asleep: bool, house: House
) -> None:
    if not asleep:
        house.w.say_name()
        house.run(5000)
    house.w.head.set(f"{joint}_{knob}", 1)
    house.run(3000)
    assert house.names == [("neck servo", side, "broken")]
    assert house.wrong[0].seen == SEEN["silent"]
    house.w.head.set(f"{joint}_{knob}", 0)
    house.run(OVER + 8000)  # he tries it again after 5 s, and it takes hold
    assert house.wrong == []


@pytest.mark.parametrize(
    ("knob", "value", "well", "what"),
    [("roll_reg70", 0x20, 0, "error"), ("roll_reg102", 0xFF, None, "limits")],
)
def test_a_neck_servo_with_an_error(
    knob: str, value: int, well: int | None, what: str, house: House
) -> None:
    house.w.say_name()
    house.run(5000)
    house.w.head.set(knob, value)
    house.run(4000)
    assert house.names == [("neck servo", "tilt", "broken")]
    assert house.wrong[0].seen == SEEN[what]
    if well is not None:
        house.w.head.set(knob, well)
    house.run(OVER + 8000)
    assert house.wrong == []


def test_a_servo_thats_plugged_in_again_after_he_gave_up_on_it(house: House) -> None:
    house.w.say_name()
    house.run(5000)
    house.w.head.set("roll_deaf", 1)
    house.run(int(1000 * sum(TRIES)) + 10_000)
    assert house.names == [("neck servo", "tilt", "broken")]
    house.w.head.set("roll_deaf", 0)
    house.run(int(1000 * TRIES[-1]) + 10_000)
    assert house.wrong == []


def test_a_servo_that_wont_let_go_reports_an_error_and_isnt_silent(
    house: House,
) -> None:
    house.w.say_name()
    house.run(5000)
    house.w.head.set("roll_ignore_torque_off", 1)
    house.w.head.set("roll_reg70", 0x20)
    house.run(5000)
    assert house.names == [("neck servo", "tilt", "broken")]
    assert house.wrong[0].seen == SEEN["error"]


def test_a_silent_head_says_nothing_about_the_neck(house: House) -> None:
    house.w.head.set("roll_deaf", 1)
    house.run(3000)
    house.w.unplugged = True
    house.run(OVER)
    assert house.names == [("head", "", "broken"), ("neck servo", "tilt", "broken")]


def test_a_hot_neck_is_only_suspected(house: House) -> None:
    house.w.say_name()
    house.run(5000)
    house.w.head.set("nod_temperature", 62)
    house.run(4000)
    assert house.names == [("neck", "", "suspected")]
    house.w.head.set("nod_temperature", 30)
    house.run(OVER + 60_000)
    assert house.wrong == []


@pytest.mark.parametrize("driving", [True, False])
@pytest.mark.parametrize("which", range(8))
def test_a_silent_drop_sensor(
    which: int, driving: bool, driven: Callable[..., House]
) -> None:
    h = driven(driving)
    h.pico.set("dead_floor", which)
    h.run(2500)
    part, side = NAMES[Part(which)]
    assert h.names == [(part, side, "broken")] and h.wrong[0].cannot == "drive"
    h.pico.set("dead_floor", -1)
    h.run(OVER)  # nobody has acknowledged the stop, so the controller still names it
    assert bool(h.pico.status.faults) is driving
    assert h.wrong == [] and not h.w.wrong


@pytest.mark.parametrize("driving", [True, False])
@pytest.mark.parametrize("restarts", [0, 1])
@pytest.mark.parametrize("which", [0, 1])
def test_a_silent_depth_sensor(
    which: int, restarts: int, driving: bool, driven: Callable[..., House]
) -> None:
    h = driven(driving, depth_restarts=restarts)
    h.pico.set("dead_depth", which)
    h.run(4000)
    side = ["looking up", "looking down"][which]
    assert h.names == [("depth sensor", side, "broken")]
    h.pico.set("dead_depth", -1)
    h.run(OVER + 3000)
    assert h.wrong == []


@pytest.mark.parametrize("stopped", [True, False])
def test_a_silent_battery_sensor(stopped: bool, driven: Callable[..., House]) -> None:
    h = driven()
    h.pico.set("bump_left", stopped)
    h.pico.drive(0)
    h.pico.set("dead_battery", 1)
    h.run(5000)
    assert h.names == [("battery sensor", "", "broken")]
    h.pico.set("dead_battery", 0)
    h.run(OVER)
    assert h.wrong == []


def test_a_sensor_that_has_never_worked(driven: Callable[..., House]) -> None:
    """It isn't missed, because nobody ever heard from it."""
    h = driven(driving=False, dead_floor=5)
    h.pico.enable = True
    h.run(20_000)
    assert h.pico.state == State.STOPPED
    assert h.names == [("drop sensor", "rear right", "broken")]
    h.pico.set("dead_floor", -1)
    h.run(OVER)
    assert h.wrong == []


def test_one_is_mended_while_another_still_stops_him(
    driven: Callable[..., House],
) -> None:
    h = driven()
    h.pico.set("dead_floor", 3)
    h.run(3000)
    h.pico.set("dead_floor", 6)
    h.run(OVER)
    assert h.names == [("drop sensor", "behind the left wheel", "broken")]


@pytest.mark.parametrize(
    ("then", "what"),
    [
        ("cut_rs485_{}", "silent"),
        ("motor_error", "error"),
        ("motor_mode", "error"),
        ("motor_deaf", "runaway"),
    ],
)
@pytest.mark.parametrize(("only", "side"), [(1, "left"), (2, "right")])
def test_a_motor(
    only: int,
    side: str,
    then: str,
    what: str,
    driven: Callable[..., House],
) -> None:
    h = driven(only_motor=only)
    knob = then.format(side)
    h.pico.set(knob, 1)
    h.pico.drive(0 if what == "runaway" else 200)
    h.run(4000)
    assert h.names == [("motor", side, "broken")]
    assert h.wrong[0].seen == SEEN[what]
    h.pico.set(knob, 2 if knob == "motor_mode" else 0)
    assert h.wrong  # without power, nobody can tell yet
    h.acknowledge()
    h.run(OVER)
    assert h.wrong == []


@pytest.mark.parametrize(
    ("knobs", "what", "sure"),
    [
        ({"relay_welded": 1}, "stuck", Sure.BROKEN),
        ({"sense": 1}, "no power", Sure.BROKEN),
        ({"relay_hold": 15}, "timing", Sure.SUSPECTED),
    ],
)
def test_the_relay(
    knobs: dict[str, float], what: str, sure: Sure, driven: Callable[..., House]
) -> None:
    h = driven(**knobs)
    h.pico.set("bump_left", what == "timing")
    h.run(4000)
    [x] = h.wrong
    assert (x.part, x.seen, x.sure) == ("motor relay", SEEN[what], sure)
    assert x.cannot == "drive"


def test_a_relay_that_locks_him_is_one_fault_and_not_two(
    driven: Callable[..., House],
) -> None:
    h = driven(relay_hold=15)
    for _ in range(3):
        h.pico.set("bump_left", 1)
        h.run(300)
        h.pico.set("bump_left", 0)
        h.run(1000)
        h.acknowledge()
        h.pico.enable = True
        h.run(3000)
    assert Hazard.RELAY_LOCKED | Hazard.RELAY_TIMING in h.pico.hazards | h.pico.causes
    assert h.names == [("motor relay", "", "broken")]


@pytest.mark.parametrize(
    ("knob", "value", "what"), [("hang_main", 1, "crashed"), ("stall_ms", 35, "late")]
)
def test_the_safety_controllers_program(
    knob: str, value: int, what: str, driven: Callable[..., House]
) -> None:
    h = driven()
    h.pico.set(knob, value)
    h.run(12_000)
    [x] = h.wrong
    assert (x.part, x.seen) == ("safety program", SEEN[what])
    assert x.sure is Sure.SUSPECTED


def test_a_silent_safety_controller_says_nothing_about_its_parts(
    driven: Callable[..., House],
) -> None:
    h = driven(driving=False)
    h.pico.set("dead_floor", 2)
    h.run(3000)
    before = h.wrong
    h.w.pico_unplugged = True
    h.run(20_000)
    [controller] = [x for x in h.wrong if x.part == "safety controller"]
    assert controller.sure is Sure.BROKEN
    assert [x for x in h.wrong if x is not controller and x != controller] == before
    h.pico.set("dead_floor", -1)
    h.w.pico_unplugged = False
    h.run(OVER)
    assert h.wrong == [] and not h.w.wrong


def test_a_silent_driving_program_says_nothing_about_any_part_behind_it(
    driven: Callable[..., House],
) -> None:
    h = driven(driving=False)
    h.pico.set("dead_floor", 2)
    h.run(3000)
    [sensor] = h.wrong
    h.w.driver_stuck = True
    h.run(20_000)
    assert {x.part for x in h.wrong} == {"driving program", sensor.part}
    assert sensor in h.wrong


def test_one_that_goes_on_behind_a_silent_board_is_the_same_one(
    driven: Callable[..., House],
) -> None:
    """Through a restart of his program as well, so it's told of afresh."""
    h = driven(driving=False)
    h.pico.set("dead_floor", 2)
    h.run(3000)
    before = h.wrong
    h.w.pico_unplugged = True
    h.w.start()
    h.run(READY + 3000)
    h.w.pico_unplugged = False
    seen: list[list[Wrong]] = []
    for _ in range(80):
        h.run(100)
        seen.append([x for x in h.wrong if x.part == "drop sensor"])
    assert all(x == before for x in seen)


@pytest.mark.parametrize("restarts", [0, 1, 2])
def test_a_dead_sensor_is_the_same_one_after_the_controller_restarts(
    restarts: int, driven: Callable[..., House]
) -> None:
    """At first it names none, because they may still be starting. With a depth sensor
    that it keeps restarting, that takes far longer."""
    h = driven(driving=False, depth_restarts=restarts)
    h.pico.set("dead_floor", 2)
    h.run(3000)
    h.pico.set("dead_depth", 1 if restarts else -1)
    h.run(60_000 if restarts == 2 else 5000)
    before = h.wrong
    assert len(before) == (2 if restarts else 1)
    h.pico.set("power_cycle", 1)
    for _ in range(600):
        h.run(100)
        assert h.wrong == before


def test_each_crash_of_the_safety_controller_counts(
    driven: Callable[..., House],
) -> None:
    """Nobody acknowledges them, so the first is still there at the second."""
    h = driven()
    for n in range(1, 4):
        h.pico.set("hang_main", 1)
        h.run(9000)
        assert [(x.part, x.times) for x in h.wrong] == [("safety program", n)]


def test_a_safety_controller_that_was_never_there(tmp_path: Path) -> None:
    h = House(tmp_path, Robot())
    h.w.pico_unplugged = True
    h.run(READY + 1000)
    assert h.names == [("safety controller", "", "broken")]


def test_a_body_that_has_none_doesnt_miss_it(house: House) -> None:
    assert house.wrong == [] and not house.w.got(Trouble)[0].unsure


# ---- not a fault ----


@pytest.mark.parametrize("knob", ["bump_left", "bump_right", "button", "charger"])
def test_what_a_person_does(knob: str, driven: Callable[..., House]) -> None:
    h = driven()
    h.pico.set(knob, 1)
    h.run(8000)
    assert h.pico.state == State.STOPPED and h.wrong == []
    assert not any(s.times for m in h.w.got(Trouble) for s in m.seen)


def test_an_edge(driven: Callable[..., House]) -> None:
    h = driven(edge_on=1, edge_d=700, cfg_depth_fitted=0)
    h.run(6000)
    assert h.pico.causes & Hazard(0xFF) and h.wrong == []


@pytest.mark.parametrize("joint", ["nod", "roll", "turn"])
def test_a_hand_on_his_head(joint: str, house: House) -> None:
    house.w.say_name()
    house.run(5000)
    house.w.head.set(f"{joint}_hand", 900)
    house.run(3000)
    assert house.w.head.get(f"{joint}_degrees") and house.wrong == []


@pytest.mark.parametrize("part", Part)
def test_one_bad_reading(part: Part, driven: Callable[..., House]) -> None:
    h = driven(miss_part=part)
    h.pico.drive(100)
    h.run(400 if part is not Part.BATTERY else 2200)
    h.pico.set("miss_part", -1)
    h.run(4000)
    assert h.pico.pi.missed[part] and h.wrong == []


def test_a_moment_without_something(house: House) -> None:
    house.w.microphones.chip = False
    house.w.cameras.gone = {Eye.LEFT}
    house.run(int(1000 * LASTS) - 200)
    house.w.microphones.chip = True
    house.w.cameras.gone = set()
    house.run(3000)
    assert house.wrong == [] and len(house.w.got(Trouble)) == 1


def test_nothing_is_said_while_he_is_still_starting(tmp_path: Path) -> None:
    """The cameras and the rest take a while to open."""
    h = House(tmp_path)
    h.w.cameras.gone = set(Eye)
    h.run(int(1000 * STARTING) - 500)
    assert not h.w.got(Trouble)
    h.w.cameras.gone = set()
    h.run(3000)
    [m] = h.w.got(Trouble)
    assert m.seen == ()


# ---- how often, and since when ----


def test_a_loose_wire_is_one_fault_and_not_a_hundred(house: House) -> None:
    house.w.cameras.gone = {Eye.LEFT}
    house.run(2000)
    for _ in range(10):
        house.w.cameras.gone = set()
        house.run(int(1000 * MENDED) - 1000)
        house.w.cameras.gone = {Eye.LEFT}
        house.run(1000)
    assert [x.times for x in house.wrong] == [1]
    assert len(house.w.got(Trouble)) == 2


def test_three_times_in_a_day_makes_a_suspicion(house: House) -> None:
    for n in range(OFTEN):
        assert house.wrong == []
        house.w.cameras.gone = {Eye.LEFT}
        house.run(2000)
        assert [(x.sure, x.times) for x in house.wrong] == [(Sure.BROKEN, n + 1)]
        house.w.cameras.gone = set()
        house.run(OVER)
    [x] = house.wrong
    assert (x.part, x.side, x.sure, x.times) == ("eye", "left", Sure.SUSPECTED, OFTEN)
    assert "coming and going" in x.seen and x.cannot == ""
    assert x.since == pytest.approx(house.time() - 3 * (2 + OVER / 1000), abs=1)


def test_what_happens_without_the_mac_is_told_when_its_back(house: House) -> None:
    house.w.net.away = True
    for pipe in house.w.pipes:
        pipe.closed = "reset"
    for _ in range(OFTEN):
        house.w.cameras.gone = {Eye.LEFT}
        house.run(2000)
        house.w.cameras.gone = set()
        house.run(OVER)
    assert house.wrong == []
    house.w.net.away = False
    house.run(3000)
    assert house.names == [("eye", "left", "suspected")]


def test_the_same_fault_goes_on_through_a_restart(house: House) -> None:
    house.w.cameras.gone = {Eye.LEFT}
    house.run(2000)
    [before] = house.wrong
    for _ in range(OFTEN):
        house.w.start()
        house.run(1000)
        assert house.wrong == [before]  # before he can say anything about it
        house.run(READY)
        assert house.wrong == [before]
    house.w.cameras.gone = set()
    house.w.start()
    house.run(READY)
    assert house.wrong == []


def test_faults_add_up_through_restarts(house: House) -> None:
    for _ in range(OFTEN):
        house.w.cameras.gone = {Eye.LEFT}
        house.run(2000)
        house.w.cameras.gone = set()
        house.run(OVER)
        house.w.start()
        house.run(READY)
    assert house.names == [("eye", "left", "suspected")]


# ---- several at once ----


def test_the_whole_neck_silent_is_a_shared_wire(house: House) -> None:
    for joint in ("nod", "roll", "turn"):
        house.w.head.set(f"{joint}_deaf", 1)
    house.run(3000)
    [x] = house.wrong
    assert (x.part, x.side, x.sure) == ("neck servo", "all", Sure.BROKEN)
    assert "share" in x.seen


def test_both_motors_silent_are_a_shared_wire(driven: Callable[..., House]) -> None:
    h = driven()
    h.pico.set("cut_rs485_left", 1)
    h.pico.set("cut_rs485_right", 1)
    h.run(4000)
    assert h.names == [("motor", "all", "broken")]


def test_both_motors_with_an_error_of_their_own_arent(
    driven: Callable[..., House],
) -> None:
    h = driven()
    h.pico.set("motor_error", 1)
    h.run(4000)
    assert h.names == [("motor", "left", "broken"), ("motor", "right", "broken")]


# ---- the Mac's memory, over days ----


class Memory:
    def __init__(self, folder: Path) -> None:
        self.file = folder / "faults.json"
        self.now = 1e9
        self.faults = Faults(self.file, lambda: self.now)

    def hear(
        self,
        *seen: Seen,
        run: str = "a",
        unsure: tuple[str, ...] = (),
        missed: dict[Part, int] | None = None,
        up: float = 60,
        releases: int = 0,
        release: int = 0,
    ) -> list[Wrong]:
        counts = tuple(Missed(*NAMES[p], n) for p, n in (missed or {}).items())
        m = Trouble(run, seen, unsure, counts, up, releases, release)
        self.faults.hear("r", m)
        return self.wrong

    @property
    def wrong(self) -> list[Wrong]:
        """From the file, as after a restart of the Mac's program."""
        again = Faults(self.file, lambda: self.now).wrong("r")
        assert again == self.faults.wrong("r")
        return again


@pytest.fixture
def memory(tmp_path: Path) -> Memory:
    return Memory(tmp_path)


def eye(there: bool, times: int, *ago: float) -> Seen:
    return Seen("eye", "left", "gone", there, times, ago or (0,))


def test_a_suspicion_is_over_after_a_day(memory: Memory) -> None:
    assert memory.hear(eye(False, OFTEN))
    memory.now += DAY - 1
    assert memory.wrong
    memory.now += 2
    assert memory.wrong == []


def test_three_times_in_three_days_is_no_suspicion(memory: Memory) -> None:
    for n in range(1, 4):
        assert memory.hear(eye(False, n)) == []
        memory.now += DAY / 2 + 1
    [x] = memory.hear(eye(True, 4))
    assert x.times == 4  # but they count
    memory.now += 2 * KEEP
    assert memory.wrong[0].times == 0  # for so long
    memory.now -= 2 * KEEP
    memory.now += KEEP - DAY
    assert memory.hear(eye(True, 5))[0].times < 5
    memory.now += 2 * KEEP
    assert memory.hear(eye(True, 5))[0].times == 0  # still broken, for months


def test_one_that_cant_be_asked_is_still_as_it_was(memory: Memory) -> None:
    before = memory.hear(eye(True, 1))
    assert memory.hear(run="b", unsure=("eye",)) == before
    assert memory.hear(eye(True, 1), run="b") == before  # it was the same one
    assert memory.hear(run="c") == []


def test_bodies_are_kept_apart(memory: Memory) -> None:
    memory.hear(eye(True, 1))
    assert memory.faults.wrong("s") == []


def test_mended_by_somebody(memory: Memory) -> None:
    assert memory.hear(eye(False, OFTEN))
    memory.faults.mended("r", "eye")
    assert memory.wrong == []
    assert memory.hear(eye(True, OFTEN + 1))
    memory.faults.mended("r", "eye")  # he thought
    assert [x.sure for x in memory.wrong] == [Sure.BROKEN]
    memory.faults.mended("nobody", "eye")


def test_missing_many_more_readings_than_its_twin(memory: Memory) -> None:
    bad, twin = Part.DROP_FL_OUTER, Part.DROP_FR_OUTER
    assert memory.hear(missed={bad: MANY - 1}) == []
    [x] = memory.hear(missed={bad: MANY + 1, twin: MANY // 10})
    assert (x.part, x.side, x.sure) == (*NAMES[bad], Sure.SUSPECTED)
    assert str(MANY + 1) in x.seen and x.cannot == ""
    # Both: that's something else, such as the light in the room.
    assert memory.hear(missed={bad: MANY + 1, twin: MANY // 2}) == []


def test_the_macs_clock_may_step_back(memory: Memory) -> None:
    bad = Part.DROP_FL_OUTER
    memory.now = 3600 * 250_000 + 1
    memory.hear(missed={bad: 1})
    memory.now -= 2
    memory.hear(missed={bad: 2})
    memory.now -= 30 * DAY
    assert memory.hear(missed={bad: 2 + MANY})


def test_what_happened_over_days_without_the_mac_isnt_all_from_today(
    memory: Memory,
) -> None:
    bad, up = Part.DROP_FL_OUTER, 5 * DAY
    memory.hear(up=DAY)
    memory.now += 4 * DAY
    each = 0.5 * DAY, 1.5 * DAY, 2.5 * DAY
    assert memory.hear(eye(False, 3, *each), missed={bad: 3 * MANY}, up=up) == []
    memory.now += DAY / 4
    [x] = memory.hear(eye(True, 4, 0, *each), missed={bad: 3 * MANY}, up=up)
    assert x.times == 4
    # The same number in one day is something else, though nobody was there either.
    [_, y] = memory.hear(eye(True, 4, 0, *each), missed={bad: 3 * MANY}, run="b")
    assert y.part == "drop sensor"


def test_more_beginnings_than_the_message_has_room_for(memory: Memory) -> None:
    [x] = memory.hear(eye(True, 50, *range(LAST)), up=100)
    assert x.times == 50 and x.since == memory.now


def test_missed_readings_add_up_over_restarts_and_not_over_days(memory: Memory) -> None:
    half = {Part.MOTOR_LEFT: MANY // 2 + 1}
    assert memory.hear(missed=half) == memory.hear(missed=half) == []
    memory.now += 3600
    assert memory.hear(missed=half, run="b")
    memory.now += DAY - 3600
    assert memory.hear(missed=half, run="b") == []
    assert memory.hear(missed=half, run="c") == memory.wrong


def test_missed_readings_are_forgotten_though_he_says_nothing_more(
    memory: Memory,
) -> None:
    assert memory.hear(missed={Part.MOTOR_LEFT: 2 * MANY})
    memory.now += DAY + 3600
    assert memory.wrong == []


def test_none_were_missed_while_he_was_switched_off(memory: Memory) -> None:
    """So they're all from the minute since he started, not from days."""
    memory.hear()
    memory.now += 4 * DAY
    assert memory.hear(missed={Part.MOTOR_LEFT: 2 * MANY}, run="b", up=60)


def test_a_part_thats_broken_isnt_suspected_too(memory: Memory) -> None:
    seen = Seen("motor", "left", "silent", True, 1, (0,))
    [x] = memory.hear(seen, missed={Part.MOTOR_LEFT: 5 * MANY})
    assert x.sure is Sure.BROKEN


def test_a_relay_that_gets_slower(memory: Memory) -> None:
    healthy = NORMAL + LATELY
    for i in range(healthy):
        assert memory.hear(releases=i + 1, release=330) == []
    for i in range(LATELY):
        memory.now += 60
        memory.hear(releases=healthy + i + 1, release=430)
        memory.hear(releases=healthy + i + 1, release=430)  # the same one again
        assert bool(memory.wrong) is (i >= LATELY // 2)
    [x] = memory.wrong
    assert (x.part, x.sure) == ("motor relay", Sure.SUSPECTED)
    assert "430" in x.seen and "330" in x.seen
    memory.faults.mended("r", "motor relay")
    assert memory.wrong == []


def test_all_eight_drop_sensors_are_one_fault(memory: Memory) -> None:
    eight = [Seen(*NAMES[Part(i)], "silent", True, 1, (i,)) for i in range(8)]
    depth = Seen(*NAMES[Part.DEPTH_UP], "silent", True, 1, (0,))
    assert len(memory.hear(*eight[:7])) == 7
    one, two = memory.hear(*eight, depth)
    assert (one.part, two.part, two.side) == ("depth sensor", "drop sensor", "all")
    assert two.since == memory.now - 7 and "all 8" in two.seen


def test_a_newer_pi_may_say_something_unheard_of(memory: Memory) -> None:
    [x] = memory.hear(Seen("antenna", "", "bent", True, 1, (0,)))
    assert (x.part, x.seen, x.cannot) == ("antenna", "bent", "")


def test_there_are_words_for_everything_that_he_can_see() -> None:
    whats = {x[2] for x in (*MOTORS.values(), *STOPS.values())}
    assert whats <= SEEN.keys()
    assert {part for part, _ in NAMES.values()} <= CANNOT.keys()


# ---- when it's sent ----


def test_counts_alone_are_sent_now_and_then() -> None:
    now = [0.0]
    s, safety = Symptoms(lambda: now[0]), Safety(None, lambda: now[0])
    now[0] = STARTING
    told: list[float] = []
    for n in count(1):
        now[0] += 1
        s.tick(Found(), True)
        safety.missed[Part.MOTOR_LEFT] = n
        if s.news(safety):
            told.append(now[0])
        if n > 2.5 * COUNTS:
            break
    assert [b - a for a, b in zip(told, told[1:], strict=False)] == [COUNTS] * 2


def test_a_dead_sensors_missed_readings_arent_counted(
    driven: Callable[..., House],
) -> None:
    """Or one that was dead for an hour would be suspected all day."""
    h = driven(driving=False)
    h.pico.set("dead_floor", 2)
    h.run(20_000)
    h.pico.set("dead_floor", -1)
    h.run(OVER)
    assert h.pico.pi.missed[Part.DROP_FR_INNER] > 600
    counts = h.w.got(Trouble)[-1].missed
    assert sum(m.count for m in counts) < 10


def test_the_relay_lets_go_sooner_by_hand_and_thats_not_noted(
    driven: Callable[..., House],
) -> None:
    h = driven()
    h.pico.set("button", 1)
    h.run(3000)
    assert h.pico.status.release_ms and not h.w.got(Trouble)[-1].release


def test_the_button_counts_though_the_stop_is_soon_acknowledged(
    driven: Callable[..., House],
) -> None:
    h = driven()
    h.pico.set("button", 1)
    h.run(100)
    h.pico.set("button", 0)
    h.run(500)
    h.acknowledge()
    h.run(2000)
    assert h.pico.state == State.PARKED and not h.w.got(Trouble)[-1].releases


def test_a_relay_that_takes_very_long_is_timed_once_it_has_let_go(
    driven: Callable[..., House],
) -> None:
    h = driven(relay_hold=1150)
    h.pico.set("bump_left", 1)
    h.run(1000)
    assert not h.w.got(Trouble)[-1].releases
    h.run(4000)
    m = h.w.got(Trouble)[-1]
    assert m.releases == 1 and m.release > 1000


def test_how_long_the_relay_took_is_told(driven: Callable[..., House]) -> None:
    h = driven()
    h.pico.set("bump_left", 1)
    h.run(3000)
    took = h.pico.status.release_ms
    m = h.w.got(Trouble)[-1]
    assert took and (m.releases, m.release) == (1, took)
    h.pico.set("bump_left", 0)
    h.run(500)
    h.acknowledge()
    h.pico.enable = True
    h.run(3000)
    h.pico.enable = False  # parked, and it takes just as long
    h.pico.ack = 1
    h.run(2000)
    assert h.w.got(Trouble)[-1].releases == 2


# ---- different parts that go together ----


def gone(part: str, side: str, what: str, there: bool = True, times: int = 1) -> Seen:
    return Seen(part, side, what, there, times, (0,) * times)


USB = [
    gone("eye", "left", "gone"),
    gone("eye", "right", "gone"),
    gone("microphones", "", "gone"),
    gone("safety controller", "", "no answer"),
]
BUS = [
    gone(*NAMES[p], "silent")
    for p in Part
    if p <= Part.DROP_WHEEL_RIGHT or p is Part.BATTERY
]
FIVE = [
    *BUS,
    *(gone(*NAMES[p], "silent") for p in (Part.DEPTH_UP, Part.DEPTH_DOWN)),
    gone("head", "", "no answer"),
]


@pytest.mark.parametrize(
    ("parts", "name"),
    [(USB, "USB"), (FIVE, "5 V supply"), (BUS, "floor sensors' wire")],
)
def test_what_goes_together_is_one_fault(
    parts: list[Seen], name: str, memory: Memory
) -> None:
    [one] = memory.hear(*parts)
    assert (one.part, one.sure) == (name, Sure.BROKEN) and one.cannot
    for i in range(len(parts)):
        rest = memory.hear(*parts[:i], *parts[i + 1 :], run=str(i))
        assert name not in {x.part for x in rest}, "without any one it isn't that"


def test_what_else_the_same_supply_upsets_isnt_a_fault_of_its_own(
    memory: Memory,
) -> None:
    relay = gone("motor relay", "", "timing")
    motors = [gone("motor", side, "silent") for side in ("left", "right")]
    [one] = memory.hear(*FIVE, relay, *motors)
    assert one.part == "5 V supply"
    found = memory.hear(*FIVE, gone("eye", "left", "gone"))
    assert {x.part for x in found} == {"5 V supply", "eye"}, "but that one is"


def test_a_supply_that_comes_and_goes_is_suspected(memory: Memory) -> None:
    [one] = memory.hear(*(replace(x, there=False, times=3, ago=(0, 1, 2)) for x in USB))
    assert (one.part, one.sure, one.times) == ("USB", Sure.SUSPECTED, 3)
    assert "keeps coming and going" in one.seen
    assert one.cannot == "", "he can do it all again"


def came_and_went(*parts: Seen, times: int = OFTEN) -> list[Seen]:
    ago = tuple(range(times))
    return [replace(x, there=False, times=times, ago=ago) for x in parts]


@pytest.mark.parametrize(
    ("parts", "name"),
    [
        ([*USB, gone("sound chip", "", "no answer")], "USB"),
        ([*FIVE, gone("motor relay", "", "timing")], "5 V supply"),
        (BUS, "floor sensors' wire"),
    ],
)
def test_somebody_repairs_what_they_share(
    parts: list[Seen], name: str, memory: Memory
) -> None:
    """The adults' page knows it by the name that it has on the list."""
    assert name in {x.part for x in memory.hear(*came_and_went(*parts))}
    memory.faults.mended("r", name)
    assert memory.wrong == []
    again = came_and_went(*parts, times=OFTEN + 1)
    assert memory.hear(*again) == [], "once more is no habit"


def test_repairing_what_they_share_mends_nothing_else(memory: Memory) -> None:
    blurred = replace(gone("eye", "left", "error"), there=False, times=OFTEN)
    stuck = replace(gone("motor relay", "", "stuck"), there=False, times=OFTEN)
    others = [replace(x, ago=(0, 1, 2)) for x in (blurred, stuck)]
    memory.hear(*came_and_went(*USB, *FIVE), *others)
    memory.faults.mended("r", "USB")
    left = {"5 V supply", "eye", "motor relay"}
    assert {x.part for x in memory.wrong} == left
    memory.faults.mended("r", "5 V supply")
    assert {x.part for x in memory.wrong} == {"eye", "motor relay"}


def test_what_they_share_stays_on_the_list_if_its_still_gone(memory: Memory) -> None:
    memory.hear(*(replace(x, times=3, ago=(0, 1, 2)) for x in USB))
    memory.faults.mended("r", "USB")  # they thought
    [one] = memory.wrong
    assert (one.part, one.sure, one.times) == ("USB", Sure.BROKEN, 1)


def test_one_thats_gone_now_isnt_hidden_by_what_all_of_them_did_before(
    memory: Memory,
) -> None:
    before = [replace(x, there=False, times=3, ago=(0, 1, 2)) for x in USB]
    found = memory.hear(replace(before[0], there=True), *before[1:])
    assert "USB" not in {x.part for x in found}
    [left] = [x for x in found if x.sure is Sure.BROKEN]
    assert (left.part, left.side) == ("eye", "left")


@pytest.mark.parametrize("there", [True, False])
def test_a_shared_supply_hides_only_what_it_explains(
    there: bool, memory: Memory
) -> None:
    supply = [replace(x, there=there, times=3, ago=(0, 1, 2)) for x in FIVE]
    stuck = gone("motor relay", "", "stuck")
    ribbon = gone("microphones' ribbon", "", "flat")
    found = memory.hear(*supply, stuck, ribbon)
    parts = {x.part for x in found}
    assert parts == {"5 V supply", "motor relay", "microphones' ribbon"}


def test_the_ribbon_is_told_while_usb_only_came_and_went(memory: Memory) -> None:
    before = [replace(x, there=False, times=3, ago=(0, 1, 2)) for x in USB]
    ribbon = gone("microphones' ribbon", "", "flat")
    assert {x.part for x in memory.hear(*before, ribbon)} == {"USB", ribbon.part}
    assert [x.part for x in memory.hear(*USB, ribbon, run="b")] == ["USB"]


def test_everything_on_usb_pulled_from_the_running_program(
    driven: Callable[..., House],
) -> None:
    h = driven()
    h.w.cameras.gone |= {Eye.LEFT, Eye.RIGHT}
    h.w.microphones.here = False
    h.w.pico_unplugged = True
    h.run(5000)
    assert [x.part for x in h.wrong] == ["USB"]
    assert h.wrong[0].cannot == "hear, see, speak or drive"
