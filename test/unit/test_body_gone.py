"""When something goes away: each row of the table in body/README.md that needs no real
device. Afterwards he is asleep until he's called, and works again."""

import pytest
from body_sim import World

from robin.body.attention import State
from robin.body.gate import Picture
from robin.body.main import run
from robin.body.wire import (
    VIDEO,
    Asleep,
    Eye,
    Eyes,
    NoStill,
    Sound,
    Still,
    Trouble,
)
from robin.head_link import Sign


def asleep(w: World) -> bool:
    return w.body.attention.state is State.ASLEEP


def works(w: World) -> None:
    """He's asleep and dark, stays so, and wakes when he's called."""
    before = w.left.copy()
    w.run(1500)
    assert asleep(w) and w.visible == Sign(0) and w.left == before
    w.say_name()
    w.run(700)
    assert w.body.attention.state is State.AWAKE
    assert w.left != before
    assert not w.wrong


@pytest.mark.parametrize("how", ["stalled", "away", "mac"])
def test_the_mac_or_the_wifi(how: str) -> None:
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    target = w.mac if how == "mac" else w.net
    setattr(target, "away" if how == "mac" else how, True)
    if how == "away":
        for pipe in w.pipes:
            pipe.closed = "reset"
    w.run(1700)
    assert asleep(w) and not w.body.gate.connected
    assert w.visible == Sign(0)
    assert w.cameras.watching is None
    w.say_name()  # nobody to talk to
    w.run(1000)
    assert asleep(w) and w.visible == Sign(0)
    setattr(target, "away" if how == "mac" else how, False)
    w.run(5000)  # it calls again by itself
    assert w.body.gate.connected
    works(w)


def test_it_calls_again_after_half_a_second_and_then_every_two() -> None:
    w = World()
    w.run(500)
    w.net.away = True
    for pipe in w.pipes:
        pipe.closed = "reset"
    calls: list[int] = []
    known = list(w.pipes)
    start = w.ms
    for _ in range(16_000):
        w.step()
        if w.pipes and w.pipes[-1] not in known:
            calls.append(w.ms - start)
            known += w.pipes
            for pipe in w.pipes:
                pipe.closed = "refused"
    gaps = [b - a for a, b in zip([0, *calls], calls, strict=False)]
    assert 500 <= gaps[0] <= 530
    assert len(gaps) > 5 and all(2000 <= g <= 2030 for g in gaps[1:])


def test_a_mac_that_refuses_is_asked_again_and_the_reason_is_kept() -> None:
    w = World()
    w.mac.refuse = "too old"
    w.run(500)
    assert not w.body.gate.connected
    assert w.body.gate.trouble == "refused: too old"
    w.mac.refuse = ""
    w.run(2100)
    works(w)


@pytest.mark.parametrize("how", ["cut_to_board", "cut_to_pi", "unplugged"])
def test_the_head(how: str) -> None:
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.LEFT))
    w.run(500)

    def fault(on: bool) -> None:
        if how == "unplugged":
            w.unplugged = on
        else:
            w.head.set(how, on)

    fault(True)
    w.run(350)
    before = w.left.copy()
    w.run(1500)
    assert w.left == before
    assert asleep(w)
    assert w.got(Trouble) == [Trouble("head", "no answer")]
    fault(False)
    w.run(1000)
    assert w.got(Trouble)[1:] == [Trouble("head", "")]
    works(w)


def test_a_camera_and_the_rest_carries_on() -> None:
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    w.cameras.gone = {Eye.RIGHT}
    w.run(300)
    assert Sign.EYES not in w.visible
    assert w.got(Trouble) == [Trouble("right eye", "gone")]
    pictures, sound = w.left[VIDEO], len(w.got(Sound))
    w.mac.say(Still(Eye.RIGHT))
    w.run(500)
    assert w.got(NoStill) == [NoStill("right", "that camera has gone")]
    assert w.left[VIDEO] == pictures
    assert len(w.got(Sound)) > sound + 20
    w.cameras.gone = set()
    w.run(100)
    assert w.got(Trouble)[-1] == Trouble("right eye", "")
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    assert w.left[VIDEO] > pictures
    assert not w.wrong


def test_the_microphones() -> None:
    w = World()
    w.wake()
    w.microphones.here = False
    w.run(300)
    assert asleep(w) and w.visible == Sign(0)
    assert w.got(Asleep) == [Asleep("microphones")]
    assert w.got(Trouble) == [Trouble("microphones", "gone")]
    w.say_name()
    w.run(1000)
    assert asleep(w)
    w.microphones.here = True
    works(w)


def test_this_program_crashes() -> None:
    w = World()
    w.wake()
    w.net.stalled = True  # with something on its way
    w.run(50)
    w.start()
    w.net.stalled = False
    w.run(600)
    works(w)


def test_nothing_gets_through_to_the_mac_though_it_can_still_be_heard() -> None:
    """Its messages go on arriving, so only what's stuck on its way can give it away."""
    w = World()
    w.wake()
    w.net.up = 0
    w.run(900)
    assert w.body.gate.connected
    w.run(300)
    assert not w.body.gate.connected and asleep(w)
    assert not w.wrong


@pytest.mark.parametrize("how", ["ends", "raises"])
def test_the_loop_stops_with_something_on_its_way(how: str) -> None:
    w = World()
    w.wake()
    w.net.up = 20
    w.mac.say(Still(Eye.LEFT))
    w.run(1000)
    assert w.body.gate.holding
    w.stuck = True  # from here on, run() does the ticking
    end = w.ms + 50

    def going() -> bool:
        w.run(10)
        if w.ms >= end and how == "raises":
            raise KeyError
        return w.ms < end

    try:
        run(w.body, going)
    except KeyError:
        assert how == "raises"
    assert all(p.closed for p in w.pipes)  # already, with no help from the deadman
    w.run(1500)  # it takes its time to exit
    assert not w.wrong


def test_this_program_hangs_with_something_on_its_way() -> None:
    w = World()
    w.wake()
    w.net.up = 20  # slow, so that there always is
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    w.stuck = True
    w.run(3000)
    assert w.visible == Sign(0)  # the head has given up on him
    assert not w.wrong
    w.stuck = False
    w.run(1000)
    works(w)


def test_what_the_mac_has_missed_is_told_when_it_is_back() -> None:
    w = World()
    w.cameras.gone = {Eye.LEFT}
    w.run(500)
    assert w.got(Trouble) == [Trouble("left eye", "gone")]
    for pipe in w.pipes:
        pipe.closed = "reset"
    w.run(1000)
    assert w.got(Trouble) == [Trouble("left eye", "gone")] * 2


def test_a_still_that_never_comes_is_given_up() -> None:
    w = World()
    w.wake()
    w.cameras.still = lambda eye: None  # it says nothing
    w.mac.say(Still(Eye.LEFT))
    w.run(9000)
    assert Sign.STILL_LEFT in w.visible
    w.run(1500)
    assert w.got(NoStill) == [NoStill("left", "it took too long")]
    assert Sign.STILL_LEFT not in w.visible
    assert not w.got(Picture)
