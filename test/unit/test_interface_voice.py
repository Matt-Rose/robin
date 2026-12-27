"""His voice, without its models: what's said and marked, and what the sound becomes."""

import numpy as np
import pytest
from interface_voice import RATE, Hum, sounds

from robin.body.wire import VOICE_RATE
from robin.interface.sounds import Sounds, Unsayable
from robin.interface.voice import (
    CHEST,
    EFFECTS,
    HIS,
    LIGHT,
    PLAIN,
    STRONG,
    VOICES,
    Samples,
    Stream,
    Voice,
    as_bytes,
    high_pass,
    named,
)


def db(click: Samples, hz: float) -> float:
    t = np.arange(len(click)) / VOICE_RATE
    size = abs(np.sum(click * np.exp(-2j * np.pi * hz * t)))
    return 20 * float(np.log10(size))


def through(sound: Samples, clicks: list[Samples], pieces: int = 1) -> Samples:
    stream = Stream(RATE, clicks)
    made = [stream.put(x) for x in np.array_split(sound, pieces)]
    return np.concatenate([*made, stream.end()])


# ---- no word is lost ----


def test_a_sentence_with_a_word_that_cant_be_said_makes_no_sound_at_all() -> None:
    maker = Hum()
    with pytest.raises(Unsayable):
        Voice(sounds(), maker, PLAIN).say("Good night Zebulon.")
    assert not maker.asked


def test_every_word_goes_to_the_model_a_name_as_an_adult_spelt_it() -> None:
    maker = Hum()
    voice = Voice(sounds({"Zebulon": "ˈzɛbjʊlən"}), maker, LIGHT)
    assert b"".join(voice.say("Good night Zebulon.").pieces)
    assert maker.asked == [("bˈɑː bˈɑː zˈɛbjʊlən.", LIGHT.steady)]


# ---- his name ----


@pytest.mark.parametrize(
    ("words", "before", "wakes"),
    [
        ("Hello Robin!", "", True),
        ("He said: hello, ROBIN.", "", True),
        ("Robin is here.", "Hello", True),
        ("Robin is here.", "Hello.", True),
        ("Good night.", "Hello Robin.", False),
        ("Hello Robinson.", "", True),  # it may be heard before the word is over
        ("Hello, I'm Robin.", "", False),
        ("Othello, Robin", "", False),
    ],
)
def test_what_wakes_him_is_found_in_the_words(
    words: str, before: str, wakes: bool
) -> None:
    assert named(words, before, sounds()) is wakes


def test_a_sentence_of_claudes_is_marked() -> None:
    voice = Voice(sounds(), Hum(), PLAIN)
    assert voice.say("He said hello, Robin.").named
    assert voice.say("Robin said so.", before="Hello.").named
    assert not voice.say("Good night.").named


@pytest.mark.parametrize(
    ("words", "before", "wakes"),
    [
        ("Hello, Robyn!", "", True),
        ("Robyn is here.", "He said hello.", True),
        ("Rob in here", "Hello", True),
        ("Robyn is here.", "", False),
        ("Is it so?", "Hello, Robyn!", False),  # that was marked already
        ("Robyn, hello.", "", False),
    ],
)
def test_and_so_is_whatever_sounds_like_it(
    words: str, before: str, wakes: bool
) -> None:
    known = {
        "hello": "həlˈQ", "robyn": "ɹˈɒbɪn", "rob": "ɹˈɒb", "in": "ɪn", "is": "ɪz",
        "here": "hˈɪə", "he": "hi", "said": "sˈɛd", "it": "ɪt", "so": "sˈQ",
    }  # fmt: skip
    say = Voice(Sounds(known, lambda _: ""), Hum(), PLAIN).say
    assert say(words, before).named is wakes


# ---- the sound ----


def test_the_pi_gets_16_bits_at_its_own_rate() -> None:
    sound = b"".join(Voice(sounds(), Hum(), PLAIN).say("Good night.").pieces)
    said = "bˈɑː bˈɑː."
    assert len(sound) / 2 / VOICE_RATE == pytest.approx(len(said) / 10, abs=0.05)
    assert VOICE_RATE == 48000


def test_the_note_stays_the_same_note() -> None:
    t = np.arange(RATE) / RATE
    out = through((0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), [])
    want = 0.5 * np.sin(2 * np.pi * 440 * np.arange(len(out)) / VOICE_RATE)
    assert np.abs(out - want)[200:-400].max() < 1e-3


def test_there_is_no_seam_between_pieces() -> None:
    noise = np.random.default_rng(1).normal(0, 0.05, 9000).astype(np.float32)
    clicks = [STRONG.click(), CHEST.as_heard()]
    assert np.allclose(through(noise, clicks), through(noise, clicks, 7), atol=1e-5)


def test_what_is_too_loud_is_rounded_off_and_never_wraps() -> None:
    loud = np.array([-3, -0.5, 0, 0.5, 3], np.float32).repeat(4000)
    made = np.frombuffer(as_bytes(through(loud, [])), "<i2") / 32768
    assert np.abs(made).max() <= 0.9
    assert made[3 * 8000 + 4000] == pytest.approx(0.5, abs=0.01)
    assert made[4 * 8000 + 4000] > 0.8


def test_his_chest_is_the_filter_that_hardware_calculated() -> None:
    chest = high_pass(CHEST.hz, CHEST.q)
    assert (CHEST.hz, CHEST.q) == (209, 0.77)
    assert db(chest, 209) == pytest.approx(20 * np.log10(0.77), abs=0.1)
    assert db(chest, 104.5) == pytest.approx(-12, abs=1)
    assert db(chest, 2000) == pytest.approx(0, abs=0.1)


def test_his_speaker_gets_a_little_lift_and_nothing_very_low() -> None:
    care = CHEST.care()
    assert 2 < db(care, 150) <= 6
    assert db(care, 60) < -6 and db(care, 30) < -18
    assert max(db(care, hz) for hz in range(50, 1000, 10)) <= 6
    assert db(care, 1000) == pytest.approx(0, abs=0.2)


def test_the_effect_colours_only_the_middle_and_is_over_at_once() -> None:
    assert len(PLAIN.click()) and not PLAIN.click()[1:].any()
    for effect in (LIGHT, STRONG):
        click = effect.click()
        assert abs(db(click, 80)) < 1 and abs(db(click, 7000)) < 1
        late = click[round(0.03 * VOICE_RATE) :]
        assert np.abs(late).max() < 1e-3  # an echo is heard from about 50 ms
    most = [
        max(abs(db(x.click(), hz)) for hz in range(300, 3000, 10))
        for x in (LIGHT, STRONG)
    ]
    assert 1 < most[0] < most[1] < 9
    assert 0 < LIGHT.steady < STRONG.steady < 1


def test_there_is_one_voice_and_it_exists() -> None:
    assert HIS.recipe is VOICES[HIS.voice]
    assert EFFECTS[HIS.effect.name] == HIS.effect
