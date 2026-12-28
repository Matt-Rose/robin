"""Driving him from the Mac's keyboard, without a window: keys in, and the simulated
robot moves."""

from pathlib import Path

import pytest
from body_sim import World
from safety_sim import Robot

from robin.body.battery_log import BatteryLog
from robin.body.by_hand import AHEAD, BACK, Hand
from robin.body.gate import Picture
from robin.body.wire import Allow, Drive, Sound, Wheels
from robin.head_link import Sign
from robin.safety_link import State


class Desk:
    def __init__(self, folder: Path) -> None:
        self.pico = Robot(battery_mv=13_200)
        self.w = World(pico=self.pico)
        self.w.mac.staying = False
        self.hand = Hand(BatteryLog(folder / "battery.json"), self.w.clock)
        self._heard = 0

    def run(self, ms: int) -> None:
        for _ in range(0, ms, 10):
            self.w.run(10)
            heard, self._heard = self.w.mac.heard[self._heard :], len(self.w.mac.heard)
            for e in heard:
                if not isinstance(e, Sound | Picture):
                    for m in self.hand.hear("r", e):  # pyright: ignore[reportArgumentType]
                        self.w.mac.say(m)

    def ready(self) -> None:
        self.run(500)
        self.w.say_name()
        self.run(2000)
        self.hand.press("a")
        self.run(3000)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def test_he_moves_while_an_arrow_is_held(desk: Desk) -> None:
    desk.ready()
    assert desk.pico.state is State.RUN and desk.pico.x == 0
    desk.hand.press("Up")
    desk.run(2000)
    assert desk.pico.speed == pytest.approx(AHEAD, rel=0.05)
    desk.hand.release("Up")
    desk.run(500)
    assert desk.pico.speed < 1
    desk.hand.press("Down")
    desk.run(2000)
    assert desk.pico.speed == pytest.approx(-BACK, rel=0.05)
    desk.hand.let_go()
    desk.run(500)
    assert desk.pico.speed < 1 and not desk.w.wrong


def test_left_is_his_left(desk: Desk) -> None:
    desk.ready()
    desk.hand.press("Left")
    desk.run(1500)
    assert desk.pico.heading > 0.3


def test_he_doesnt_move_until_somebody_says_that_he_may(desk: Desk) -> None:
    desk.run(500)
    desk.w.say_name()
    desk.hand.press("Up")
    desk.run(5000)
    assert desk.pico.x == 0
    assert "no adult has allowed it" in "\n".join(desk.hand.lines())


def test_space_stops_him_even_with_an_arrow_held(desk: Desk) -> None:
    desk.ready()
    desk.hand.press("Up")
    desk.run(2000)
    desk.hand.press("space")
    desk.run(500)
    assert desk.pico.speed < 1
    desk.hand.press("Up")
    desk.run(2000)
    assert desk.pico.speed < 1


def test_a_stop_is_shown_and_cleared(desk: Desk) -> None:
    desk.ready()
    desk.pico.set("bump_right", 1)
    desk.run(200)
    desk.pico.set("bump_right", 0)
    desk.run(2000)
    assert desk.hand.lines()[-1] == "STOPPED by bump right. C clears it"
    desk.hand.press("c")
    desk.run(2500)
    assert desk.w.got(Wheels)[-1].state == "parked"


def test_he_stays_awake_for_as_long_as_the_window_is_there(desk: Desk) -> None:
    desk.ready()
    desk.run(40_000)
    assert desk.w.body.attention.state.name == "AWAKE"


def test_nobody_has_to_say_his_name(desk: Desk) -> None:
    desk.run(1500)
    desk.hand.press("a")
    desk.hand.press("Up")
    desk.run(5000)
    assert desk.pico.speed > 50 and not desk.w.names


def test_after_a_minute_without_a_word_he_drives_on_but_doesnt_listen(
    desk: Desk,
) -> None:
    desk.ready()
    desk.hand.press("Left")  # round and round
    desk.w.microphones.speech = False
    desk.run(50_000)
    assert abs(desk.pico.heading) > 5
    desk.run(15_000)
    assert desk.pico.speed > 50 and "nobody speaking" in desk.hand.said
    assert Sign.EARS not in desk.w.visible


def test_an_adults_yes_doesnt_wait_for_a_robot_that_isnt_there(desk: Desk) -> None:
    desk.hand.press("a")
    desk.run(500)
    desk.w.say_name()
    desk.run(3000)
    assert "no adult" in "\n".join(desk.hand.lines())


def test_nothing_from_before_counts_on_another_connection(desk: Desk) -> None:
    desk.ready()
    desk.hand.press("Up")
    desk.hand.press("a")
    desk.hand.begin("He has gone.")
    assert desk.hand.wheels is None
    wishes = desk.hand.hear("r", desk.w.got(Wheels)[-1])
    assert (
        Allow(True) not in wishes and Drive(desk.w.got(Wheels)[-1].at, 0, 0) in wishes
    )
