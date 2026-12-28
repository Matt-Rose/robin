"""The face and the neck in the whole program: what the Mac asks for, what people see,
and what the Mac is told."""

from itertools import pairwise

import pytest
from body_sim import World
from safety_sim import Robot

from robin.body.face import amber
from robin.body.neck import TRIES
from robin.body.wire import (
    Allow,
    Blinks,
    Eye,
    EyeLook,
    Eyes,
    Look,
    Move,
    Movement,
    Pose,
    Sleep,
    Stay,
    Trouble,
)
from robin.head_link import Rgb, Sign

RED: Rgb = (200, 0, 0)
NEVER = Blinks(every=0)
FAST = (60.0, 60.0, 60.0)


def troubles(w: World) -> int:
    """How many amber lights there are, with nothing else lit."""
    lit = [x for x in w.head.lights if any(x)]
    return len(lit) if all(map(amber, lit)) else 0


def test_a_look_from_the_mac_is_seen_when_his_eyes_open() -> None:
    w = World()
    w.wake()
    w.mac.say(Look(EyeLook(RED), EyeLook(RED), blinks=NEVER))
    w.run(500)
    assert w.head.right_eye == [(0, 0, 0)] * 8
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    assert w.head.right_eye == w.head.left_eye == [RED] * 8
    w.mac.say(Sleep())
    w.run(500)
    assert not any(map(any, w.head.lights))
    assert not w.wrong


def test_he_blinks_while_he_watches_and_nothing_is_wrong() -> None:
    w = World()
    w.wake()
    w.mac.say(Look(blinks=Blinks(every=1.2, vary=0)))
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    dark = 0
    for _ in range(4000):
        w.step()
        dark += not any(map(any, w.head.right_eye))
    assert dark >= 2 * 110
    assert not w.wrong


def test_the_mac_turns_his_head_and_hears_where_it_is() -> None:
    w = World()
    w.wake()
    w.mac.say(Move((0, 0, 50), FAST))
    w.run(5000)
    assert w.head.get("turn_degrees") == pytest.approx(50, abs=1)
    poses = w.got(Pose)
    assert poses[0].joints == ("limp",) * 3
    assert poses[-1].joints == ("holding",) * 3
    assert poses[-1].angle[2] == pytest.approx(50, abs=1)
    assert not any(p.trusted or p.moved for p in poses)
    before = len(poses)
    w.run(3000)
    assert len(w.got(Pose)) == before, "nothing new, so no news"


def test_each_pose_says_when_his_head_was_there() -> None:
    """So that a picture can be matched to it. He turns at up to 80 degrees a second."""
    w = World()
    w.wake()
    w.run(4000)
    w.mac.say(Move((0, 0, 50), FAST))
    was: list[tuple[float, float]] = []
    for _ in range(2000):
        w.step()
        was.append((w.clock(), w.head.get("turn_degrees")))
    turning = [p for p in w.got(Pose) if p.at >= was[0][0] and 5 < p.angle[2] < 45]
    assert len(turning) >= 2
    for p in turning:
        there = min(was, key=lambda x: abs(x[1] - p.angle[2]))[0]
        assert p.at - 0.05 < there <= p.at + 0.001


def test_a_pose_thats_told_late_still_says_when_it_was() -> None:
    w = World()
    w.wake()
    w.run(4000)
    w.mac.say(Move((0, 0, 50), FAST))
    before = len(w.got(Pose))
    while len(w.got(Pose)) == before:
        w.step()
    w.run(120)  # the next one has to wait, and meanwhile the head falls silent
    w.head.set("cut_to_pi", 1)
    silent = w.clock()
    w.run(500)
    last = w.got(Pose)[-1]
    assert len(w.got(Pose)) == before + 2 and silent - 0.05 < last.at <= silent


def test_the_mac_hears_that_someone_moved_his_head_and_when_he_obeys_again() -> None:
    w = World()
    w.wake()
    w.run(4000)
    w.head.set("turn_hand", 900)
    w.run(500)
    w.head.set("turn_hand", 0)
    w.run(200)
    assert w.got(Pose)[-1].moved
    left = w.head.get("turn_degrees")
    assert left > 20
    w.mac.say(Move((0, 0, 0), FAST))
    w.run(5000)
    assert not w.got(Pose)[-1].moved
    assert w.head.get("turn_degrees") == pytest.approx(left, abs=1)
    changes = [a.moved != b.moved for a, b in pairwise(w.got(Pose))]
    assert sum(changes) == 2


def test_the_mac_hears_of_a_joint_that_wont_come_back() -> None:
    w = World()
    w.wake()
    w.run(4000)
    w.head.set("roll_deaf", 1)
    w.run(int(1000 * (sum(TRIES) + 5)))
    w.mac.say(Sleep())
    w.run(500)
    w.say_name()
    w.run(3000)  # another try is coming, but nothing is mended yet
    [joint] = w.got(Trouble)[-1].seen
    assert (joint.side, joint.there, joint.times) == ("tilt", True, 1)
    w.head.set("roll_deaf", 0)
    w.run(12_000)
    assert not w.got(Trouble)[-1].seen[0].there
    assert w.got(Pose)[-1].joints == ("holding",) * 3


@pytest.mark.parametrize("sign", [1, -1])
def test_no_number_that_the_mac_can_send_stops_the_program(sign: int) -> None:
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.LEFT))
    big, long = sign * 1.7e308, sign * 10**400
    three, six = (big, big, big), (long, long, long)
    eye = EyeLook(six, big, big, big, big, big, big)
    blinks = Blinks(big, big, big)
    look = Look(eye, eye, Movement.SHIMMERING, big, big, blinks, (six,) * 6, (big, big))  # pyright: ignore[reportArgumentType]
    for m in (Move(three, three), look, Look(), Stay(big), look):
        w.mac.say(m)
        w.run(1000)
    assert not w.wrong


def test_the_judge_knows_a_blink_from_a_light_that_failed() -> None:
    """The simulated world's own judge, which every other test relies on."""

    def dark() -> World:
        w = World()
        w.wake()
        w.mac.say(Look(blinks=Blinks(every=1.5, vary=0)))
        w.mac.say(Eyes(Eye.RIGHT))
        w.run(500)
        while any(map(any, w.head.right_eye)):
            w.step()
        w.need(Sign.EYES, "left in the dark")
        return w

    blink = dark()
    blink.run(300)
    assert not blink.wrong
    failed = dark()
    failed.head.set("board_dead")
    failed.run(300)
    assert "left in the dark" in failed.wrong
    cut = World()
    cut.wake()
    cut.mac.say(Look(blinks=NEVER))
    cut.mac.say(Eyes(Eye.RIGHT))
    cut.run(500)
    cut.stuck = True
    while any(map(any, cut.head.right_eye)):
        cut.step()
    cut.need(Sign.EYES, "left after the light")
    assert "left after the light" in cut.wrong


# ---- what he shows by himself ----


def test_losing_the_mac_in_a_conversation_shows_for_a_while() -> None:
    w = World()
    w.wake()
    w.net.stalled = w.net.away = True
    w.run(2000)
    assert troubles(w) == 6
    w.run(7000)
    assert troubles(w) == 6
    w.run(3000)
    assert not any(map(any, w.head.lights))
    assert not w.wrong


def test_so_does_losing_it_while_he_drives_and_nobody_has_called_him() -> None:
    w = World(pico=Robot(battery_mv=13_200))
    w.run(1500)
    w.mac.say(Allow(True))
    w.mac.going = 200, 0
    w.run(200)
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(4000)
    assert w.body.attention.out and not w.names
    w.net.stalled = w.net.away = True
    w.run(3000)
    assert troubles(w) == 6
    w.run(10_000)
    assert not any(map(any, w.head.lights))
    assert not w.wrong


def test_it_stops_as_soon_as_the_mac_is_back() -> None:
    w = World()
    w.wake()
    w.net.stalled = w.net.away = True
    w.run(2000)
    assert troubles(w) == 6
    w.net.stalled = w.net.away = False
    w.run(3000)
    assert not any(map(any, w.head.lights))


def test_losing_the_mac_while_he_sleeps_shows_nothing_until_hes_called() -> None:
    w = World()
    w.run(500)
    w.net.stalled = w.net.away = True
    w.run(4000)
    assert not any(map(any, w.head.lights))
    w.say_name()
    w.run(600)
    assert troubles(w) == 6
    w.run(10_500)
    assert not any(map(any, w.head.lights))


def test_without_microphones_he_shows_two_still_lights() -> None:
    w = World()
    w.wake()
    w.microphones.here = False
    w.run(500)
    assert troubles(w) == 2
    before = w.head.lights
    w.run(12_000)
    assert w.head.lights == before
    w.microphones.here = True
    w.run(300)
    assert not any(map(any, w.head.lights))


def test_looks_and_moves_never_put_a_light_on_by_themselves() -> None:
    w = World()
    w.run(500)
    w.mac.say(Look(mouth=(RED, RED, RED, RED, RED, RED)))
    w.mac.say(Move((0, 0, 50), FAST))
    for _ in range(300):
        w.run(10)
        assert w.visible == Sign(0) and not any(map(any, w.head.lights))
    assert w.head.get("turn_torque") == 0
