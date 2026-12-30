"""The microphone board, with a pretend sound library and a pretend chip."""

import math
import struct
import time
from array import array
from collections.abc import Callable
from typing import Any

import numpy as np
import pytest
from fake_devices import PretendSound

from robin.body.sound import (
    BOARD,
    FLAT,
    MAC,
    Chip,
    SoundCard,
    Talking,
    Thinner,
    chip,
    direction,
)
from robin.body.voice import loudness
from robin.body.wire import PIECE, RATE, VOICE_RATE, Sound


def until(what: Callable[[], object], seconds: float = 5) -> None:
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end
        time.sleep(0.005)


def heard(card: SoundCard, pieces: int) -> list[Sound]:
    found: list[Sound] = []
    until(lambda: found.extend(card.read() or []) or len(found) >= pieces)
    return found


def test_the_board_is_heard_on_its_left_and_at_the_macs_rate() -> None:
    sd = PretendSound()
    sd.say(0, 60)
    began = time.monotonic()
    card = SoundCard(sd, BOARD)
    found = heard(card, 30)
    card.close()
    assert {len(p.data) for p in found} == {round(RATE * PIECE) * 2}
    # One may be late on a busy machine, so go by all of them.
    times = [p.taken for p in found]
    assert times == sorted(times)
    assert (times[-1] - times[0]) / (len(times) - 1) == pytest.approx(PIECE, rel=0.5)
    # The hum, and nothing of the loud noise on the right.
    assert loudness(found[-1].data) == pytest.approx(6000 / 32768 / math.sqrt(2), 0.02)
    # Never younger than it is, nor from before the card was opened.
    assert found[-1].taken < time.monotonic() - PIECE
    assert found[0].taken > began - 0.1


def test_microphones_whose_ribbon_is_off_are_noticed_and_a_quiet_room_isnt() -> None:
    sd = PretendSound()
    sd.cleaned = True  # the chip has cleaned a quiet room down to nothing
    card = SoundCard(sd, BOARD)
    heard(card, 10)
    time.sleep(FLAT + 0.2)
    assert not card.flat
    sd.ribbon = False
    time.sleep(FLAT / 2)
    assert not card.flat, "not at once"
    until(lambda: card.flat)
    assert card.read() is not None, "its board is still there"
    sd.ribbon = True
    until(lambda: not card.flat)
    sd.unplug()
    until(lambda: card.read() is None)
    time.sleep(FLAT + 0.1)
    assert not card.flat, "then the board has gone, and that's another fault"
    card.close()


def test_he_speaks_on_the_left_only() -> None:
    sd = PretendSound()
    card = SoundCard(sd, BOARD)
    card.play(array("h", [9000] * round(VOICE_RATE * 0.1)).tobytes())
    until(lambda: card.played() == round(VOICE_RATE * 0.1))
    card.close()
    assert sd.loud >= 9 and not sd.wrong


def test_no_other_device_is_ever_used() -> None:
    sd = PretendSound()
    sd.name = "MacBook Pro Speakers"
    card = SoundCard(sd, BOARD)
    assert card.read() is None and card.played() is None and card.trouble
    card.close()
    card = SoundCard(sd, MAC)  # but a Mac uses its own
    assert card.read() is not None
    card.close()


def test_a_board_that_only_falls_silent_has_gone_and_comes_back() -> None:
    sd = PretendSound()
    card = SoundCard(sd, BOARD)
    assert card.read() is not None
    sd.silent = True
    until(lambda: card.read() is None and card.played() is None)
    sd.silent = False
    until(lambda: card.read() is not None)
    card.close()


def test_a_library_that_fails_to_start_is_started_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("robin.body.sound.AGAIN", 0.1)
    sd = PretendSound()
    card = SoundCard(sd, BOARD)
    sd.unsettled = 3
    sd.unplug()
    until(lambda: card.trouble == "not ready")
    sd.there = True
    until(lambda: card.read() is not None)
    assert not sd.unsettled and not card.trouble
    card.close()


@pytest.mark.parametrize(
    ("hertz", "comes_through"), [(300, True), (6000, True), (8600, False)]
)
def test_what_is_too_high_isnt_folded_into_speech(
    hertz: int, comes_through: bool
) -> None:
    t = np.arange(48000) / 48000
    wave = (10000 * np.sin(2 * math.pi * hertz * t)).astype("<i2")
    thinner = Thinner(48000)
    out = b"".join(thinner.thin(x) for x in np.split(wave, 50))
    assert len(out) == 2 * RATE
    level = loudness(out[1000:]) * 32768 / (10000 / math.sqrt(2))
    assert level == pytest.approx(1, 0.05) if comes_through else level < 0.01


def test_talking_is_louder_than_the_room() -> None:
    def hum(top: int) -> bytes:
        return array("h", (round(top * math.sin(i / 5)) for i in range(320))).tobytes()

    talking = Talking()
    assert not any([talking.hears(hum(100)) for _ in range(100)])
    assert talking.hears(hum(3000))
    assert not talking.hears(hum(100))


# ---- the chip ----


class Core:
    """Instead of `usb.core`."""

    def __init__(self, *answers: bytes | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[tuple[int, ...]] = []
        self.found = 0

    def find(self, **which: Any) -> Core | None:
        assert (which["idVendor"], which["idProduct"]) == (0x2886, 0x1A)
        self.found += 1
        return self if self.answers else None

    def ctrl_transfer(self, *what: int) -> array[int]:
        self.asked.append(what)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return array("B", a)


def answer(angle: int, speech: int) -> bytes:
    return struct.pack("<BHH", 0, angle, speech)


def test_the_question_is_the_makers_own() -> None:
    core = Core(bytes([64, 0, 0, 0, 0]), answer(270, 1), answer(3, 0))
    ask = chip(core)
    assert ask() == (270, True)  # it wasn't ready the first time
    assert ask() == (3, False)
    assert core.asked[0][:5] == (0xC0, 0, 0x80 | 18, 20, 5)
    assert core.found == 1


def test_a_chip_that_went_is_looked_for_again() -> None:
    core = Core(OSError("gone"), answer(1, 1), b"\x05\0\0\0\0", answer(2, 1))
    ask = chip(core)
    for good in (False, True, False, True):
        if good:
            assert ask()[1]
        else:
            with pytest.raises(OSError):
                ask()
    assert core.found == 3
    with pytest.raises(OSError):
        chip(Core())()


def test_ahead_is_0_and_behind_looks_like_in_front() -> None:
    assert direction(90) == direction(270) == 0
    assert direction(0) == -90 and direction(180) == 90
    assert direction(120) == direction(240) == 30


def test_where_a_voice_came_from_is_the_middle_of_what_the_chip_said() -> None:
    now = [0.0]
    says: list[tuple[int, bool] | None] = []

    def ask() -> tuple[int, bool]:
        if (a := says.pop(0)) is None:
            raise OSError("no")
        return a

    c = Chip(ask, lambda: now[0])
    assert c.speech is None
    for a in [(100, True), (110, True), (90, False), (179, True), None, (999, True)]:
        says.append(a)
        c.look()
        now[0] += 0.05
    assert c.speech is True
    assert c.direction(0, 1) == 20  # of 10, 20 and 89
    assert c.direction(0.04, 0.06) == 20
    assert c.direction(5, 6) is None
    now[0] += Chip.OLD
    assert c.speech is None  # an old answer isn't believed


def test_a_moment_has_what_the_chip_had_just_said_and_never_what_came_later() -> None:
    now = [10.0]
    says: list[tuple[int, bool]] = [(100, True), (90, False), (999, True), (60, True)]
    c = Chip(lambda: says.pop(0), lambda: now[0])
    assert c.at(10) == (None, None)
    for _ in range(4):
        c.look()
        now[0] += 0.05
    assert c.at(9.99) == (None, None)
    assert c.at(10) == c.at(10.04) == (True, 10)
    assert c.at(10.06) == (False, None)  # nobody's speaking, so from nowhere
    assert c.at(10.11) == (True, None)  # an impossible angle
    assert c.at(10.3) == (True, -30)
    assert c.at(10.15 + Chip.LATE + 0.01) == (None, None)
