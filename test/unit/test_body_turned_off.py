"""An adult turns him off on the page, and then goes to his switch. His head has to be
down by then, because without power it drops."""

from array import array

import pytest
from body_sim import World

from robin.body.attention import State
from robin.body.wire import (
    VOICE_RATE,
    Asleep,
    Move,
    Pose,
    Rest,
    Said,
    Sleep,
    Speak,
    SpeakEnd,
    Speaking,
    Three,
    Voice,
)

SOON = 5000  # ms at most, until his head is limp
LIMP = "limp", "limp", "limp"
FAR = -180.0, 180.0  # further than any joint goes. The board stops at its own limits
CORNERS: list[Three] = [(n, r, t) for n in FAR for r in FAR for t in FAR]


def torque(w: World) -> list[int]:
    return [int(w.head.get(f"{n}_torque")) for n in ("nod", "roll", "turn")]


def up(angle: Three = (-10, 0, 0)) -> World:
    """Awake, with his head held there, or as near to it as the board lets him."""
    w = World()
    w.wake()
    w.run(2500)
    w.mac.say(Move(angle, (60, 60, 60)))
    w.run(5000)
    assert torque(w) == [1, 1, 1]
    return w


def talk(w: World, ms: int) -> None:
    w.mac.say(Speak(1, None, False))
    for _ in range(ms // 20):
        w.mac.say(Voice(array("h", [5000] * (VOICE_RATE // 50)).tobytes()))
    w.mac.say(SpeakEnd())


@pytest.mark.parametrize("corner", CORNERS)
def test_his_head_is_soon_down_from_wherever_it_was(corner: Three) -> None:
    w = up(corner)
    before = w.got(Pose)[-1].angle
    assert max(abs(a) for a in before) > 15, "that isn't a corner"
    w.mac.say(Rest())
    w.run(SOON)
    assert torque(w) == [0, 0, 0]
    pose = w.got(Pose)[-1]
    assert pose.joints == LIMP, "the page can say that he may be switched off"
    assert pose.angle[:2] == pytest.approx((14, 0), abs=3), "where it balances"
    assert w.got(Asleep) and not w.wrong


def test_falling_asleep_as_usual_leaves_his_head_up() -> None:
    w = up()
    w.mac.say(Sleep())
    w.run(20_000)
    assert w.body.attention.state is State.ASLEEP
    assert torque(w) == [1, 1, 1]


def test_it_counts_while_hes_asleep_too_and_he_goes_on_resting() -> None:
    w = up()
    w.mac.say(Sleep())
    w.run(1000)
    w.mac.say(Rest())
    w.run(SOON)
    w.mac.say(Move((0, 0, 30), (60, 60, 60)))
    for _ in range(20):
        w.run(500)
        assert torque(w) == [0, 0, 0]


def test_he_says_his_goodbye_first() -> None:
    w = up()
    at = w.head.get("nod_degrees")
    talk(w, 2000)
    w.mac.say(Rest())
    while Said.ENDED not in [s.what for s in w.got(Speaking)]:
        assert torque(w) == [1, 1, 1]
        assert w.head.get("nod_degrees") == pytest.approx(at, abs=1), "still up"
        w.run(20)
    w.run(SOON)
    assert torque(w) == [0, 0, 0]


def test_a_call_wakes_him_as_before_and_then_his_head_stays_up() -> None:
    w = up()
    w.mac.say(Rest())
    w.run(SOON)
    w.say_name()
    w.run(4000)
    assert w.body.attention.state is State.AWAKE and torque(w) == [1, 1, 1]
    w.mac.say(Sleep())  # an ordinary one, after that
    w.run(SOON)
    assert torque(w) == [1, 1, 1]


def test_called_during_his_goodbye_he_keeps_his_head_up() -> None:
    w = up()
    at = w.head.get("nod_degrees")
    talk(w, 3000)
    w.mac.say(Rest())
    w.run(500)
    w.say_name()
    for _ in range(200):
        w.run(20)
        assert torque(w) == [1, 1, 1]
        assert w.head.get("nod_degrees") == pytest.approx(at, abs=1)
    assert w.body.attention.state is State.AWAKE


def test_without_the_mac_just_then_it_still_goes_down() -> None:
    w = up()
    w.mac.say(Rest())
    w.run(100)
    w.net.away = True
    for pipe in w.pipes:
        pipe.closed = "reset"
    w.run(SOON)
    assert torque(w) == [0, 0, 0]
