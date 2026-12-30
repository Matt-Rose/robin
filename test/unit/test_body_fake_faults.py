"""Faults of the live fake body by name, what's said from a file, and a solid room."""

import time
import wave
from array import array
from collections.abc import Iterator
from pathlib import Path

import pytest
from body_sim import World
from fake_body import LiveWheels
from fake_devices import LooseSoundCard, PretendSound, speech
from fake_faults import FAULTS, NOT_YET, Off
from fake_room import Room
from room import Wall, first
from safety_sim import Robot

from robin.body.attention import State
from robin.body.sound import MAC
from robin.body.wire import RATE, Allow, Eye, Eyes
from robin.head_link import Sign


@pytest.fixture
def room(tmp_path: Path) -> Iterator[Room]:
    r = Room(tmp_path / "keys", wheels=LiveWheels())
    r.until(lambda: r.fake.body.gate.connected)
    r.until(lambda: r.said("wrong with him: nothing"))
    yield r
    r.close()


def wake(r: Room) -> None:
    r.pressed.append(" ")
    r.until(lambda: r.shows(Sign.EYES) and r.shows(Sign.EARS))


# ---- what's said ----


def test_what_is_said_reaches_him_whole_and_once(tmp_path: Path) -> None:
    said = array("h", (3000 + i % 5000 for i in range(RATE // 2)))
    path = tmp_path / "said.wav"
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes(said.tobytes())
    sd = PretendSound()
    card = LooseSoundCard(sd, MAC)
    ends = sd.hear(speech(path), 0.1)
    heard = array("h")
    while time.monotonic() < ends + 0.3:
        for piece in card.read() or []:
            heard.frombytes(piece.data)
        time.sleep(0.01)
    card.close()
    loud = array("h", (x for x in heard if x > 100))
    assert loud == said


def test_the_second_thing_waits_for_the_first() -> None:
    sd = PretendSound()
    one = sd.hear(bytes(2 * RATE), 0.1)
    assert sd.hear(bytes(RATE), 0.2) == pytest.approx(one + 0.7)


def test_a_file_that_isnt_as_he_hears_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "said.wav"
    with wave.open(str(path), "wb") as w:
        w.setparams((2, 2, 44_100, 0, "NONE", ""))
    with pytest.raises(ValueError, match="said.wav"):
        speech(path)


# ---- faults ----


def test_all_of_usb_goes_at_once_and_comes_back(room: Room) -> None:
    wake(room)
    room.notes.clear()
    room.fake.faults.begin("usb-gone")
    room.until(lambda: room.fake.body.attention.state is State.ASLEEP)
    parts = "left eye: gone", "right eye: gone", "microphones: gone"
    room.until(lambda: all(map(room.said, (*parts, "safety controller: no answer"))))
    room.fake.faults.end("usb-gone")
    room.until(lambda: room.said("wrong with him: nothing"), 15)


def test_he_knows_that_his_microphones_are_gone_though_their_board_is_there(
    room: Room,
) -> None:
    room.fake.faults.begin("microphone-ribbon")
    room.until(lambda: room.said("wrong with him: microphones"))
    room.fake.faults.end("microphone-ribbon")


def test_a_short_stall_of_the_wifi_costs_him_nothing(room: Room) -> None:
    wake(room)
    room.notes.clear()
    room.mac.stalls_last(0.7, 0.7)
    room.fake.faults.begin("wifi-stalls")
    room.until(lambda: room.mac.blocked)
    room.until(lambda: not room.mac.blocked)
    room.fake.faults.end("wifi-stalls")
    time.sleep(0.5)
    assert room.fake.body.attention.state is State.AWAKE
    assert room.fake.body.gate.connected and not room.said("has called")


def test_a_long_one_ends_the_conversation_and_he_calls_again(room: Room) -> None:
    """What he has let through must not wait longer than that for its light."""
    wake(room)
    room.notes.clear()
    room.mac.stalls_last(1.4, 1.4)
    room.fake.faults.begin("wifi-stalls")
    room.until(lambda: room.mac.blocked)
    room.until(lambda: not room.fake.body.gate.connected)
    assert room.mac.blocked, "not only at SILENCE, which is longer"
    assert room.fake.body.gate.trouble == "something on its way was stuck"
    room.until(lambda: room.fake.body.attention.why == "the Mac has gone")
    room.until(lambda: room.fake.body.gate.connected and room.said("has called"), 10)
    assert room.fake.body.attention.state is State.ASLEEP
    room.fake.faults.end("wifi-stalls")


def test_a_hand_on_his_eyes_or_a_picture_that_stands_still(room: Room) -> None:
    """What they then see is in test_body_eyes.py. He can't notice either by himself."""
    both = room.camera.linux.right, room.camera.linux.left
    room.notes.clear()
    room.fake.faults.begin("eye-covered")
    room.until(lambda: all(eye.covered for eye in both))
    room.fake.faults.begin("eye-frozen")
    room.until(lambda: all(eye.frozen for eye in both))
    room.fake.faults.end("eye-covered")
    room.until(lambda: not any(eye.covered for eye in both))
    assert all(eye.frozen for eye in both)
    room.fake.faults.end("eye-frozen")
    room.until(lambda: not any(eye.frozen for eye in both))
    assert not room.said("wrong with him")


def test_switched_off_the_mac_isnt_told_and_he_comes_back_asleep(room: Room) -> None:
    wheels = room.fake.wheels
    assert wheels
    wake(room)
    room.notes.clear()
    room.fake.faults.begin("switched-off")
    room.until(lambda: "switched-off" in room.fake.faults.on)
    room.until(lambda: not any(map(any, room.fake.head.lights)))
    time.sleep(0.3)
    assert not room.said("the body has gone"), "nothing told the Mac"
    began = room.fake.body
    room.fake.faults.end("switched-off")
    room.until(lambda: room.fake.starts == 2)
    assert room.fake.body is not began
    room.until(lambda: room.fake.body.gate.connected and room.said("has called"), 10)
    assert room.fake.body.attention.state is State.ASLEEP
    wake(room)


def test_ending_one_fault_leaves_the_other(room: Room) -> None:
    faults = room.fake.faults
    faults.begin("5v-gone")
    faults.begin("switched-off")
    faults.end("switched-off")
    room.until(lambda: room.fake.starts == 2)
    room.notes.clear()
    assert faults.on == {"5v-gone"}
    room.until(lambda: room.said("depth sensor: silent"), 15)
    faults.end("5v-gone")
    room.notes.clear()
    room.until(lambda: room.said("wrong with him: nothing"), 15)


def test_a_program_that_hangs_is_cut_off_and_wakes_up_again(room: Room) -> None:
    wake(room)
    room.fake.faults.begin("main-program-hangs")
    room.until(lambda: not room.fake.body.gate.holding or not room.shows(Sign.EARS))
    room.until(lambda: room.said("the body has gone"))
    room.fake.faults.end("main-program-hangs")
    room.until(lambda: room.fake.body.gate.connected, 10)
    assert room.fake.starts == 1, "it never stopped"
    assert room.fake.held_up < 0.5, "that was the fault, and not a busy Mac"


@pytest.mark.parametrize("how", ["driving-program-stops", "driving-program-hangs"])
def test_the_driving_program_alone(room: Room, how: str) -> None:
    room.notes.clear()
    room.fake.faults.begin(how)
    room.until(lambda: room.said("driving program: no answer"), 10)
    room.notes.clear()
    room.fake.faults.end(how)
    room.until(lambda: room.said("wrong with him: nothing"), 15)
    assert room.fake.starts == 1


def test_a_name_that_cant_be_tried_says_why(tmp_path: Path) -> None:
    r = Room(tmp_path / "keys")
    try:
        for name in NOT_YET:
            with pytest.raises(ValueError, match="can't be tried here"):
                r.fake.faults.begin(name)
        for name in ("motor-gone", "gyro-gone", "driving-program-stops"):
            with pytest.raises(ValueError, match="needs the pretend floor"):
                r.fake.faults.begin(name)
        with pytest.raises(KeyError):
            r.fake.faults.begin("no-such-thing")
        r.fake.faults.begin("switched-off")
        r.until(lambda: r.fake.faults.on)
    finally:
        r.close()
    assert not NOT_YET.keys() & FAULTS.keys()


def test_every_part_that_a_fault_takes_is_given_back(room: Room) -> None:
    """All at once, and then none."""
    fake, wheels = room.fake, room.fake.wheels
    assert wheels
    for name in FAULTS:
        fake.faults.begin(name)
    room.until(lambda: len(fake.faults.on) == len(FAULTS))
    assert all(fake.faults.off(x) for x in Off)
    assert "person" in wheels.room
    for name in FAULTS:
        fake.faults.end(name)
    room.until(lambda: not fake.faults.on)
    assert "person" not in wheels.room
    room.notes.clear()
    room.until(lambda: room.said("wrong with him: nothing"), 30)
    room.until(lambda: fake.body.gate.connected, 10)


# ---- the room ----


def test_he_bumps_into_what_his_lidar_sees() -> None:
    w = World(pico=Robot(battery_mv=13_200), sensing=True)
    assert w.pico
    w.wake()
    w.mac.say(Allow(True))
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1500)
    w.mac.going = 200, 0
    w.run(25_000)
    assert w.pico.x > 500 and w.pico.speed < 1
    wall = max(p.x1 for p in first().at(100) if isinstance(p, Wall))
    assert w.pico.x + 88 < wall, "he's on this side of it"
