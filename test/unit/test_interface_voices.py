"""Which voice qualifies, and the files that the owner listens to. Also what's in front
of the models of his voice, without them."""

import io
import json
import pickle
import shutil
import zipfile
from collections.abc import Mapping
from pathlib import Path

import interface_sim
import numpy as np
import pytest

from robin.body.wire import VOICE_RATE
from robin.interface import kokoro
from robin.interface.fetch import FILES, LISTENING, SPEAKING
from robin.interface.sounds import Sounds
from robin.interface.trials import voices as v
from robin.interface.trials.phones import missed
from robin.interface.voice import LIGHT, PLAIN, VOICES, Choice, Samples
from robin.interface.voice_models import CUT, cuts, split

FRAMES = kokoro.RATE // kokoro.FRAME  # in a second
NAMES = {"Tuppence": "ˈtʌpəns", "Xanthe": "ˈzænθi"}
KNOWN = Sounds(
    {"tuppens": "tˈʌpəns", "marsh": "mˈɑːʃ", "is": "ɪz", "here": "hˈɪə"},
    lambda word: "ˈb" + word[0].replace("x", "z") + "a",
    NAMES,
)


def tone(hz: float, size: float, seconds: float = 2) -> Samples:
    t = np.arange(round(seconds * VOICE_RATE)) / VOICE_RATE
    return (size * np.sin(2 * np.pi * hz * t)).astype(np.float32)


# ---- how loud ----


def test_loudness_is_what_the_standard_says() -> None:
    """ITU-R BS.1770: 997 Hz at full size, in one of two channels, is -3.01."""
    assert v.loudness(tone(997, 1)) == pytest.approx(-3.01, abs=0.05)
    assert v.loudness(tone(997, 0.1)) == pytest.approx(-23.01, abs=0.05)


def test_quiet_between_the_words_doesnt_count() -> None:
    loud = tone(997, 0.1)
    gaps = np.concatenate([loud, np.zeros(5 * VOICE_RATE, np.float32), loud])
    assert v.loudness(gaps) == pytest.approx(v.loudness(loud), abs=0.5)
    assert v.loudness(np.zeros(100, np.float32)) < -70


def test_every_voice_is_as_loud_as_the_next() -> None:
    made = v.evenly(lambda said: tone(500, 0.01 * len(said)), {"a": "xx", "b": "xxxx"})
    assert v.loudness(np.concatenate(list(made.values()))) == pytest.approx(
        v.LOUD, abs=0.01
    )
    # A sentence that he says more softly stays softer.
    assert np.abs(made["b"]).max() == pytest.approx(
        2 * np.abs(made["a"]).max(), rel=0.1
    )


# ---- does every word come back? ----


@pytest.mark.parametrize(
    ("said", "heard", "gone"),
    [
        ("Tuppence is here.", "Tuppens is here", set[int]()),  # spelt otherwise
        ("Tuppence is here.", "Tuppence is.", {2}),
        ("Tuppence is here.", "Xanthe is here", {0}),
        ("Is here.", "Is here, sir.", {1}),
        ("A flowerpot is here", "a flower pot is here", set[int]()),
        ("Since 1066.", "since ten sixty-six", set[int]()),
        ("", "", set[int]()),
    ],
)
def test_which_words_didnt_come_back(said: str, heard: str, gone: set[int]) -> None:
    assert v.lost(said, heard, KNOWN) == gone


@pytest.mark.parametrize(
    ("heard", "gone"),
    [
        ("z æ n θ i ɪ z h ɪ ə", []),
        ("z æ n s i ɪ z h ɪ ɹ", [0]),  # "Xancy"
        ("z æ n θ i ɪ z ɪ ə", [2]),
        ("z æ n t θ i ɪ z h ɪ ə", [0]),
        ("z æ n θ iː ɹ ɪ z h ɪ ə", []),  # an American's "r"
        ("z æ n θ i ɪ z s ɜː h ɪ ə", [1]),  # "is sir here"
        ("", [0, 1, 2]),
    ],
)
def test_which_words_lack_a_sound(heard: str, gone: list[int]) -> None:
    assert missed(["zˈanθi", "ɪz", "hˈɪə"], heard.split()) == gone


def test_a_gap_before_a_t_is_no_sound_that_could_be_missed() -> None:
    assert missed(["twˈɛnʔti", "kˈats"], "t w ɛ n t i k æ t s".split()) == []


def test_a_word_is_lost_only_if_neither_listener_heard_it() -> None:
    ears = v.Ears(lambda _: "Xancy is", lambda _: "z æ n θ i ɪ z".split(), KNOWN)
    heard = ears.hear("Xanthe is here.", tone(500, 0.1))
    assert heard.by_words == {"Xanthe", "here"} and heard.lost == {"here"}


def test_a_word_with_a_hyphen_is_listened_for_as_one() -> None:
    """Its halves are said otherwise by themselves."""
    known = Sounds({"grown-up": "ɡɹˈQnʌp", "grown": "ɡɹˈW", "up": "ˈuːp"}, str)
    ears = v.Ears(lambda _: "groan a", lambda _: "ɡ ɹ oʊ n ʌ p".split(), known)
    heard = ears.hear("Grown-up!", tone(500, 0.1))
    assert heard.by_words == {"Grown-up"} and not heard.lost


def test_the_sentence_isnt_heard_whole_if_nothing_was_heard() -> None:
    ears = v.Ears(lambda _: "", lambda _: [], KNOWN)
    assert ears.hear("Xanthe is here.", tone(500, 0.1)).lost


def test_in_time_is_19_times_in_20() -> None:
    quick, slow = v.Timed(0.2, 1, 2), v.Timed(0.5, 1, 2)
    assert v.in_time([quick] * 95 + [slow] * 5)
    assert not v.in_time([quick] * 94 + [slow] * 6)


# ---- what's said, and the files ----


def test_the_sentences_are_what_the_order_asks_for() -> None:
    what = v.sentences()
    assert len(what.hear) == 10 and next(iter(what.hear)) == "kind"
    assert {"joke", "explanation", "names"} <= set(what.hear)
    assert len(set(what.test)) == 50
    assert sum("-" in x for x in what.test) >= 8
    assert sum(any(n in x for n in what.names) for x in what.test) >= 10


def test_their_names_are_from_the_invented_household() -> None:
    assert {x.name for x in interface_sim.NAMES} & set(v.sentences().names)


def make(choice: Choice, through: bool) -> Mapping[str, Samples]:
    return {"kind": tone(500, 0.1, 0.1), "good night": tone(400, 0.1, 0.1)}


def test_the_files_and_what_an_earlier_run_left(tmp_path: Path) -> None:
    words = {"kind": "There, there.", "good night": "Good night."}
    offered = [Choice("a", PLAIN), Choice("a", LIGHT)]

    def shrink(wav: Path, out: Path) -> None:
        shutil.copy(wav, out)

    (tmp_path / "mine.m4a").write_bytes(b"")
    made = v.files(tmp_path, offered, make, words, shrink)
    assert json.loads((tmp_path / v.INDEX).read_text()) == made
    assert [(x["sentence"], x["filter"]) for x in made[:4]] == [
        ("kind", "plain"),
        ("kind", "chest"),
        ("good night", "plain"),
        ("good night", "chest"),
    ]
    assert len({x["file"] for x in made}) == 8
    v.files(tmp_path, offered[:1], make, words, shrink)
    there = {x.name for x in tmp_path.iterdir()}
    assert len(there) == 4 + 2 and "mine.m4a" in there


def test_what_is_offered_can_be_heard_in_20_minutes() -> None:
    assert len(v.OFFERED) == len(set(v.OFFERED)) <= 6
    assert {x.voice for x in v.OFFERED} <= set(VOICES)


# ---- before the model ----


def test_every_file_of_a_model_is_one_version_and_known() -> None:
    for f in (*FILES, *SPEAKING, *LISTENING):
        assert f.url.startswith("https://") and len(f.sha256) == 64
        assert "/main/" not in f.url and "/master/" not in f.url
    names = {f.name for f in SPEAKING}
    for recipe in VOICES.values():
        assert {f"{name}.pt" for name, _ in recipe.of} <= names


def test_a_models_file_cant_run_anything(tmp_path: Path) -> None:
    path = tmp_path / "x.pth"
    with zipfile.ZipFile(path, "w") as f:
        f.writestr("x/data.pkl", pickle.dumps(io.StringIO))
    with pytest.raises(pickle.UnpicklingError):
        kokoro.read(path)


def test_a_long_text_is_split_at_a_pause_and_nothing_is_lost() -> None:
    sounds = "aaa bbb, ccc ddd eee fff ggg."
    parts = split(sounds, 12)
    assert parts[0] == "aaa bbb," and " ".join(parts) == sounds
    assert all(len(x) <= 12 for x in parts)
    assert "".join(split("a" * 30, 12)) == "a" * 30
    assert split("aaa.", 12) == ["aaa."]


def test_a_sentence_is_cut_where_its_quietest() -> None:
    def loud(seconds: float, *quiet: float) -> Samples:
        out = np.ones(round(seconds * FRAMES) * 2, np.float32)
        for at in quiet:
            out[round(at * FRAMES) * 2 :][: FRAMES // 5 * 2] = 0
        return out

    assert cuts(loud(2)) == []
    [cut] = cuts(loud(5, 1.5))
    assert 1.5 <= cut / FRAMES <= 1.7
    first, second = cuts(loud(12, 0.2, 1.5, 7))  # 0.2 is too soon to be worth it
    assert 1.5 <= first / FRAMES <= 1.7 and 7 <= second / FRAMES <= 7.2


def test_the_next_piece_is_always_ready_in_time() -> None:
    """At its slowest here, a second of sound took 0.1 s to make."""
    long = cuts(np.ones(60 * FRAMES * 2, np.float32))
    pieces = np.diff([0, *long, 60 * FRAMES]) / FRAMES
    assert pieces[0] >= CUT[0]
    assert 0.1 * pieces[1:].max() < CUT[0]
