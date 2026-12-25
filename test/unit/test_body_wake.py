"""His ears: nothing from before his name gets out, whatever happens around them."""

import random
import time
from collections import deque

import pytest
from body_sim import World

from robin.body.main import Heard
from robin.body.wake import BACK, MOST, STUCK, Ears
from robin.body.wire import (
    PIECE,
    Said,
    Sound,
    Speak,
    SpeakEnd,
    Speaking,
    Trouble,
    Voice,
    Woken,
)


class Room:
    """Sound whose bytes say nothing: only when it was taken matters."""

    def __init__(self) -> None:
        self.now = 100.0
        self.here = True
        self.score = 0.0  # what the wake word program says of the next piece
        self.resets = 0
        self.told: bool | None = True  # the chip: is that speech?
        self.where: float | None = 25.0
        self.asked = (0.0, 0.0)
        self.broken = False
        self._new: deque[Sound] = deque()
        self.ears = Ears(self, self, self, lambda: self.now)

    def add(self) -> None:
        self._new.append(Sound(bytes(640), self.now))

    # the card
    def read(self) -> list[Sound] | None:
        found = list(self._new)
        self._new.clear()
        return found if self.here else None

    # the program
    def feed(self, data: bytes, /) -> float:
        if self.broken:
            raise ValueError("a fault in the model")
        score, self.score = self.score, 0
        return score

    def reset(self) -> None:
        self.resets += 1

    # the chip
    @property
    def speech(self) -> bool | None:
        return self.told

    def direction(self, since: float, until: float, /) -> float | None:
        self.asked = since, until
        return self.where

    def at(self, when: float, /) -> tuple[bool | None, float | None]:
        return self.told, when if self.told else None  # so that it can be recognised

    def pass_(self, seconds: float) -> None:
        for _ in range(round(seconds / PIECE)):
            self.add()
            self.now += PIECE
            self.ears.work()

    def name(self) -> float:
        """The program is sure now. When does he take it that his name ended?"""
        self.score = 0.9
        self.pass_(PIECE)
        return self.now - BACK

    def hear(self, awake: bool) -> Heard:
        heard = self.ears.read(awake)
        assert heard is not None
        return heard


def test_what_came_after_his_name_is_given_and_nothing_before() -> None:
    room = Room()
    room.pass_(5)
    assert room.hear(awake=False).sound == []
    ended = room.name()
    heard = room.hear(awake=False)
    assert heard.name == pytest.approx(ended) and heard.score == 0.9
    assert heard.direction == 25
    assert room.asked[0] < ended < room.asked[1]
    assert len(heard.sound) == round(BACK / PIECE)
    assert min(p.taken for p in heard.sound) >= ended - 1e-9
    room.pass_(0.1)
    later = room.hear(awake=True)
    assert len(later.sound) == 5 and later.name is None  # and it goes on
    assert later.sound[0].taken > heard.sound[-1].taken


def test_being_told_that_hes_awake_opens_nothing() -> None:
    room = Room()
    room.pass_(1)
    assert room.hear(awake=True).sound == []


def test_wrongly_told_that_hes_awake_they_still_start_from_his_name() -> None:
    room = Room()
    room.pass_(1)
    ended = room.name()
    heard = room.hear(awake=True)  # but nobody had called him yet
    assert heard.sound and min(p.taken for p in heard.sound) >= ended - 1e-9


def test_a_name_that_wakes_nobody_closes_them_again() -> None:
    room = Room()
    room.name()
    assert room.hear(awake=False).sound
    room.pass_(0.2)
    assert room.hear(awake=False).sound == []  # the Mac was away, or he said it himself
    room.pass_(0.2)
    assert room.hear(awake=True).sound == []


@pytest.mark.parametrize("seed", range(300))
def test_whatever_happens_nothing_from_before_his_name_gets_out(seed: int) -> None:
    r = random.Random(seed)
    room = Room()
    awake, opened = False, float("inf")  # and since when may he give any
    for _ in range(300):
        match r.choice(["pass", "pass", "read", "read", "name", "sleep", "gone"]):
            case "pass":
                room.pass_(r.choice([PIECE, 0.1, 0.5]))
            case "name":
                room.name()
            case "sleep":
                awake = False
            case "gone" if r.random() < 0.2:
                room.here = not room.here
                room.ears.work()
            case _:
                pass
        if r.random() < 0.3:
            continue  # the loop is held up, and things pile up
        heard = room.ears.read(awake)
        if heard is None:
            awake, opened = False, float("inf")
            continue
        if not awake:  # only a name can open them, and only from there on
            opened = heard.name or float("inf")
        if heard.name is not None:
            opened = min(opened, heard.name)
            awake = r.random() < 0.8  # or the Mac was away
        assert all(p.taken >= opened - 1e-9 for p in heard.sound)
        assert heard.sound == sorted(heard.sound, key=lambda p: p.taken)


def test_called_just_after_he_slept_he_gives_nothing_of_what_was_between() -> None:
    room = Room()
    room.name()
    room.hear(awake=True)
    room.pass_(2)  # the loop is held up. He has been told to sleep, and people talk
    ended = room.name()
    heard = room.hear(awake=False)
    assert heard.name == pytest.approx(ended)
    assert min(p.taken for p in heard.sound) >= ended - 1e-9


def test_little_is_kept_while_he_isnt_called() -> None:
    room = Room()
    room.pass_(10)
    kept = room.ears._kept  # pyright: ignore[reportPrivateUsage]
    assert len(kept) <= BACK / PIECE + 1
    room.name()
    room.pass_(10)  # and nobody fetches it
    assert len(kept) <= MOST / PIECE + 1
    room.here = False
    room.ears.work()
    assert not kept


def test_he_never_goes_back_to_before_his_name() -> None:
    quickest = 0.57  # s: the quickest of the Mac's voices to say "Hello Robin"
    early = 0.1  # s before its end that the program might be sure. It was 0.02 at most
    assert BACK + early < quickest


def test_the_mac_is_told_that_the_sound_chip_is_silent() -> None:
    w = World()
    w.run(500)
    w.microphones.trouble = {"sound chip": "no answer"}
    w.run(100)
    w.microphones.trouble = {}
    w.run(100)
    told = [t for t in w.got(Trouble) if t.part == "sound chip"]
    assert told == [Trouble("sound chip", "no answer"), Trouble("sound chip", "")]


def test_after_his_name_the_program_starts_afresh() -> None:
    room = Room()
    room.name()
    assert room.resets == 1  # or it would be as sure of the next piece
    assert room.hear(awake=False).name
    room.pass_(0.1)
    heard = room.hear(awake=True)
    assert heard.sound and heard.name is None
    room.name()  # he may be called while he's awake
    assert room.hear(awake=True).name


def test_without_the_card_hes_deaf_and_forgets() -> None:
    room = Room()
    room.name()
    room.here = False
    room.ears.work()
    assert room.ears.read(True) is None
    room.here = True
    room.pass_(0.1)
    heard = room.hear(awake=True)
    assert heard.name is None and heard.sound == []


def test_if_the_thread_hangs_hes_deaf_and_not_only_quiet() -> None:
    room = Room()
    assert room.ears.read(False) is None  # it hasn't begun
    room.name()
    room.now += STUCK + 0.1
    assert room.ears.read(True) is None
    room.pass_(0.1)
    assert room.hear(awake=True).sound == []


def test_a_fault_in_the_program_makes_him_deaf_and_it_is_tried_again(
    capsys: pytest.CaptureFixture[str],
) -> None:
    room = Room()
    ears = Ears(room, room, sure=0.5)
    ears.start()
    end = time.monotonic() + 5
    while ears.read(False) is None:
        assert time.monotonic() < end
        time.sleep(0.01)
    room.broken = True
    while ears.read(False) is not None:
        room.add()
        assert time.monotonic() < end
        time.sleep(0.01)
    room.broken = False
    while ears.read(False) is None:
        assert time.monotonic() < end
        time.sleep(0.01)
    ears.close()
    assert "a fault in the model" in capsys.readouterr().out


def test_a_chip_that_doesnt_answer_is_told_and_loudness_has_to_do() -> None:
    room = Room()
    room.pass_(0.1)
    assert room.hear(awake=False).speech
    room.told = False
    assert not room.hear(awake=False).speech
    room.told = room.where = None
    room.pass_(0.1)
    heard = room.hear(awake=False)
    assert heard.trouble == {"sound chip": "no answer"} and not heard.speech


def test_each_piece_carries_what_the_chip_said_as_it_ended() -> None:
    room = Room()
    room.name()
    room.pass_(0.1)
    room.told = False
    room.pass_(0.1)
    room.told = None
    room.pass_(0.1)
    sound = room.hear(awake=True).sound
    assert {p.speech for p in sound} == {True, False, None}
    for p in sound:
        assert p.direction == (pytest.approx(p.taken + PIECE) if p.speech else None)
    assert len(sound) >= 15  # and those without an answer are given too


# ---- his own name, said by himself ----


def says(w: World, named: bool) -> None:
    w.mac.say(Speak(1, None, named))
    for _ in range(50):
        w.mac.say(Voice(bytes(1920)))
    w.mac.say(SpeakEnd())
    w.run(500)


def test_he_doesnt_wake_or_stop_himself_by_saying_his_name() -> None:
    w = World()
    w.run(500)
    says(w, named=True)
    w.say_name(0.2)
    w.run(300)
    assert w.got(Woken) == []
    assert [s.what for s in w.got(Speaking)] == [Said.STARTED]  # still talking
    w.run(1000)
    w.say_name()  # somebody else's, when he has finished
    w.run(500)
    assert len(w.got(Woken)) == 1


def test_a_sentence_that_never_ends_doesnt_make_him_deaf_to_his_name() -> None:
    w = World()
    w.run(500)
    w.mac.say(Speak(1, None, True))
    for _ in range(25):
        w.mac.say(Voice(bytes(1920)))
    w.run(3000)  # the Mac's speech service has failed, and he's silent
    w.say_name()
    w.run(500)
    assert len(w.got(Woken)) == 1


def test_a_sentence_without_his_name_is_stopped_by_it() -> None:
    w = World()
    w.run(500)
    says(w, named=False)
    w.say_name()
    w.run(500)
    assert len(w.got(Woken)) == 1
    assert [s.what for s in w.got(Speaking)] == [Said.STARTED, Said.STOPPED]
