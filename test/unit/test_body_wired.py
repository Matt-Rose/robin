"""Is he wired right? A pretend person does what the check asks, to a robot whose leads
may be in the wrong places. The robot is the simulated safety controller and head, with
a pretend lidar and gyro."""

import itertools
import math
import os
import subprocess
import threading
import time
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest
from head_sim import Head
from room import Wall
from room_sim import PretendGyro, PretendLidar
from safety_sim import Robot

from robin.body.around import Fitted, Sensors
from robin.body.shape import TRACK
from robin.body.wired import (
    BACK,
    DROPS,
    Check,
    Hand,
    Real,
    Report,
    Seen,
    Terminal,
    find_hand,
)
from robin.braking_run import NotReady
from robin.head_link import HeadLink
from robin.safety_link import Hazard, Link, Part, Picture, State

UP, DOWN = Part.DEPTH_UP, Part.DEPTH_DOWN
STRAIGHT = {p: (p,) for p in Part}


class Backwards(PretendLidar):
    """Its angles run the other way."""

    def _measure(self, x: float, y: float, heading: float) -> int:
        angle, self._angle = self._angle, -self._angle % 360
        try:
            return super()._measure(x, y, heading)
        finally:
            self._angle = angle


class House(Real):
    """`leads`: which sensors answer at each one's place. `motors`: which of the two
    orders each wheel obeys, the left one first, and which way round. His safety
    controller can't know it, so the simulator goes as he was told, and `went` is what a
    person sees."""

    def __init__(
        self,
        leads: Mapping[int, tuple[int, ...]] | None = None,
        motors: tuple[tuple[int, int], tuple[int, int]] = ((0, 1), (1, 1)),
        around: bool = False,
        his: Fitted | None = None,
        lidar: PretendLidar | None = None,
        head: bool = True,
        knobs: Mapping[str, float] | None = None,
    ) -> None:
        self.leads = {**STRAIGHT, **(leads or {})}
        self.motors = motors
        self.robot = Robot(**(knobs or {}))
        self.around = around
        self.his = his or Fitted()
        self.gyro = PretendGyro(self._pose)
        self.lidar = lidar or PretendLidar(self._pose)
        self.lidar.pose = self._pose
        self.block: int | None = None  # the place that it's under
        self.head = Head()
        self.driven = self.dark = 0
        self.went = [0.0, 0.0]  # mm forwards, and radians to the left
        sensors = Sensors(
            self.clock,
            self.his if around else Fitted("", ""),
            lambda: self.lidar,
            lambda: self.gyro,
            self.gyro,
            whole=True,
        )
        self.robot.step(400)  # it's been on for a while
        super().__init__(
            Link(self, self.clock, self.sleep),
            sensors,
            HeadLink(self.head, self.clock, first=1) if head else None,
            (around, self.his.lidar_front, around, self.his.gyro_left),
            self.clock,
            self.sleep,
        )

    def _pose(self) -> tuple[float, float, float]:
        return self.robot.x, self.robot.y, self.robot.heading

    def read(self, size: int, /) -> bytes:
        return self.robot.read()

    def write(self, data: bytes, /) -> None:
        self.robot.feed(data)

    def clock(self) -> float:
        return self.robot.t / 1000

    def sleep(self, seconds: float) -> None:
        for _ in range(round(seconds * 1000)):
            self.robot.step(1)
            speeds = self.robot.wheels
            left, right = (way * speeds[order] for order, way in self.motors)
            self.went[0] += (left + right) / 2000
            self.went[1] += (right - left) / TRACK / 1000
            if self.around:
                self.head.step()
                self.lidar.step()
                self.gyro.step()
                lit = any(any(x) for x in self.head.left_eye)
                self.dark = 0 if lit or not self.lidar.turning else self.dark + 1
                assert self.dark < 250, "it turns in the dark, for more than a blink"

    def look(self) -> Seen:
        seen = super().look()
        floor = list(seen.floor)
        for part in self.leads[self.block] if self.block is not None else ():
            floor[part] -= 20
        return replace(seen, floor=tuple(floor))

    def go(self, left: int, right: int, mm: float) -> str:
        self.driven += 1
        return super().go(left, right, mm)


class Person:
    """Does as he's asked, for two seconds each time, and says what he sees."""

    def __init__(self, house: House, **wrong: str) -> None:
        """`wrong`: does this instead of what he's asked, the first time."""
        self.house, self.wrong = house, wrong
        self.asked: list[str] = []
        self.told: list[str] = []
        self.undo: list[tuple[str, float]] = []
        self.away_at = math.inf
        sleep = house.sleep

        def watched(seconds: float) -> None:
            sleep(seconds)
            if house.clock() >= self.away_at:
                self.away()
            self.watch()

        house.sleep = watched  # type: ignore[method-assign]
        house._sleep = watched  # type: ignore[reportPrivateUsage]

    def watch(self) -> None:
        """All the time, while he waits."""

    def away(self) -> None:
        self.away_at, self.house.block = math.inf, None
        for knob, value in self.undo:
            self.house.robot.set(knob, value)
        self.undo = []

    def set(self, knob: str, value: float, after: float) -> None:
        self.house.robot.set(knob, value)
        self.undo.append((knob, after))

    def please(self, what: str, words: str) -> None:
        h = self.house
        assert not h.lidar.turning, "it turns while he waits for somebody"
        assert h.robot.speed < 1
        self.asked.append(what)
        self.away()
        self.do(self.wrong.pop(what.replace(" ", "_"), what))
        self.away_at = h.clock() + 2

    def do(self, what: str) -> None:
        h = self.house
        match what.split():
            case ["drop", place]:
                h.block = int(place)
            case ["hand", part, row, col]:
                [seen_by] = h.leads[int(part)]
                self.set("hand_on", seen_by, -1)
                self.set("hand_row", int(row), 0)
                self.set("hand_col", int(col), 0)
            case ["box", "ahead"]:
                h.lidar.room.put("box", Wall(388, -100, 388, 100))
            case ["box", "left"]:
                h.lidar.room.put("box", Wall(-100, 503, 100, 503))
            case ["box", "right"]:
                h.lidar.room.put("box", Wall(-100, -503, 100, -503))
            case ["turn", "right"]:
                h.robot.set("heading", h.robot.heading - math.pi / 2)
            case ["turn", "left"]:
                h.robot.set("heading", h.robot.heading + math.pi / 2)
            case [name] if name in Hazard.__members__:
                places = {Hazard[name].value.bit_length() - 1}
                for answers in (h.leads.get(100 + p, (p,)) for p in places):
                    for one in answers:
                        self.set(
                            str(Hazard(1 << one).name).lower().split("stop_")[-1], 1, 0
                        )
            case _:
                h.lidar.room.put("box")

    def answer(self, words: str) -> str:
        assert self.house.robot.speed < 1
        if "type go" in words:
            self.house.went = [0.0, 0.0]
            return self.wrong.pop("go", "go")
        if "What did he do" not in words:
            return ""
        ahead, turned = self.house.went
        if abs(turned) > 0.2:
            return "l" if turned > 0 else "r"
        return "f" if ahead > 100 else "b" if ahead < -100 else "n"

    def tell(self, words: str) -> None:
        self.told.append(words)


def check(house: House, **wrong: str) -> tuple[Report, Person]:
    person = Person(house, **wrong)
    return Check(house, person, house.clock).run(), person


def swapped(a: int, b: int) -> dict[int, tuple[int, ...]]:
    return {a: (b,), b: (a,)}


def test_all_is_well() -> None:
    house = House(around=True)
    report, person = check(house)
    assert report.wrong == []
    assert len(report.right) == 8 + 4 + 2 + 2 + 1
    assert house.driven == 2
    asked = [x for x in person.asked if x not in ("nothing", "step back")]
    assert len(asked) == len(set(asked)), "nothing was asked twice"
    baselines = [x for x in person.told if "drop sensor" in x and "Right" not in x]
    real = (40, 40, 40, 40, 119, 119, 66, 66)
    for said, mm in zip(baselines[1:9], real, strict=True):
        assert float(said.split()[0]) == pytest.approx(mm, abs=1)


@pytest.mark.parametrize(("a", "b"), list(itertools.combinations(DROPS, 2)))
def test_two_drop_sensors_swapped(a: Part, b: Part) -> None:
    house = House(swapped(a, b))
    report, _ = check(house)
    [wrong] = report.wrong
    assert DROPS[a] in wrong and DROPS[b] in wrong and "swapped" in wrong
    assert house.driven == 0 and house.robot.travel == 0, "not until that's mended"


def test_the_bumpers_ends_swapped() -> None:
    left, right = 8, 9
    report, _ = check(House({100 + left: (right,), 100 + right: (left,)}))
    [wrong] = report.wrong
    assert "left end" in wrong and "right end" in wrong and "swapped" in wrong


def test_the_depth_sensors_swapped() -> None:
    report, _ = check(House(swapped(UP, DOWN)))
    assert len(report.wrong) == 2 and all("swapped" in x for x in report.wrong)


@pytest.mark.parametrize("how", range(1, 8))
@pytest.mark.parametrize("part", [UP, DOWN])
def test_a_depth_sensor_turned_on_its_board(how: int, part: Part) -> None:
    """What it says to set is what makes it right."""
    knob = "up" if part is UP else "down"
    report, _ = check(House(knobs={f"mount_{knob}": how}))
    [wrong] = report.wrong
    values = [x == "true" for x in wrong.split(": ")[-1].split(", ")]
    assert sum(v << i for i, v in enumerate(values)) == how
    assert check(House(knobs={f"mount_{knob}": how, f"cfg_turn_{knob}": how}))[0].right


@pytest.mark.parametrize(
    ("motors", "why"),
    [
        (((1, 1), (0, 1)), "the two motors are swapped"),
        (((0, -1), (1, 1)), "the left motor turns the wrong way"),
        (((0, 1), (1, -1)), "the right motor turns the wrong way"),
        (((0, -1), (1, -1)), "both motors turn the wrong way"),
        (((1, -1), (0, 1)), "swapped, and the left one turns the wrong way"),
        (((1, 1), (0, -1)), "swapped, and the right one turns the wrong way"),
        (((1, -1), (0, -1)), "swapped, and both turn the wrong way"),
    ],
)
def test_motors(motors: Any, why: str) -> None:
    house = House(motors=motors)
    report, _ = check(house)
    [wrong] = report.wrong
    assert wrong.endswith(why)
    assert house.robot.speed == 0 and house.robot.state != State.RUN


def test_one_that_answers_for_two_places() -> None:
    a, b = Part.DROP_FL_OUTER, Part.DROP_REAR_LEFT
    report, _ = check(House({b: (a,)}))
    [wrong] = report.wrong
    assert wrong == f"{DROPS[b]}: the {DROPS[a]} answers instead"


def test_a_wire_that_touches_its_neighbour() -> None:
    a, b = Part.DROP_FL_OUTER, Part.DROP_FL_INNER
    report, _ = check(House({a: (a, b)}))
    assert report.wrong == [f"{DROPS[a]}: the {DROPS[b]} answers too"]


def test_one_that_never_answers() -> None:
    a = Part.DROP_WHEEL_LEFT
    assert check(House({a: ()}))[0].wrong == [f"{DROPS[a]}: it never answered"]
    house = House(knobs={"dead_floor": a})
    house.sleep(11)  # it may still be starting up until then
    assert check(house)[0].wrong == [f"{DROPS[a]}: it says nothing at all"]


def test_one_that_cant_see_the_floor() -> None:
    [wrong] = check(House(knobs={"blind_floor": 2}))[0].wrong
    assert DROPS[Part.DROP_FR_INNER] in wrong and "can't see this floor" in wrong


def test_one_that_always_answers() -> None:
    report, person = check(House(knobs={"charger": 1}))
    assert "charger: it answers when nothing touches it" in report.wrong
    assert "CHARGER" not in person.asked


def test_a_floor_thats_taken_for_an_edge_isnt_the_motors_fault() -> None:
    a = Part.DROP_REAR_LEFT

    class Low(House):
        """Its baseline in config.hpp is far too small."""

        def look(self) -> Seen:
            seen = super().look()
            return replace(seen, hazards=seen.hazards | Hazard(1 << a))

    report, person = check(Low())
    [wrong] = report.wrong
    assert DROPS[a] in wrong and "baseline_mm in config.hpp to 11" in wrong
    assert person.house.driven == 0


def test_a_reading_missed_now_and_then_is_nothing() -> None:
    class Misses(House):
        looks = 0

        def look(self) -> Seen:
            seen, self.looks = super().look(), self.looks + 1
            floor = list(seen.floor)
            floor[3] *= self.looks % 20 > 0
            return replace(seen, floor=tuple(floor))

    report, person = check(Misses())
    assert report.wrong == []
    [said] = [x for x in person.told if x.endswith(f"  {DROPS[Part.DROP_FR_OUTER]}")]
    assert float(said.split()[0]) == pytest.approx(40, abs=1)


def test_doing_nothing_never_passes() -> None:
    class Asleep(Person):
        def do(self, what: str) -> None:
            pass

    house = House(around=True)
    person = Asleep(house)
    report = Check(house, person, house.clock, patience=3).run()
    assert report.right == []
    assert person.asked.count("drop 0") == 3
    assert house.robot.travel == 0


def test_one_slip_is_asked_for_again() -> None:
    house = House(around=True)
    slips = {
        "drop_0": "drop 1",
        "BUMP_LEFT": "BUMP_RIGHT",
        "hand_8_0_0": "hand 9 0 1",
        "box_ahead": "nothing",
        "turn_left": "nothing",
        "go": "",
    }
    report, person = check(house, **slips)
    assert report.wrong == [] and len(report.right) == 17
    assert all(person.asked.count(x) == 2 for x in ("drop 0", "BUMP_LEFT", "turn left"))


def test_an_arm_that_hangs_into_the_other_ones_view_is_no_swap() -> None:
    def see(rows: range) -> Picture:
        grid = [[1000] * 8 for _ in range(8)]
        for r, c in itertools.product(rows, range(4)):
            grid[r][c] = 120
        whole = tuple(tuple(row) for row in grid)
        return Picture(0, whole, whole)

    bare = {UP: see(range(0)), DOWN: see(range(0))}
    # It's low in the view of the one that looks up, and all over the other one's.
    hand = find_hand(UP, {UP: see(range(6, 8)), DOWN: see(range(8))}, bare)
    assert hand == Hand(DOWN, UP, (1, 0), (1, 0))
    c = Check(House(), Person(House()), lambda: 0)
    sees = {(r, x): Hand(UP, UP, (r, x), (r, x)) for r in (0, 1) for x in (0, 1)}
    c._judge_depth(UP, {**sees, (1, 0): hand})  # type: ignore[reportPrivateUsage]
    assert c.report.wrong == []
    other = Hand(DOWN, DOWN, (0, 0), (0, 0))
    c._judge_depth(UP, {**sees, (1, 0): other})  # type: ignore[reportPrivateUsage]
    assert "only the" in c.report.wrong[0] and "swapped" not in c.report.wrong[0]


def test_somebody_who_stands_too_near_steps_back_first() -> None:
    class Near(Person):
        def answer(self, words: str) -> str:
            if "nothing is near" in words:
                self.house.lidar.room.put("box")
            return super().answer(words)

        def please(self, what: str, words: str) -> None:
            super().please(what, words)
            if what == "step back":  # they're still there when it has been said
                self.house.lidar.room.put("box", Wall(500, -200, 500, 200))

    house = House(around=True)
    assert Check(house, Near(house), house.clock).run().wrong == []


def test_brushing_past_another_on_the_way_is_no_answer() -> None:
    class Clumsy(Person):
        def do(self, what: str) -> None:
            super().do(what)
            if what.startswith("drop"):
                self.set("bump_left", 1, 0)
                self.brushed = self.house.clock() + 0.2

        brushed = math.inf

        def watch(self) -> None:
            if self.house.clock() >= self.brushed:
                self.brushed = math.inf
                self.house.robot.set("bump_left", 0)

    house = House()
    person = Clumsy(house)
    report = Check(house, person, house.clock).run()
    assert report.wrong == [] and person.asked.count("drop 0") == 1


def test_a_corner_that_shows_no_hand() -> None:
    class Short(Person):
        def do(self, what: str) -> None:
            if what != "hand 8 1 1":
                super().do(what)

    house = House()
    report = Check(house, Short(house), house.clock, patience=3).run()
    assert "only 3 of its 4 corners" in report.wrong[0]


def test_he_never_sets_off_until_hes_told_to() -> None:
    class Wary(Person):
        def answer(self, words: str) -> str:
            return "wait" if "type go" in words else super().answer(words)

    house = House()
    report = Check(house, Wary(house), house.clock).run()
    assert house.driven == 0 and "motors" in report.wrong[0]


def test_what_he_did_counts_though_somebody_stopped_him() -> None:
    """Who sees him go the wrong way presses the button, as they should."""

    class Quick(Person):
        def watch(self) -> None:
            if self.house.went[0] > 30:
                self.house.robot.set("button", 1)

        def answer(self, words: str) -> str:
            self.house.robot.set("button", 0)
            said = super().answer(words)
            if "What did he do" in words and self.house.went[0] > 20:
                return "f"
            return said

    house = House(motors=((0, -1), (1, -1)))
    [wrong] = Check(house, Quick(house), house.clock).run().wrong
    assert wrong.endswith("both motors turn the wrong way") and house.driven == 2


def test_what_was_typed_before_a_question_is_no_answer_to_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    keys, terminal = os.openpty()
    with open(terminal) as stdin:
        monkeypatch.setattr("sys.stdin", stdin)
        os.write(keys, b"go\n")
        time.sleep(0.05)
        later = threading.Timer(0.3, lambda: os.write(keys, b"wait\n"))
        later.start()
        assert Terminal().answer("type go: ") == "wait"
    os.close(keys)


def test_he_goes_as_far_as_he_says() -> None:
    house = House()
    assert house.go(-80, -80, BACK) == ""
    assert BACK <= -house.robot.x < BACK + 40
    assert house.robot.speed == 0


def test_the_stop_button_ends_a_movement() -> None:
    house = House()
    sleep, pressed = house.sleep, False

    def hand_on_it(seconds: float) -> None:
        nonlocal pressed
        sleep(seconds)
        if house.robot.x < -30 and not pressed:
            pressed = True
            house.robot.set("button", 1)

    house._sleep = hand_on_it  # type: ignore[reportPrivateUsage]
    assert "STOP_BUTTON" in house.go(-80, -80, BACK)
    assert house.robot.x > -70


# ---- the lidar and the gyro ----


@pytest.mark.parametrize("front", [180, 90, 37, 352.5])
def test_the_lidar_the_wrong_way_round(front: float) -> None:
    house = House(around=True)
    house.lidar.front = front
    report, _ = check(house)
    [wrong] = report.wrong
    assert abs(float(wrong.split("= ")[1].split()[0]) - front) < 1
    put_right = House(around=True, his=Fitted(lidar_front=front))
    put_right.lidar.front = front
    assert check(put_right)[0].wrong == []


def test_its_angles_run_the_other_way() -> None:
    report, _ = check(House(around=True, lidar=Backwards(lambda: (0, 0, 0))))
    [wrong] = report.wrong
    assert "lidar" in wrong and "the other way" in wrong


def test_a_box_thats_only_seen_the_last_time_and_in_the_wrong_place() -> None:
    house = House(around=True, lidar=Backwards(lambda: (0, 0, 0)))
    person = Person(house)
    do, left = person.do, iter(["nothing", "nothing"])
    person.do = lambda what: do(next(left, what) if what == "box left" else what)  # type: ignore[method-assign]
    [wrong] = Check(house, person, house.clock).run().wrong
    assert "lidar" in wrong and "the other way" in wrong
    assert person.asked.count("box left") == 3 and house.driven == 0


def test_a_box_on_the_wrong_side_once_or_a_turn_the_wrong_way_is_only_a_slip() -> None:
    house = House(around=True)
    report, person = check(house, box_left="box right", turn_left="turn right")
    assert report.wrong == []
    assert person.asked.count("box left") == person.asked.count("turn left") == 2


def test_a_dumb_lidar_and_a_dumb_gyro() -> None:
    house = House(around=True)
    house.lidar.dumb = house.gyro.dumb = True
    assert [x.split(":")[0] for x in check(house)[0].wrong] == ["lidar", "gyro"]


def test_without_lit_eyes_the_lidar_never_turns() -> None:
    house = House(around=True, head=False)
    assert house.scan() == []
    assert 0x82 not in house.lidar.commands


def test_a_gyro_that_counts_the_other_way() -> None:
    house = House(around=True)
    house.gyro.left = -1
    [wrong] = check(house)[0].wrong
    assert "gyro_left = -1" in wrong
    put_right = House(around=True, his=Fitted(gyro_left=-1))
    put_right.gyro.left = -1
    assert check(put_right)[0].wrong == []


def test_a_safety_controller_that_says_nothing() -> None:
    house = House()
    house.read = lambda size, /: b""  # type: ignore[method-assign]
    sleep = house.sleep

    def not_for_ever(seconds: float) -> None:
        assert house.clock() < 30
        sleep(seconds)

    house.sleep = not_for_ever  # type: ignore[method-assign]
    house._sleep = not_for_ever  # type: ignore[reportPrivateUsage]
    with pytest.raises(NotReady, match="says nothing"):
        check(house)


# ---- the Mac's half ----


def test_his_programs_start_again_whatever_happens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wired = pytest.importorskip("wired")
    ran: list[str] = []
    answers = {"stop": 0, "wired": 1, "start": 0}

    def run(command: list[str], timeout: float = 0) -> subprocess.CompletedProcess[str]:
        ran.append(next(k for k in answers if k in command[-1]))
        if answers[ran[-1]] < 0:
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, answers[ran[-1]])

    monkeypatch.setattr(wired.subprocess, "run", run)
    assert wired.check(["ssh"]) == 1
    answers["wired"] = -1
    assert wired.check(["ssh"]) == 1
    assert ran == ["stop", "wired", "start"] * 2
    answers["stop"] = 255
    assert wired.check(["ssh"]) == 1
    assert ran[6:] == ["stop", "start"], "one of the two may have stopped"
