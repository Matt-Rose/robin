"""The body to talk to, with pretend devices, in real time and over the real connection:
that what somebody will try on a Mac works before they sit down at one."""

import asyncio
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fake_body import NAME, Fake, LiveWheels, MacSide, Screen, higher, keys, summary
from fake_cameras import LooseEyes
from fake_devices import LooseSoundCard, PretendSound, PretendVideo, Webcam

from robin.body.attention import State
from robin.body.battery_log import BatteryLog
from robin.body.by_hand import Hand, serve
from robin.body.mac import Mac
from robin.body.main import run
from robin.body.sound import MAC, SoundCard
from robin.body.wake import Spotter
from robin.body.wire import Eye
from robin.head_link import Sign

ROOT = Path(__file__).resolve().parent.parent.parent


class Room:
    """The fake body, running, and somebody who presses keys and watches."""

    def __init__(
        self,
        folder: Path,
        program: Spotter | None = None,
        port: int = 0,
        wheels: LiveWheels | None = None,
    ) -> None:
        """`port`: of a Mac's end that's running already."""
        mac_id, me = keys(folder)
        self.notes: deque[str] = deque()
        self.sd = PretendSound()
        answer = None if port else mac_id
        self.mac = MacSide(answer, me.certificate, port, self.notes.append)
        self.mac.begin()
        self.sound, self.camera = LooseSoundCard(self.sd, MAC), LooseEyes()
        self.fake = Fake(
            self.sound,
            self.camera,
            self.mac,
            me,
            mac_id.certificate,
            lambda: self.sd.say(0.2, 0.4),
            program,
            wheels,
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
        self.fake.ears.close()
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
    assert 0.03 < room.mac.delays[0] < 1
    assert "good" in summary([0.1, 0.2]) and "TOO SLOW" in summary([0.1, 0.5])
    room.pressed.append("s")
    room.until(lambda: room.shows(Sign.STILL_RIGHT))
    room.until(lambda: room.said("got a still"))
    text = Screen(room.fake, room.notes, open("/dev/null", "w")).frame()
    assert text.count("●") > 8 and "awake, connected, camera on" in text


def test_a_wake_word_program_wakes_him_as_the_key_does(tmp_path: Path) -> None:
    class Hears:
        said = False

        def feed(self, data: bytes, /) -> float:
            return 0.8 if self.said else 0.1

        def reset(self) -> None:
            self.said = False

    program = Hears()
    room = Room(tmp_path / "keys", program)
    room.until(lambda: room.fake.body.gate.connected)
    program.said = True
    room.until(lambda: room.shows(Sign.EARS))
    room.close()


def test_each_thing_that_can_be_pulled(room: Room) -> None:
    body = room.fake.body

    def asleep() -> bool:
        return body.attention.state is State.ASLEEP and not room.camera.running

    def wake() -> None:
        room.pressed.append(" ")
        room.until(lambda: room.shows(Sign.EYES) and room.camera.running)

    wake()
    room.pressed.append("c")
    room.until(lambda: room.said("right eye: gone") and not room.camera.running, 9)
    assert body.attention.state is State.AWAKE  # the rest carries on
    room.notes.clear()
    room.pressed.append("c")
    room.until(lambda: room.said("wrong with him: nothing"), 15)
    room.pressed.append("m")
    room.until(asleep)
    room.pressed.append("m")
    room.until(lambda: room.sound.here)
    wake()
    room.pressed.append("h")
    room.until(asleep)
    room.until(lambda: room.said("head: no answer"))
    room.notes.clear()
    room.pressed.append("h")
    room.until(lambda: room.said("wrong with him: nothing"), 15)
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
    sound, camera = LooseSoundCard(PretendSound(), MAC), Webcam(PretendVideo())
    fake = Fake(sound, camera, ours, me, mac_id.certificate)
    end = time.monotonic() + 5

    def going() -> bool:
        fake.look()
        return not fake.body.gate.connected and time.monotonic() < end

    run(fake.body, going)
    assert "the Mac: the body has called" in notes
    fake.ears.close()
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


def test_a_real_unplugging_is_noticed_and_the_library_is_made_to_look_again() -> None:
    sd = PretendSound()
    sound = SoundCard(sd, MAC)
    assert sound.read() is not None
    sd.unplug()
    end = time.monotonic() + 5
    while sound.trouble != "no such device" and time.monotonic() < end:
        time.sleep(0.01)
    assert sound.read() is None and sound.played() is None
    sd.there = True
    while not sound.here and time.monotonic() < end:
        time.sleep(0.01)
    assert sound.read() is not None
    sound.close()


def test_a_still_isnt_lost_if_the_program_is_slow_to_fetch_it() -> None:
    camera = Webcam(PretendVideo())
    camera.watch(Eye.RIGHT)
    camera.still(Eye.RIGHT)
    time.sleep(0.6)  # several frames later
    found = camera.read()
    assert [p.still for p in found] == [True, False]
    camera.close()


def test_the_screen_fits_the_terminal(tmp_path: Path) -> None:
    room = Room(tmp_path)
    notes = deque(f"note {i} " + "x" * 100 for i in range(20))
    screen = Screen(room.fake, notes, open("/dev/null", "w"))
    for wide, high in ((80, 24), (40, 10)):
        rows = screen.frame((wide, high)).split("\r\n")
        assert len(rows) <= high
        plain = [re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", row) for row in rows]
        assert max(map(len, plain)) < wide
    assert "note 19" in screen.frame((80, 24))
    room.close()


def test_a_pair_of_keys_is_used_as_it_is_or_refused_never_replaced(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "a folder"  # with a space
    mac, me = keys(folder)
    before = mac.certificate.read_bytes()
    mac.key.unlink()  # the Mac keeps it somewhere else
    assert keys(folder) == (mac, me)
    assert mac.certificate.read_bytes() == before
    me.key.unlink()
    with pytest.raises(SystemExit):
        keys(folder)
    assert mac.certificate.read_bytes() == before


def test_keys_are_never_made_inside_the_repository() -> None:
    with pytest.raises(SystemExit):
        keys(ROOT / "somewhere")
    assert not (ROOT / "somewhere").exists()
    assert NAME == "robin-1"


def test_the_voice_has_three_samples_for_each_that_was_heard() -> None:
    assert higher(b"\x03\0\x06\0") == b"\1\0\2\0\3\0\4\0\5\0\6\0"


def test_he_can_be_driven_by_hand_over_a_pretend_floor(tmp_path: Path) -> None:
    """As with `fake-body --wheels` and `drive-by-hand` in two terminals."""
    mac_id, me = keys(tmp_path)
    hand = Hand(BatteryLog(tmp_path / "battery.json"))
    began, over = threading.Event(), threading.Event()
    ports: list[int] = []

    async def desk() -> None:
        async with Mac(mac_id, {NAME: me.certificate}, 0, "127.0.0.1") as mac:
            serving = asyncio.create_task(serve(mac, hand))
            ports.append(mac.port)
            began.set()
            while not over.is_set():
                await asyncio.sleep(0.01)
            serving.cancel()

    thread = threading.Thread(target=lambda: asyncio.run(desk()))
    thread.start()
    began.wait(5)
    room = Room(tmp_path, port=ports[0], wheels=LiveWheels())
    try:
        assert room.fake.wheels
        robot = room.fake.wheels.robot
        room.until(lambda: room.fake.body.gate.connected)
        room.pressed.append(" ")
        room.until(lambda: hand.wheels and "allowed" in hand.wheels.waits)
        hand.press("a")
        room.until(lambda: hand.wheels and hand.wheels.state == "run")
        hand.press("Up")
        room.until(lambda: robot.x > 50)
        hand.release("Up")
        room.until(lambda: robot.speed < 1, 1)
        assert "mm ahead" in room.fake.wheels.where()
        assert room.fake.wheels.lidar.turning
        assert (how := room.fake.wheels.reins.devices) and how.turning
        assert not how.lidar and not how.gyro
    finally:
        room.close()
        over.set()
        thread.join(3)
