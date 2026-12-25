"""The body to talk to, with pretend devices, in real time and over the real connection:
that what somebody will try on a Mac works before they sit down at one."""

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fake_body import NAME, Fake, MacSide, Screen, higher, keys, summary
from fake_devices import PretendSound, PretendVideo, SoundCard, Webcam

from robin.body.attention import State
from robin.body.main import run
from robin.body.wire import Eye
from robin.head_link import Sign

ROOT = Path(__file__).resolve().parent.parent.parent


class Room:
    """The fake body, running, and somebody who presses keys and watches."""

    def __init__(self, folder: Path) -> None:
        mac_id, me = keys(folder)
        self.notes: deque[str] = deque()
        self.sd, self.cv2 = PretendSound(), PretendVideo()
        self.mac = MacSide(mac_id, me.certificate, 0, self.notes.append)
        self.mac.begin()
        self.sound, self.camera = SoundCard(self.sd), Webcam(self.cv2)
        self.fake = Fake(
            self.sound,
            self.camera,
            self.mac,
            me,
            mac_id.certificate,
            lambda: self.sd.say(0.2, 0.4),
        )
        self.pressed: deque[str] = deque()
        self._thread = threading.Thread(target=run, args=(self.fake.body, self._going))
        self._thread.start()

    def _going(self) -> bool:
        while self.pressed:
            self.fake.press(self.pressed.popleft())
        self.fake.look()
        return not self.fake.over

    def until(self, what: Callable[[], object], seconds: float = 6) -> None:
        end = time.monotonic() + seconds
        while not what():
            assert time.monotonic() < end, (self.fake.states(), list(self.notes))
            assert self._thread.is_alive(), "the program has stopped"
            time.sleep(0.005)

    def said(self, words: str) -> bool:
        return any(words in n for n in list(self.notes))

    def shows(self, sign: Sign) -> bool:
        return self.fake.body.showing(sign)

    def close(self) -> None:
        self.pressed.append("q")
        self._thread.join(3)
        self.camera.close()
        self.sound.close()
        self.mac.end()


@pytest.fixture
def room(tmp_path: Path) -> Iterator[Room]:
    r = Room(tmp_path / "keys")
    r.until(lambda: r.fake.body.gate.connected)
    yield r
    r.close()


def test_say_his_name_and_talk_and_he_answers(room: Room) -> None:
    room.pressed.append(" ")
    room.until(lambda: room.shows(Sign.EARS))
    room.until(lambda: room.shows(Sign.EYES))
    room.until(lambda: room.mac.delays)
    room.until(lambda: room.sd.loud)  # it reached the speaker
    # What it really is, on a machine that isn't busy, is for the fake body to print.
    assert 0.05 < room.mac.delays[0] < 1
    assert "good" in summary([0.1, 0.2]) and "TOO SLOW" in summary([0.1, 0.5])
    room.pressed.append("s")
    room.until(lambda: room.shows(Sign.STILL_RIGHT))
    room.until(lambda: room.said("got a still"))
    text = Screen(room.fake, room.notes, open("/dev/null", "w")).frame()
    assert text.count("●") > 8 and "awake, connected, camera on" in text


def test_each_thing_that_can_be_pulled(room: Room) -> None:
    body = room.fake.body

    def asleep() -> bool:
        return body.attention.state is State.ASLEEP and not room.camera.running

    def wake() -> None:
        room.pressed.append(" ")
        room.until(lambda: room.shows(Sign.EYES) and room.camera.running)

    wake()
    room.pressed.append("c")
    room.until(lambda: room.said("right eye: gone") and not room.camera.running)
    assert body.attention.state is State.AWAKE  # the rest carries on
    room.pressed.append("c")
    room.until(lambda: room.said("right eye: back"))
    room.pressed.append("m")
    room.until(asleep)
    room.pressed.append("m")
    room.until(lambda: room.sound.here)
    wake()
    room.pressed.append("h")
    room.until(asleep)
    room.pressed.append("h")
    room.until(lambda: room.said("head: back") or body.showing(Sign(0)))
    wake()
    room.pressed.append("n")
    room.until(lambda: asleep() and not body.gate.connected)
    room.pressed.append("n")
    room.until(lambda: body.gate.connected, 10)
    assert asleep()
    wake()


def test_it_can_call_a_mac_end_that_is_already_running(tmp_path: Path) -> None:
    mac_id, me = keys(tmp_path)
    assert keys(tmp_path) == (mac_id, me)  # the same ones the next time
    notes: deque[str] = deque()
    other = MacSide(mac_id, me.certificate, 0, notes.append)
    other.begin()
    ours = MacSide(None, me.certificate, other.port, notes.append)
    ours.begin()
    sound, camera = SoundCard(PretendSound()), Webcam(PretendVideo())
    fake = Fake(sound, camera, ours, me, mac_id.certificate)
    end = time.monotonic() + 5

    def going() -> bool:
        fake.look()
        return not fake.body.gate.connected and time.monotonic() < end

    run(fake.body, going)
    assert "the Mac: the body has called" in notes
    camera.close()
    sound.close()
    ours.end()
    other.end()


def test_a_camera_that_wont_open_is_missing_for_a_while() -> None:
    cv2 = PretendVideo()
    cv2.broken = True
    camera = Webcam(cv2)
    assert not camera.missing()
    camera.watch(Eye.RIGHT)
    end = time.monotonic() + 2
    while not camera.missing() and time.monotonic() < end:
        time.sleep(0.01)
    assert camera.missing() == set(Eye)
    camera.close()


def test_keys_are_never_made_inside_the_repository() -> None:
    with pytest.raises(SystemExit):
        keys(ROOT / "somewhere")
    assert not (ROOT / "somewhere").exists()
    assert NAME == "robin-1"


def test_the_voice_has_three_samples_for_each_that_was_heard() -> None:
    assert higher(b"\x03\0\x06\0") == b"\1\0\2\0\3\0\4\0\5\0\6\0"
