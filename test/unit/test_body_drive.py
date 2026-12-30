"""The Pi's half of driving: main.py's permission, and drive.py, which has the port. The
safety controller is the real one, on a made-up floor."""

import math
import tempfile
import termios
from collections.abc import Callable, Generator
from dataclasses import replace
from pathlib import Path

import pytest
from body_sim import World
from listener_sim import made
from room import Room, Wall
from safety_sim import Robot, cfg

import robin.body.drive as drive
from robin.body.drive import IDLE, Driver, find
from robin.body.gate import Picture
from robin.body.reins import MOST, WHEN, Reins, Socket, orders, tell
from robin.body.shape import GYRO, LIDAR, MM, TRACK, number
from robin.body.symptoms import SAFETY, Found, Safety
from robin.body.wire import (
    Allow,
    Arm,
    Asleep,
    Claude,
    Clear,
    Drive,
    Eye,
    Eyes,
    Health,
    Permit,
    Pose,
    Sleep,
    Sound,
    Stay,
    Still,
    Trouble,
    Wheels,
    Woken,
)
from robin.head_link import Sign
from robin.safety_link import Hazard, State, decode, encode

GOOD = 13_200  # mV


def willing(allowed: float = True, eyes: float = True, **knobs: float) -> World:
    """Awake, with nothing against his driving."""
    w = World(pico=Robot(**{"battery_mv": GOOD} | knobs))
    w.wake()
    if allowed:
        w.mac.say(Allow(True))
    if eyes:
        w.mac.say(Eyes(Eye.RIGHT))
    w.run(1500)
    return w


def moving(speed: float = 200, turn: float = 0, **knobs: float) -> World:
    w = willing(**knobs)
    w.mac.going = speed, turn
    w.run(4000)
    assert pico(w).speed > 50
    return w


def pico(w: World) -> Robot:
    assert w.pico
    return w.pico


def last(w: World) -> Wheels:
    return w.got(Wheels)[-1]


def stops(w: World) -> int:
    """In how many ms his wheels stand still."""
    start = w.ms
    while pico(w).speed > 1:
        w.run(10)
        assert w.ms < start + 3000, "he goes on"
    return w.ms - start


# ---- moving ----


def test_he_drives_and_says_how_far() -> None:
    w = moving(200)
    before, x = last(w), pico(w).x
    w.run(2000)
    after = last(w)
    assert after.state == "run" and after.waits == "" and after.stop == 0
    assert pico(w).speed == pytest.approx(200, rel=0.05)
    assert after.speed == pytest.approx((200, 200), rel=0.05)
    for a, b in zip(after.odometer, before.odometer, strict=True):
        assert a - b == pytest.approx(pico(w).x - x, rel=0.05)
    assert after.at == pytest.approx(w.clock(), abs=0.1)
    assert not w.wrong


@pytest.mark.parametrize("turn", [0.5, -0.5])
def test_he_turns_the_way_and_as_fast_as_hes_asked(turn: float) -> None:
    w = willing()
    w.mac.going = 0, turn
    w.run(4000)
    before = pico(w).heading
    w.run(1000)
    assert pico(w).heading - before == pytest.approx(turn, rel=0.05)
    assert abs(pico(w).x) < 30


def test_he_backs() -> None:
    w = moving(-80)
    assert pico(w).x < -50


def test_the_safety_controller_still_clips_what_hes_asked() -> None:
    w = moving(1e300)
    assert pico(w).speed <= cfg("v_forward") + 5
    assert "speed" in last(w).limits


def test_the_numbers_of_his_shape_are_the_safety_controllers() -> None:
    assert TRACK == 407 and 32768 * MM == pytest.approx(316.4, abs=0.1)
    assert LIDAR == (-92, 0, 186) and GYRO == (-41, 0, 123)
    with pytest.raises(ValueError):
        number("nothing")


# ---- whatever goes quiet, he stops ----


def quiet(w: World) -> None:
    w.mac.going = None


def stalled(w: World) -> None:
    w.net.stalled = True


def away(w: World) -> None:
    w.net.away = w.net.stalled = True


def main_dies(w: World) -> None:
    w.stuck = True


def driver_dies(w: World) -> None:
    w.driver_stuck = True


def unplugged(w: World) -> None:
    w.pico_unplugged = True


def eyes_shut(w: World) -> None:
    w.mac.say(Eyes(None))


def told_to_sleep(w: World) -> None:
    w.mac.say(Sleep())


def not_allowed(w: World) -> None:
    w.mac.say(Allow(False))


def head_lost(w: World) -> None:
    w.unplugged = True


@pytest.mark.parametrize(
    "what",
    [
        *(quiet, stalled, away, main_dies, driver_dies, unplugged),
        *(eyes_shut, told_to_sleep, not_allowed),
    ],
)
@pytest.mark.parametrize("speed", [250, 80, -100])
def test_he_stops_within_half_a_second(
    what: Callable[[World], None], speed: float
) -> None:
    w = moving(speed)
    what(w)
    assert stops(w) <= 500
    w.run(3000)
    assert pico(w).speed < 1


def test_he_stops_when_people_cant_see_that_hes_on() -> None:
    """His head has gone. It takes 0.3 s to be sure of that."""
    w = moving()
    head_lost(w)
    assert stops(w) <= 800
    w.run(3000)
    assert last(w).waits and pico(w).speed < 1


def test_he_stops_when_his_battery_reads_low() -> None:
    w = moving()
    pico(w).set("battery_mv", 12_300)
    w.run(15_000)  # it's smoothed, by the safety controller
    assert pico(w).speed < 1 and last(w).waits == "his battery"
    assert pico(w).state is State.PARKED


def test_requests_that_arrive_late_and_all_together_dont_move_him() -> None:
    w = moving()
    w.net.stalled = True
    for _ in range(20):
        w.run(50)
        w.mac.drive()
    was = pico(w).x
    w.mac.going = None
    w.net.stalled = False
    w.run(1000)
    assert abs(pico(w).x - was) < 1


def test_one_that_claims_to_be_from_later_doesnt_move_him() -> None:
    w = willing()
    for _ in range(100):
        w.mac.say(Drive(w.clock() + 5, 200, 0))
        w.run(50)
    assert abs(pico(w).x) < 1


@pytest.mark.parametrize("what", [quiet, stalled])
def test_a_new_request_moves_him_again(what: Callable[[World], None]) -> None:
    w = moving()
    what(w)
    w.run(700)
    assert pico(w).speed < 1 and pico(w).state is State.RUN  # with power still
    w.net.stalled, w.mac.going = False, (200, 0)
    w.run(1000)
    assert pico(w).speed > 100


@pytest.mark.parametrize("which", ["main", "driver"])
def test_either_program_starts_afresh_and_hes_asked_again(which: str) -> None:
    w = moving()
    w.mac.going = None
    if which == "main":
        w.start()
    else:
        w.driver_stuck = True
        w.run(300)
        w.driver_stuck = False
        w.start_driver()
    w.run(5000)
    x = pico(w).x
    w.run(3000)
    assert pico(w).x == x
    if which == "main":
        assert last(w).waits  # nobody has woken him, or allowed it again
        return
    s = last(w)
    assert s.because == ("link lost",) and not s.needs
    w.mac.say(Clear(w.mac.seen, s.stop))
    w.run(2500)
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).speed > 100


# ---- when he may ----


def test_nothing_moves_him_until_an_adult_allows_it() -> None:
    w = willing(allowed=False)
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).x == 0 and pico(w).state is State.PARKED
    assert last(w).waits == "no adult has allowed it"
    w.mac.say(Allow(True))
    w.run(3000)
    assert pico(w).speed > 100


def test_nor_with_dark_eyes_nor_asleep() -> None:
    w = willing(eyes=False)
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).x == 0 and last(w).waits == "his eyes are dark"
    w.mac.going = None
    w.mac.say(Sleep())
    w.mac.say(Arm(w.mac.seen))
    w.run(2000)
    assert last(w).waits == "he's asleep"
    assert pico(w).x == 0 and pico(w).state is State.PARKED


def test_nor_on_a_low_battery() -> None:
    w = willing(battery_mv=12_300)
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).x == 0 and last(w).waits == "his battery"


def test_nor_while_an_update_goes_in() -> None:
    """He's asleep then in any case. This is what the Mac is told."""
    w = World(pico=Robot(battery_mv=GOOD))
    w.mac.updates = type(w.mac.updates)((), True, "")
    w.job.offer()
    w.run(6000)
    assert w.job.began and last(w).waits == "an update is going in"


def test_he_may_be_armed_ahead_and_parks_by_himself() -> None:
    w = willing()
    w.mac.say(Arm(w.mac.seen))
    w.run(2000)
    assert pico(w).state is State.RUN and pico(w).x == 0
    w.mac.going = 0, 0  # which doesn't keep it on
    w.run(round(1000 * IDLE))
    assert pico(w).state is State.PARKED
    w.run(3000)
    assert pico(w).state is State.PARKED


def test_driving_keeps_his_motors_on() -> None:
    w = moving(60)
    w.run(round(1000 * IDLE) + 3000)
    assert pico(w).state is State.RUN


def test_without_permission_his_motors_lose_their_power() -> None:
    w = moving()
    w.mac.say(Allow(False))
    w.run(700)
    assert pico(w).state is State.RUN  # it may have been only a hiccup
    w.run(1000)
    assert pico(w).state is State.PARKED


# ---- after a stop ----


def test_a_bump_has_to_be_cleared_by_its_number() -> None:
    w = moving()
    pico(w).set("bump_left", 1)
    w.run(200)
    pico(w).set("bump_left", 0)
    w.run(3000)  # and all this time he's asked to go on
    s, x = last(w), pico(w).x
    assert s.state == "stopped" and s.because == ("bump left",) and s.stop
    w.mac.say(Clear(w.mac.seen, s.stop + 1))
    w.run(3000)
    assert last(w).stop == s.stop
    w.mac.going = None
    w.mac.say(Clear(w.mac.seen, s.stop))
    w.run(3000)
    assert last(w).state == "parked" and pico(w).x == x
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).speed > 100


def test_the_mac_hears_that_he_pushed_on_something_and_its_no_fault_of_his() -> None:
    w = willing()
    pico(w).room = Room(it=[Wall(-300, -900, -300, 900)])  # behind his tail
    w.mac.going = -100, 0
    w.run(6000)
    w.mac.going = None
    s = last(w)
    assert s.state == "stopped" and s.because == ("pushing",) and not s.needs
    w.run(12_000)  # until he says what's wrong with him
    assert not w.got(Trouble)[-1].seen
    w.mac.say(Clear(w.mac.seen, s.stop))
    w.run(2500)
    assert last(w).state == "parked"
    w.mac.going = 200, 0  # the other way
    w.run(4000)
    assert pico(w).speed > 100


def test_the_button_has_to_be_let_go_first() -> None:
    w = moving()
    w.mac.going = None
    pico(w).set("button", 1)
    w.run(2000)
    s = last(w)
    assert s.needs == "this has to go first: stop button"
    w.mac.say(Clear(w.mac.seen, s.stop))
    w.run(1000)
    pico(w).set("button", 0)
    w.run(4000)  # what was asked for meanwhile has been forgotten
    s = last(w)
    assert s.state == "stopped" and not s.needs
    w.mac.say(Clear(w.mac.seen, s.stop))
    w.run(2500)
    assert last(w).state == "parked"


def test_an_old_clear_does_nothing() -> None:
    w = moving()
    w.mac.going = None
    pico(w).set("bump_left", 1)
    w.run(200)
    pico(w).set("bump_left", 0)
    w.run(2000)
    w.mac.say(Clear(w.mac.seen - 2, last(w).stop))
    w.run(2500)
    assert last(w).state == "stopped"


def test_a_locked_relay_is_told_in_plain_words() -> None:
    w = moving(relay_hold=15)
    w.mac.going = None
    for _ in range(4):
        pico(w).set("bump_left", 1)
        w.run(100)
        pico(w).set("bump_left", 0)
        w.run(3000)
        w.mac.say(Clear(w.mac.seen, last(w).stop))
        w.run(2500)
        w.mac.say(Arm(w.mac.seen))
        w.run(2500)
    assert Hazard.RELAY_LOCKED in pico(w).causes | pico(w).hazards
    assert last(w).needs == "only switching him off and on clears this"


# ---- what the Mac hears ----


def test_the_mac_hears_20_times_a_second_or_twice() -> None:
    w = willing()
    w.mac.heard.clear()
    w.run(5000)
    assert len(w.got(Wheels)) == 10
    w.mac.going = 200, 0
    w.run(3000)
    w.mac.heard.clear()
    w.run(5000)
    assert 80 <= len(w.got(Wheels)) <= 101


def test_a_stop_is_told_at_once() -> None:
    w = moving()
    w.mac.heard.clear()
    pico(w).set("button", 1)
    w.run(100)
    assert last(w).because == ("stop button",)


def test_a_body_without_a_safety_controller_has_no_wheels() -> None:
    w = World()
    w.wake()
    w.mac.say(Drive(w.clock(), 200, 0))
    w.run(1000)
    assert not w.got(Wheels) and not w.wrong


def test_the_lights_on_his_back_for_wifi_the_mac_and_claude() -> None:
    w = willing()
    assert pico(w).lights()[5:] == ["green", "green", "off"]
    w.mac.say(Claude(Health.TROUBLE))
    w.run(500)
    assert pico(w).lights()[7] == "amber"
    w.start_driver()  # which has forgotten it
    w.run(500)
    assert pico(w).lights()[7] == "amber"
    w.net.away = w.net.stalled = True
    w.run(5000)
    assert pico(w).lights()[5:7] == ["green", "red"]


# ---- the program that has the port ----


def test_with_one_program_dead_the_other_says_which_part() -> None:
    w = World(pico=Robot(battery_mv=GOOD))
    w.driver_stuck = True
    w.run(17_000)
    seen = {(s.part, s.what) for s in w.got(Trouble)[-1].seen if s.there}
    assert seen == {("driving program", "no answer")}


class Alone:
    """drive.py's decisions and the safety controller, without the main program, which
    passes on both a request and a permit, and so would hide what each one does."""

    def __init__(self) -> None:
        self.now = 10.0
        self.robot = Robot(battery_mv=GOOD)
        self.robot.step(2000)  # its sensors have to start
        self.driver = Driver(lambda: self.now)
        self.permit = self.going = True
        self.until = math.inf  # what the permits say
        self.enabled = False

    def run(self, ms: int) -> None:
        for _ in range(0, ms, 20):
            self.robot.step(20)
            self.now += 0.02
            self.driver.feed(self.robot.read())
            if self.permit:
                self.driver.hear(Permit(self.until, Health.OK, Health.OK, None))
            if self.going:
                self.driver.hear(Drive(self.now, 200, 0))
            order = self.driver.order()
            self.enabled = _enabled(order)
            self.robot.feed(order)


def test_a_permit_never_lasts_longer_than_it_may() -> None:
    a = Alone()
    a.run(4000)
    assert a.robot.speed > 150
    a.permit = False  # though the last one said "for ever", and the Mac still asks
    a.run(500)
    assert a.robot.speed < 1
    x = a.robot.x
    a.run(1000)
    assert abs(a.robot.x - x) < 1  # nor does he creep back
    assert a.robot.state is State.PARKED


@pytest.mark.parametrize("which", ["main", "driver"])
def test_a_status_that_he_has_never_heard_of_stops_neither_program(which: str) -> None:
    """From a safety controller whose program is newer than the Pi's."""
    w = willing()
    known = bytes(w.from_pico) or pico(w).read()
    while not (d := [x for p in known.split(b"\0") if p and (x := decode(p))]):
        w.run(10)
        known = bytes(w.from_pico)
    strange = bytearray(next(x for x in d if x[0] == 2))
    strange[8] = 99  # its state
    packet = encode(bytes(strange))
    if which == "main":
        w.news.append(WHEN.pack(w.clock(), len(packet)) + packet)
    else:
        w.from_pico[:0] = packet
    w.run(3000)
    w.mac.going = 200, 0
    w.run(4000)
    assert pico(w).speed > 50, "it heard the next ones"


def test_without_the_folder_for_their_sockets_the_main_program_goes_on() -> None:
    def find() -> Reins:
        raise FileNotFoundError("/run/robin")

    now = 100.0
    safety, found = Safety(find, lambda: now), Found()
    now += 5
    safety.look(found)
    assert found.there == {(SAFETY, "", "no answer")}


def test_a_new_port_has_to_speak_first() -> None:
    a = Alone()
    a.run(1000)
    assert a.enabled
    a.driver.lost()
    assert not _enabled(a.driver.order())


def test_a_clear_is_only_for_the_stop_that_was_seen() -> None:
    """A Pico that restarts counts its stops from 1 again."""
    a = Alone()
    a.robot.set("bump_left", 1)
    a.run(200)
    a.robot.set("bump_left", 0)
    a.run(200)
    s = a.driver.pico.status
    assert s and s.stop_id == 1 and not s.blocking
    seen = a.now
    again = replace(s, boot=s.boot + 1)
    a.driver.hear(Clear(seen, 1))
    assert _acknowledged(a.driver.order()) == 1
    a.driver.pico.status = again
    a.driver.feed(b"")
    assert _acknowledged(a.driver.order()) == 0
    a.now += 0.1
    a.driver.hear(Clear(seen - 0.01, 1))  # sent before the Mac could know
    assert _acknowledged(a.driver.order()) == 0
    a.driver.hear(Clear(a.now, 1))
    assert _acknowledged(a.driver.order()) == 1
    a.driver.lost()
    a.driver.pico.status = again
    assert _acknowledged(a.driver.order()) == 0


def test_what_hes_asked_without_a_permit_doesnt_count_later() -> None:
    a = Alone()
    a.going = False
    a.run(200)
    a.permit = False
    a.run(400)
    a.driver.hear(Arm(a.now))
    a.permit = True
    a.run(200)
    assert not a.enabled


def _acknowledged(order: bytes) -> int:
    payload = decode(order[:-1])
    assert payload
    return payload[5]


def _enabled(order: bytes) -> bool:
    payload = decode(order[:-1])
    assert payload
    return bool(payload[4] & 1)


def test_a_port_that_goes_just_as_its_opened_is_only_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def pulled(*_: object, **__: object) -> None:
        raise termios.error(5, "Input/output error")

    monkeypatch.setattr(drive.serial, "Serial", pulled)
    with pytest.raises(OSError, match="Input/output"):
        find("/dev/ttyACM0")


# ---- the sockets, for real ----


@pytest.fixture
def folder() -> Generator[Path]:
    """A socket's path has to be short, and pytest's own aren't."""
    with tempfile.TemporaryDirectory(dir="/tmp") as d:
        yield Path(d)


def test_the_two_programs_talk_and_either_may_come_back(folder: Path) -> None:
    now = 5.0
    a, b = folder / "a", folder / "b"
    r = Robot(battery_mv=GOOD)
    r.step(400)
    said = r.read()
    assert len(said) > MOST
    driver = Socket(a, b)
    tell(driver, now, said)  # nobody is there yet
    reins = Reins(Socket(b, a), lambda: now)
    tell(driver, now, said)
    now = 6.0
    assert reins.poll() and reins.at == 5.0 and reins.alive == 6.0
    reins.say(Arm(1))
    assert orders(driver) == [Arm(1)]
    driver.close()
    driver = Socket(a, b)  # over what the last one left behind
    driver.send(b"")  # what's no message at all is passed over
    reins.say(Stay(1))  # pyright: ignore[reportArgumentType]
    assert orders(driver) == [Stay(1)]
    Socket(b, a).send(b"nonsense, and too long to be only a part")
    assert orders(driver) == []


def test_a_hiccup_costs_him_a_little_speed_and_no_more() -> None:
    w = moving(250)
    w.net.stalled = True
    w.run(200)
    w.net.stalled = False
    slowest = pico(w).speed
    for _ in range(40):
        w.run(10)
        slowest = min(slowest, pico(w).speed)
    assert 70 < slowest < 245
    w.run(500)
    assert pico(w).speed > 240


def test_held_up_itself_the_driving_program_brakes_hard() -> None:
    """For just less than the safety controller waits, and with nothing fresh."""
    w = moving(250)
    quiet(w)
    w.run(100)
    w.driver_stuck = True
    w.run(165)
    w.driver_stuck = False
    assert stops(w) <= 220
    w.run(300)
    assert pico(w).state is State.PARKED


def test_held_up_with_a_fresh_request_he_goes_on() -> None:
    w = moving(250)
    w.driver_stuck = True
    w.run(100)
    w.driver_stuck = False
    w.run(500)
    assert pico(w).speed > 200


def test_in_a_curve_he_slows_without_leaving_it() -> None:
    w = moving(150, 0.3)
    quiet(w)
    while pico(w).speed > 60:
        w.run(10)
        left, right = pico(w).wheels
        assert 1.6 < right / left < 3.6  # 2.4 is what he was asked


# ---- out, though nobody has talked to him ----


def out(w: World | None = None, eyes: bool = True) -> World:
    """He drives, and nobody has said his name."""
    w = w or World(pico=Robot(battery_mv=GOOD))
    w.run(1500)
    w.mac.say(Allow(True))
    w.mac.going = 200, 0
    w.run(200)
    if eyes:
        w.mac.say(Eyes(Eye.RIGHT))
    w.run(4000)
    return w


def test_he_may_set_off_by_himself_and_look_where_he_goes_but_not_listen() -> None:
    w = out()
    assert not w.names and pico(w).speed > 100
    w.mac.say(Still(Eye.LEFT))
    w.run(3000)
    assert Sign.EARS not in w.visible
    assert not w.got(Woken) and not w.got(Sound)
    assert {p.eye for p in w.got(Picture)} == {Eye.RIGHT, Eye.LEFT}
    assert not w.wrong


def test_his_eyes_are_lit_before_he_moves() -> None:
    w = out(eyes=False)
    assert pico(w).x == 0 and last(w).waits == "his eyes are dark"
    w.mac.say(Eyes(Eye.RIGHT))
    while pico(w).speed < 1:
        w.step()
        assert w.ms < 15_000
    assert Sign.EYES in w.visible and not w.wrong


def test_he_goes_on_when_nobody_has_spoken_for_a_minute() -> None:
    w = willing()
    w.mac.going = 0, 1
    w.microphones.speech = False
    w.run(64_000)
    assert w.body.attention.state.name == "ASLEEP" and Sign.EARS not in w.visible
    assert w.got(Asleep)[-1].why == "nobody speaking"
    assert pico(w).speed > 100 and not w.wrong
    pictures, sound = len(w.got(Picture)), len(w.got(Sound))
    w.run(2000)
    assert len(w.got(Picture)) > pictures + 10 and len(w.got(Sound)) == sound


def test_where_he_stands_he_closes_his_eyes_whatever_the_mac_says() -> None:
    w = out()
    w.mac.going = 0, 0
    for _ in range(19):
        w.run(1000)
        w.mac.say(Arm(w.mac.seen))
        w.mac.say(Eyes(Eye.RIGHT))
        w.mac.say(Stay(30))
    assert Sign.EYES in w.visible
    w.run(3000)
    assert Sign.EYES not in w.visible and last(w).waits == "he's asleep"
    pictures = len(w.got(Picture))
    for _ in range(5):
        w.mac.say(Arm(w.mac.seen))
        w.mac.say(Eyes(Eye.RIGHT))
        w.run(1000)
    assert len(w.got(Picture)) == pictures and Sign.EYES not in w.visible


@pytest.mark.parametrize("how", ["cut_to_board", "cut_to_pi", "unplugged"])
def test_a_head_that_comes_back_doesnt_send_him_on(how: str) -> None:
    w = out()

    def cut(on: bool) -> None:
        if how == "unplugged":
            w.unplugged = on
        else:
            w.head.set(how, on)

    cut(True)
    assert stops(w) <= 800
    w.run(1500)
    w.mac.going = None  # or it's a new request, and he may
    w.run(500)
    cut(False)
    x = pico(w).x
    w.run(3000)
    assert not w.body.attention.out and Sign.EYES not in w.visible
    assert pico(w).x == x and not w.wrong


@pytest.mark.parametrize("why", ["a no", "sleep", "battery", "the mac", "the head"])
def test_what_ends_it_closes_his_eyes(why: str) -> None:
    w = out()
    match why:
        case "a no":
            w.mac.say(Allow(False))
        case "sleep":
            w.mac.going = None
            w.mac.say(Sleep())
        case "battery":
            pico(w).set("battery_mv", 12_300)
            w.run(14_000)
        case "the mac":
            w.mac.away = True
            w.run(1500)
        case _:
            w.unplugged = True
            w.run(1000)
            w.unplugged = False
    assert stops(w) <= 800
    w.run(1500)
    assert Sign.EYES not in w.visible and not w.wrong


def test_after_a_stop_he_doesnt_go_out_until_its_cleared() -> None:
    """Or his eyes could stay open for as long as the Mac asks in vain."""
    w = out()
    pico(w).set("bump_left", 1)
    w.run(500)
    pico(w).set("bump_left", 0)
    w.run(18_000)
    assert Sign.EYES in w.visible, "so that whoever decides can see"
    w.run(4000)
    assert Sign.EYES not in w.visible
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(2000)
    assert last(w).waits == "he's asleep"
    w.mac.say(Clear(w.mac.seen, last(w).stop))
    w.run(500)
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    assert Sign.EYES in w.visible


def test_an_old_request_doesnt_open_his_eyes() -> None:
    w = World(pico=Robot(battery_mv=GOOD))
    w.run(1500)
    w.mac.say(Allow(True))
    for at in (w.clock() - 1, w.clock() + 5):
        w.mac.say(Drive(at, 200, 0))
        w.mac.say(Eyes(Eye.RIGHT))
        w.run(300)
        assert Sign.EYES not in w.visible


def test_his_name_opens_his_ears_while_hes_out() -> None:
    w = out()
    w.say_name()
    w.run(1500)
    assert w.got(Woken) and w.got(Sound) and Sign.EARS in w.visible
    assert pico(w).speed > 100 and not w.wrong


def test_what_was_said_before_his_name_stays_here_though_he_was_out_then() -> None:
    """Being out is enough for a picture from that moment, but not for a sound."""
    w = out()
    w.say_name()
    w.run(700)
    before = w.names[0] - 0.5
    w.body.gate.offer(Sound(made(before, 640), before))
    w.body.gate.flush()
    w.run(500)
    assert w.got(Sound) and min(s.taken for s in w.got(Sound)) >= w.names[0]
    assert not w.wrong


def test_he_holds_his_head_up_while_hes_out() -> None:
    w = out()
    assert w.got(Pose)[-1].joints == ("holding",) * 3


def test_no_update_begins_while_hes_out() -> None:
    w = out()
    w.mac.updates = type(w.mac.updates)((), True, "")
    w.job.offer()
    w.run(3000)
    assert not w.job.began and pico(w).speed > 100
    w.mac.say(Eyes(None))  # he's still out, for a while
    w.run(5000)
    assert w.body.attention.out and not w.job.began
