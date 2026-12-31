"""The one way out: what may leave, when, and what may not."""

import ast
from dataclasses import replace
from pathlib import Path

import pytest
from body_sim import World
from listener_sim import made

from robin.body import main
from robin.body.attention import HELD, State
from robin.body.gate import FILLER, Picture
from robin.body.wire import (
    MORE as MOST,
    STILL,
    VIDEO,
    Asleep,
    Channel,
    Chunk,
    Eye,
    Eyes,
    NoStill,
    Open,
    Ping,
    Pong,
    Pose,
    Sleep,
    Sound,
    Stay,
    Still,
    Update,
    Woken,
    encode,
)
from robin.head_link import Sign


def test_asleep_nothing_leaves_whatever_the_mac_says() -> None:
    w = World()
    w.run(500)
    for m in (Stay(30), Eyes(Eye.RIGHT), Still(Eye.LEFT), Eyes(Eye.LEFT)):
        w.mac.say(m)
        w.run(500)
    assert not w.left
    assert w.visible == Sign(0)
    assert w.got(NoStill) == [NoStill("left", "asleep")]


def test_the_words_straight_after_his_name_arrive_and_nothing_before_it() -> None:
    w = World()
    w.run(500)
    w.say_name(sure_after=0.5)
    w.run(1500)
    sound = w.got(Sound)
    assert 0 <= sound[0].taken - w.names[0] < 0.021
    gaps = [b.taken - a.taken for a, b in zip(sound, sound[1:], strict=False)]
    assert max(gaps) < 0.021  # none is missing
    assert w.clock() - sound[-1].taken < 0.1  # and he has caught up
    assert not w.wrong


def test_sound_from_before_his_name_is_dropped_even_if_it_comes_late() -> None:
    w = World()
    w.wake()
    since, first = w.body.attention.since, w.got(Sound)[0]
    late = replace(first, taken=since - 0.05)
    assert late.taken > w.clock() - HELD, "too old to be sent anyway"
    w.mac.heard.clear()
    w.body.gate.offer(late)
    w.run(100)
    assert w.got(Sound), "he's still being heard"
    assert all(s.taken >= since for s in w.got(Sound))


def test_the_mac_hears_that_he_woke_before_the_first_sound() -> None:
    w = World()
    w.wake()
    first = next(m for m in w.mac.heard if not isinstance(m, Pose | Update))
    assert first == Woken(20.0, 0.9)
    assert w.got(Open)[0] == Open(Sign.EARS)


def test_without_the_light_his_words_are_thrown_away() -> None:
    w = World()
    w.run(500)
    w.head.set("cut_to_board", 1)
    w.say_name()
    w.run(2000)
    assert w.body.attention.state is State.ASLEEP
    w.head.set("cut_to_board", 0)
    w.run(1000)
    assert not w.left


def test_video_leaves_only_with_his_eyes_lit_and_only_from_then_on() -> None:
    w = World()
    w.wake()
    assert not w.left[VIDEO]
    assert Sign.EYES not in w.visible
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1000)
    pictures = w.got(Picture)
    assert len(pictures) >= 7
    assert {p.eye for p in pictures} == {Eye.RIGHT}
    assert pictures[0].jpeg == made(pictures[0].taken, w.cameras.size)
    assert pictures[0].taken >= w.since[Sign.EYES]
    w.mac.say(Eyes(None))
    w.run(300)
    assert w.cameras.watching is None
    assert Sign.EYES not in w.visible
    assert not w.wrong


def test_a_picture_from_before_its_light_is_refused() -> None:
    """The simulated camera starts with an old one. The light is on by the time that it
    arrives, but wasn't when it was taken."""
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(300)
    [old] = w.cameras.old
    assert w.names[0] < old < w.since[Sign.EYES]
    assert w.got(Picture)
    assert all(p.taken >= w.since[Sign.EYES] for p in w.got(Picture))


def test_a_still_has_its_white_light_until_all_of_it_has_gone() -> None:
    w = World()
    w.wake()
    w.net.up = 500  # so that 600 KB takes over a second
    w.mac.say(Still(Eye.LEFT))
    w.run(1500)
    assert w.left[STILL] > 5
    assert not w.got(Picture)
    assert Sign.STILL_LEFT in w.visible
    w.run(1500)
    [p] = w.got(Picture)
    assert p.still and p.eye is Eye.LEFT
    assert Sign.STILL_LEFT not in w.visible
    assert not w.wrong


def test_a_still_is_never_from_the_other_eye_or_two_at_once() -> None:
    w = World()
    w.wake()
    w.mac.say(Still(Eye.LEFT))
    w.mac.say(Still(Eye.RIGHT))
    w.run(3000)
    assert [p.eye for p in w.got(Picture)] == [Eye.LEFT]
    assert w.got(NoStill) == [NoStill("right", "another is being taken")]


def test_a_late_still_does_not_answer_the_next_request() -> None:
    w = World()
    w.wake()
    w.cameras.slow = 20
    w.mac.say(Still(Eye.LEFT))
    w.run(10_100)
    assert w.got(NoStill) == [NoStill("left", "it took too long")]
    now = w.clock()
    late = Picture(made(now, 1000), now, Eye.LEFT, still=True)
    w.cameras.coming.append((now + 0.4, late))
    w.cameras.slow = 0.6
    w.mac.say(Still(Eye.LEFT))
    w.run(2000)
    assert len(w.got(NoStill)) == 1
    [p] = w.got(Picture)
    assert len(p.jpeg) == 10 * w.cameras.size


def test_a_still_that_loses_its_light_closes_its_camera() -> None:
    """Going to sleep is the usual way. The board shows the light for 1 s, not more."""
    w = World()
    w.wake()
    w.cameras.slow = 3
    w.mac.say(Still(Eye.LEFT))
    w.run(1500)
    w.mac.say(Sleep())
    w.run(3000)
    assert Sign.STILL_LEFT not in w.visible
    assert w.got(NoStill) == [NoStill("left", "asleep")]
    assert not w.wrong  # the simulated camera says if it ran in the dark


def test_his_name_while_awake_sends_nothing_twice() -> None:
    w = World()
    w.wake()
    w.run(1000)
    w.say_name()
    w.run(1000)
    taken = [s.taken for s in w.got(Sound)]
    assert taken == sorted(set(taken))
    assert max(b - a for a, b in zip(taken, taken[1:], strict=False)) < 0.021


def test_told_to_sleep_and_called_at_the_same_moment() -> None:
    """The Mac hears of both, and his eyes don't stay open from before."""
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    assert w.cameras.watching
    w.run(10 - w.ms % 10)
    w.microphones.name(0)
    for pipe in w.pipes:
        if pipe.channel is Channel.TALK:
            pipe.reply(encode(Sleep()))
    w.net.delay = 0
    w.run(300)
    states = [m for m in w.mac.heard if isinstance(m, Woken | Asleep)]
    assert [type(m) for m in states] == [Woken, Asleep, Woken]
    assert w.body.attention.state is State.AWAKE
    assert w.cameras.watching is None
    assert Sign.EYES not in w.visible
    assert not w.wrong


def test_a_slow_link_means_fewer_pictures_and_no_late_ones() -> None:
    w = World()
    w.wake()
    w.net.up = 100  # 0.8 Mbit/s: 600 ms for each picture
    w.mac.say(Eyes(Eye.RIGHT))
    w.mac.staying = True
    w.run(5000)
    ages: list[float] = []
    for _ in range(3000):
        before = len(w.got(Picture))
        w.step()
        if len(now := w.got(Picture)) > before:
            ages.append(w.clock() - now[-1].taken)
    assert len(ages) >= 3
    assert max(ages) < 1.5
    assert not w.wrong


def test_very_little_is_ever_on_its_way() -> None:
    w = World()
    w.wake()
    w.mac.say(Still(Eye.RIGHT))
    most = 0
    for _ in range(2000):
        w.step()
        most = max(most, *(p.sent - p.gone for p in w.pipes))
    assert 30_000 < most <= 1 << 15  # two pieces, so that one can follow another


def test_when_told_to_sleep_he_stops_and_then_the_light_goes() -> None:
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(500)
    w.mac.say(Sleep())
    w.run(200)
    before = w.left.copy()
    w.run(500)
    assert w.left == before
    assert w.visible == Sign(0)
    assert w.got(Asleep) == [Asleep("the Mac said so")]
    assert not w.wrong
    assert w.body.gate.connected


def test_a_light_that_fails_with_sound_on_its_way_cuts_it_off() -> None:
    w = World()
    w.wake()
    w.net.stalled = True  # so that something is on its way
    w.run(100)
    w.head.set("cut_to_board", 1)
    w.run(400)
    assert not w.body.gate.connected
    w.net.stalled = False
    w.run(600)
    assert not w.wrong


def test_sound_older_than_two_seconds_is_dropped() -> None:
    w = World()
    w.wake()
    w.run(3000)
    old, new = w.clock() - HELD - 0.1, w.clock() - HELD + 0.1
    for taken in (old, new):
        w.body.gate.offer(Sound(made(taken, 640), taken))
    w.body.gate.flush()
    w.run(8)
    # In between are the pieces that he really heard, so look for these two only.
    ends = {round(s.taken, 4) for s in w.got(Sound)[-3:]}
    assert round(new, 4) in ends and round(old, 4) not in ends


def test_sound_cannot_be_passed_off_as_a_message() -> None:
    w = World()
    w.wake()
    for m in (Sound(b"", 0), Chunk(b"", 0, 1, Eye.LEFT, still=False, last=True)):
        with pytest.raises(TypeError):
            w.body.gate.tell(m)  # pyright: ignore[reportArgumentType]


# ---- there is only one way out ----

# Every module that the Pi's program may import, beyond its own. Anything new is a
# deliberate change here. Only tls.py may have those that can open a connection. The
# sound library and USB's are handed in by whoever starts the program.
HARMLESS = set("array collections collections.abc dataclasses enum json math".split())
MORE = set("pathlib random struct time types typing".split())
# They never go on the Pi
MACS = {
    "mac.py",
    "versions.py",
    "faults.py",
    "battery_log.py",
    "by_hand.py",
    "wifi.py",
    "wall.py",
}
TLS_ONLY = set("fcntl select socket ssl sys termios threading".split())
SAFETY = "robin.safety_link"  # another serial port, which only leads to the Pico
ONLY = {
    "tls.py": TLS_ONLY,
    "gate.py": {"secrets", "threading"},
    "eyes.py": {"threading"},
    "health.py": {"fcntl", "threading"},
    # It only hands the two libraries over, to those who use them.
    "goodbye.py": {"wave"},
    "start.py": {
        *("signal", "sounddevice", "sys", "tomllib", "usb.core"),
        "robin.body.tls",  # it hands the connection to the gate, and nobody else may
    },
    "main.py": {SAFETY},
    "leave.py": {SAFETY},
    "reports.py": {SAFETY},
    "symptoms.py": {SAFETY},
    "battery.py": {SAFETY},
    "wire.py": {SAFETY},  # for how it says what's in front of him, and no more
    # The two programs' own sockets, which can't leave the Pi: see the next test
    "reins.py": {"socket", SAFETY},
    "shape.py": {"re"},
    # Its own program. systemd lets it have no socket but that one
    "drive.py": {"serial", "signal", "sys", "termios", "tomllib", SAFETY},
    # Its two sensors are on serial ports and pins, which lead only to them
    "around.py": {"serial", "termios", "tomllib", SAFETY},
    "lidar.py": {"collections", "serial", "sys", "tomllib", SAFETY},
    "gyro.py": {"robin.braking_run"},
    # Run by hand, for one stop on the floor. It prints, and that's how it gets out
    "braking.py": {"robin.braking_run", "select", "sys", "tomllib", SAFETY},
    # So is this one, and only with his eyes lit: "How far out is his lidar?"
    "wall_look.py": {"robin.braking_run", "sys", "tomllib", SAFETY},
    # So is this one, by somebody beside him
    "wired.py": {
        *("robin.braking_run", "signal", "statistics", "sys", "termios", "tomllib"),
        SAFETY,
    },
    "pins.py": {"fcntl", "os"},
    # Files, and not a way out: it reads one and writes one, both on the Pi.
    "update.py": {"re"},
    "v4l2.py": {"contextlib", "errno", "fcntl", "mmap", "os", "select"},
    "sound.py": {"contextlib", "numpy", "numpy.typing", "statistics", "threading"},
    "wake.py": {"livekit.wakeword", "numpy", "threading"},
}
OURS = {
    *"around attention battery eyes face gate goodbye gyro health lidar main".split(),
    *"neck braking pins reins shape sound symptoms update v4l2 voice wake wire".split(),
    *"board devices leave looking reports wired".split(),
}
FORBIDDEN = {"__import__", "eval", "exec", "compile", "open", "globals", "getattr"}


def test_only_tls_can_open_a_connection() -> None:
    folder = Path(main.__file__).parent
    pi = {p for p in folder.glob("**/*.py") if p.name not in MACS}
    assert len(pi) >= 5
    for path in pi:
        allowed = (
            HARMLESS | MORE | {f"robin.body.{x}" for x in OURS} | {"robin.head_link"}
        )
        allowed |= ONLY.get(path.name, set())
        for node in ast.walk(ast.parse(path.read_text())):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, path
                names = [node.module or ""]
            elif isinstance(node, ast.Name) and path.name != "wire.py":
                assert node.id not in FORBIDDEN, f"{path.name}: {node.id}"
            assert set(names) <= allowed, f"{path.name} imports {names}"


def test_his_two_programs_talk_by_a_socket_that_cant_leave_the_pi() -> None:
    text = (Path(main.__file__).parent / "reins.py").read_text()
    assert text.count("socket.socket(") == 1
    assert "socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)" in text
    assert text.count("socket.AF_") == 1


def test_only_the_gate_encodes_anything() -> None:
    """Nobody else can make the bytes of a message, or reach the gate's own insides."""
    folder = Path(main.__file__).parent
    for path in folder.glob("*.py"):
        text = path.read_text()
        if path.name not in ("gate.py", "wire.py", "mac.py", "reins.py"):
            assert "encode" not in text and "gate._" not in text, path


def test_a_ping_is_answered_at_once_even_asleep() -> None:
    w = World()
    w.run(500)
    w.mac.say(Ping(7))
    w.run(60)
    [pong] = w.got(Pong)
    assert pong.number == 7 and w.clock() - 0.06 <= pong.at <= w.clock()
    assert w.body.attention.state is State.ASLEEP
    assert pong.signal == -55 and pong.more == ""


@pytest.mark.parametrize(("more", "came"), [(9000, 9000), (10**9, MOST), (-1, 0)])
def test_a_ping_may_ask_for_more_but_not_for_any_amount(more: int, came: int) -> None:
    w = World()
    w.run(500)
    w.mac.say(Ping(7, more))
    w.run(60)
    [pong] = w.got(Pong)
    assert len(pong.more) == came


def test_what_a_ping_asks_for_leaves_between_two_ticks_too() -> None:
    """As pictures do. Or a good network would look like one with 26 Mbit/s."""
    w = World()
    w.net.up, w.net.delay = 12_500, 1
    w.run(500)
    [line] = [p for p in w.pipes if p.channel is Channel.PICTURES and not p.closed]
    for i in range(8):
        line.reply(encode(Ping(i + 1, MOST)))
    w.run(35)  # 128 KB, or 4 ticks' worth, at 100 Mbit/s
    assert [p.number for p in w.got(Pong)] == list(range(1, 9))


def test_no_number_of_pings_fills_his_memory() -> None:
    w = World()
    w.run(500)
    for i in range(1000):
        w.mac.say(Ping(i, MOST))
    w.run(3000)
    assert len(w.got(Pong)) <= FILLER + 2
    assert not w.wrong


def test_the_gate_asks_about_each_picture_itself() -> None:
    """Though the cameras are closed too, and his light may still show for a moment."""
    w = World()
    w.wake()
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1000)
    now = w.clock()
    for asleep in (False, True):
        if asleep:
            w.body.attention.rest("the Mac said so")
        w.body.gate.offer(Picture(made(now, 100), now, Eye.RIGHT))
        w.body.gate.flush()
        assert w.body.showing(Sign.EYES)
    w.run(50)
    assert [p.taken for p in w.got(Picture)].count(now) == 1
