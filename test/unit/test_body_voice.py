"""His voice: when it starts, what the Mac is told, and what stops it."""

import math
from array import array

import pytest
from body_sim import World
from speaker_sim import SimSpeaker

from robin.body.attention import State
from robin.body.voice import FULL, MOST, READY, Mouth, loudness
from robin.body.wire import (
    VOICE_RATE,
    Channel,
    Hush,
    Said,
    Sound,
    Speak,
    SpeakEnd,
    Speaking,
    Voice,
    Woken,
    encode,
)


def tone(seconds: float, loud: float = FULL) -> bytes:
    """A steady hum. `loud` is its average, as loudness() measures it."""
    top = loud * math.sqrt(2) * 32767
    n = round(seconds * VOICE_RATE)
    return array("h", (round(top * math.sin(i / 20)) for i in range(n))).tobytes()


def send(w: World, data: bytes) -> None:
    """All at once, in pieces of 20 ms, as the Mac may."""
    for i in range(0, len(data), 1920):
        w.mac.say(Voice(data[i : i + 1920]))


def say(w: World, number: int, data: bytes, answers: float | None = None) -> None:
    w.mac.say(Speak(number, answers, False))
    send(w, data)
    w.mac.say(SpeakEnd())


def told(w: World) -> list[tuple[int, Said]]:
    return [(s.number, s.what) for s in w.got(Speaking)]


def test_he_says_all_of_it_once_and_the_mac_hears_when() -> None:
    w = World()
    w.wake()
    data = tone(0.5)
    say(w, 7, data)
    w.run(1000)
    assert w.speaker.heard == data
    assert told(w) == [(7, Said.STARTED), (7, Said.ENDED)]
    assert w.got(Speaking)[-1].played == pytest.approx(0.5)


def test_the_delay_is_from_the_end_of_the_question_to_the_first_sound() -> None:
    w = World()
    w.wake()
    asked = w.clock()
    w.run(800)
    given = w.clock()
    say(w, 1, tone(0.3), answers=asked)
    w.run(600)
    delay = w.got(Speaking)[0].delay
    assert delay is not None
    # The network's 3 ms, at most a tick to notice, and the speaker's own 40.
    late = delay - (given - asked)
    assert 0.043 <= late <= 0.043 + 0.012


def test_he_can_speak_while_asleep_and_nothing_leaves() -> None:
    w = World()
    w.run(500)
    say(w, 1, tone(0.3))
    w.run(600)
    assert told(w) == [(1, Said.STARTED), (1, Said.ENDED)]
    assert w.body.attention.state is State.ASLEEP
    assert not w.left and not w.wrong


def test_he_waits_for_a_little_of_it_before_he_starts() -> None:
    w = World()
    w.wake()
    piece = tone(0.02)
    w.mac.say(Speak(1, None, False))
    for _ in range(round(READY / 0.02) - 1):
        w.mac.say(Voice(piece))
    w.run(200)
    assert w.speaker.heard == b""
    w.mac.say(Voice(piece))
    w.run(200)
    assert w.speaker.heard == piece * round(READY / 0.02)
    # It has run out. So he waits again, but not for more than there will be.
    w.mac.say(Voice(piece))
    w.run(100)
    assert len(w.speaker.heard) == len(piece) * round(READY / 0.02)
    w.mac.say(SpeakEnd())
    w.run(200)
    assert len(w.speaker.heard) == len(piece) * (round(READY / 0.02) + 1)
    assert told(w) == [(1, Said.STARTED), (1, Said.ENDED)]


def test_one_sentence_follows_another_without_a_gap() -> None:
    w = World()
    w.wake()
    say(w, 1, tone(0.4))
    say(w, 2, tone(0.4), answers=w.clock())
    w.run(1200)
    order = [(1, Said.STARTED), (1, Said.ENDED), (2, Said.STARTED), (2, Said.ENDED)]
    assert sorted(told(w)) == sorted(order)
    delay = w.got(Speaking)[-2].delay
    assert delay == pytest.approx(0.4 + 0.045, abs=0.02)


def test_the_end_of_a_sentence_doesnt_wait_for_the_next() -> None:
    w = World()
    w.wake()
    w.mac.say(Speak(1, None, False))
    send(w, tone(0.1))
    w.run(300)  # it has run out
    send(w, tone(0.02))
    w.mac.say(SpeakEnd())
    w.mac.say(Speak(2, None, False))
    w.run(300)
    assert told(w) == [(1, Said.STARTED), (1, Said.ENDED)]
    assert w.speaker.heard == tone(0.1) + tone(0.02)


def test_what_the_mac_says_as_soon_as_he_calls_is_all_said() -> None:
    """The two connections are welcomed at different moments."""
    w = World()
    while not all(p.ready for p in w.pipes) or not w.pipes:
        w.step()
    talk = next(p for p in w.pipes if p.channel is Channel.TALK)
    other = next(p for p in w.pipes if p.channel is not Channel.TALK)
    receive = other.receive
    other.receive = lambda: b""  # pyright: ignore[reportAttributeAccessIssue]
    w.run(50)
    assert not w.body.gate.connected
    talk.reply(encode(Speak(1, None, False)))
    talk.reply(encode(Voice(tone(0.1))))
    w.run(100)
    other.receive = receive  # pyright: ignore[reportAttributeAccessIssue]
    w.run(20)
    assert w.body.gate.connected
    send(w, tone(0.3))
    w.mac.say(SpeakEnd())
    w.run(600)
    assert w.speaker.heard == tone(0.1) + tone(0.3)
    assert told(w) == [(1, Said.STARTED), (1, Said.ENDED)]


def test_the_mac_hears_his_name_though_hes_awake_and_silent() -> None:
    """Between two sentences there's nothing to stop. Only the Mac can stop the next."""
    w = World()
    w.wake()
    assert len(w.got(Woken)) == 1
    say(w, 1, tone(0.1))
    w.run(400)
    w.say_name(0.1)
    w.run(200)
    assert len(w.got(Woken)) == 2


def test_a_new_mac_isnt_told_about_the_last_ones_sentences() -> None:
    w = World()
    w.wake()
    say(w, 1, tone(4))
    w.run(200)
    for pipe in w.pipes:
        pipe.closed = "reset"
    w.run(1500)
    assert w.body.gate.connected
    w.mac.heard.clear()
    say(w, 1, tone(0.2))
    w.run(2000)
    assert told(w) == []  # the old one is still being said
    w.run(1000)
    assert told(w) == [(1, Said.STARTED), (1, Said.ENDED)]
    assert w.speaker.heard == tone(4) + tone(0.2)


@pytest.mark.parametrize("how", ["his name", "hush", "microphones", "speaker"])
def test_he_stops_at_once(how: str) -> None:
    w = World()
    w.wake()
    say(w, 1, tone(3))
    say(w, 2, tone(3))
    w.run(1000)
    if how == "his name":
        w.say_name(0)
    elif how == "hush":
        w.mac.say(Hush())
    elif how == "microphones":
        w.microphones.here = False
    else:
        w.speaker.here = False
    w.run(30)
    if how != "speaker":  # one that's gone can't say where it stopped
        assert len(w.speaker.heard) / 2 / VOICE_RATE == pytest.approx(0.97, abs=0.03)
    assert told(w) == [(1, Said.STARTED), (1, Said.STOPPED), (2, Said.STOPPED)]
    assert w.got(Speaking)[1].played == pytest.approx(0.97, abs=0.03)
    assert w.got(Speaking)[2].played == 0
    assert w.head.get("t") and not w.wrong


def test_the_rest_of_a_stopped_sentence_is_never_said() -> None:
    w = World()
    w.wake()
    w.mac.say(Speak(1, None, False))
    send(w, tone(0.2))
    w.run(100)
    w.mac.say(Hush())
    send(w, tone(1))
    w.mac.say(SpeakEnd())
    w.run(50)
    before = w.speaker.heard
    say(w, 2, b"\1\0" * 960)
    w.run(300)
    assert w.speaker.heard == before + b"\1\0" * 960
    assert told(w)[-1] == (2, Said.ENDED)


def test_when_the_mac_goes_he_finishes_what_has_come() -> None:
    w = World()
    w.wake()
    w.mac.say(Speak(1, None, False))
    send(w, tone(1))
    w.run(1300)  # it has run out, and he's waiting for more
    send(w, tone(0.01))
    w.run(100)
    assert w.speaker.heard == tone(1)
    w.net.stalled = True
    w.run(2000)
    assert not w.body.gate.connected
    assert w.speaker.heard == tone(1) + tone(0.01)
    w.net.stalled = False
    w.run(4000)
    w.say_name()
    w.run(700)
    assert not w.got(Sound)[-1].while_speaking  # it isn't still waiting for the rest


def test_more_than_he_could_ever_say_is_given_up() -> None:
    w = World()
    w.wake()
    w.mac.say(Speak(1, None, False))
    second = Voice(bytes(VOICE_RATE))  # half a second, in fact
    for _ in range(round(MOST * 2) + 1):
        w.mac.say(second)
    w.run(300)
    assert told(w)[-1] == (1, Said.STOPPED)
    assert w.speaker.played() == 0


def test_sound_with_his_own_voice_in_it_is_marked() -> None:
    w = World()
    w.wake()
    start = w.clock()
    say(w, 1, tone(1))
    w.run(1500)
    for s in w.got(Sound):
        middle = s.taken + 0.01
        if middle < start or middle > start + 1.1:
            assert not s.while_speaking, s.taken - start
        elif start + 0.06 < middle < start + 1.03:
            assert s.while_speaking, s.taken - start


def test_his_mouth_follows_how_loud_he_is() -> None:
    w = World()
    w.run(500)

    def lit() -> int:
        return sum(sum(x) for x in w.head.mouth)

    say(w, 1, tone(0.5, FULL) + tone(0.5, FULL / 10) + tone(0.5, 0))
    w.run(400)
    loud = lit()
    w.run(500)
    quiet = lit()
    w.run(450)
    assert loud > 3 * quiet > 0
    assert lit() == 0
    assert not w.wrong


def test_what_the_last_mac_never_heard_isnt_kept_for_the_next() -> None:
    now = [0.0]
    mouth = Mouth(SimSpeaker(lambda: now[0], late=0), lambda: now[0])
    mouth.speak(1, None, False)
    mouth.add(tone(0.2))
    mouth.tick()
    now[0] = 0.1
    mouth.tick()
    mouth.alone()
    assert mouth.news() == []


def test_loudness_is_a_part_of_the_loudest() -> None:
    assert loudness(b"") == 0
    assert loudness(b"\xff\x7f" * 100) == pytest.approx(1, abs=0.001)
    assert loudness(tone(0.5, 0.1)) == pytest.approx(0.1, rel=0.02)
