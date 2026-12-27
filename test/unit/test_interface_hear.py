"""The judge of his hearing, and what's fetched and made up for it."""

import hashlib
import io
import tomllib
import wave
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from interface_ears import WORD, Ears, quiet

from robin.between import Called
from robin.body.wire import RATE
from robin.interface.fetch import FILES, File, Wrong, fetch
from robin.interface.hearing import LOOK, UNFINISHED, Hearing, Models, Samples
from robin.interface.trials import hear, made_up
from robin.interface.trials.hear import (
    Bad,
    Heard,
    Recording,
    Rulings,
    ends,
    listen,
    one,
    read,
    read_list,
    report,
    same,
    write_list,
)
from robin.shared.places import ROOT

NAMES = ["Marigold", "Tuppence"]


@pytest.fixture
def ears() -> Ears:
    return Ears(ends=["fish", "salt"])


def recorded(
    folder: Path, sounds: dict[str, tuple[str, Samples]], made: bool = False
) -> Path:
    """A folder of recordings, as a person would make one."""
    for kind in (*hear.KINDS, "nothing"):
        (folder / kind).mkdir(parents=True, exist_ok=True)
    for file, (_, sound) in sounds.items():
        made_up.write(folder / file, sound)
    listed = [Recording(f, said) for f, (said, _) in sounds.items() if said]
    write_list(folder, listed, made)
    return folder


# ---- is it the same? ----


@pytest.mark.parametrize(
    ("said", "heard"),
    [
        ("What's nineteen plus twenty-four?", "What's 19 plus 24?"),
        ("Um, my favourite colour is grey.", "my favorite color is gray"),
        ("It cost one hundred and one pounds", "It cost 101 pounds"),
        ("They're late, and I can't wait.", "They are late and I cannot wait"),
        ("under the flowerpot", "under the flower pot"),
        ("OK, goodnight.", "Okay. Good night."),
        ("I don\N{RIGHT SINGLE QUOTATION MARK}t", "I don't"),
    ],
)
def test_the_same_words_spelt_differently(said: str, heard: str) -> None:
    assert same(said, heard)


@pytest.mark.parametrize(
    ("said", "heard"),
    [
        ("I do want it.", "I don't want it."),
        ("Not that one.", "Not this one."),
        ("Three of them", "13 of them"),
        ("Where's Tuppence?", "Where's tuppens?"),
        ("Yes.", ""),
    ],
)
def test_a_word_that_differs_is_never_passed_over(said: str, heard: str) -> None:
    assert not same(said, heard)


def test_a_person_rules_on_the_rest_and_is_asked_once(tmp_path: Path) -> None:
    path = tmp_path / "ruled.jsonl"
    h = Heard(
        Recording("adults/1.wav", "It's raining"), "It is raining", False, False, 0
    )
    rulings = Rulings(path)
    assert rulings.of(h) is None
    rulings.rule(h, True)
    assert Rulings(path).of(h) is True
    other = Heard(h.recording, "It is training", False, False, 0)
    assert Rulings(path).of(other) is None  # it said yes to those words, and no others


# ---- recordings ----


def test_a_recording_at_48_kHz_loses_only_what_he_cant_hear(tmp_path: Path) -> None:
    t = np.arange(48000) / 48000
    low, high = np.sin(2 * np.pi * 1000 * t), np.sin(2 * np.pi * 15000 * t)
    path = tmp_path / "x.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)  # the right one is only noise
        w.setsampwidth(2)
        w.setframerate(48000)
        both = np.stack([(low + high) * 8000, np.full(48000, 9999.0)], axis=1)
        w.writeframes(both.astype("<i2").tobytes())
    got = read(path)
    want = np.sin(2 * np.pi * 1000 * np.arange(RATE) / RATE) * 8000 / 32768
    assert len(got) == RATE and np.abs(got - want)[50:-50].max() < 0.01


def test_where_a_sentence_ends_in_a_room_with_a_noise_in_it() -> None:
    rng = np.random.default_rng(1)
    room = rng.uniform(-0.01, 0.01, 3 * RATE).astype(np.float32)
    room[RATE : 2 * RATE] += 0.2
    assert ends(room) == pytest.approx(2, abs=0.02)
    with pytest.raises(Bad):
        ends(quiet(2))


def test_the_list_must_match_the_recordings(tmp_path: Path, ears: Ears) -> None:
    folder = recorded(tmp_path, {"adults/1.wav": ("cats", ears.say("cats"))})
    found, made = read_list(folder)
    assert found == [Recording("adults/1.wav", "cats")] and made is False
    made_up.write(folder / "children/2.wav", ears.say("cats"))
    with pytest.raises(Bad, match="isn't in"):
        read_list(folder)
    (folder / "children/2.wav").unlink()
    (folder / "adults/1.wav").unlink()
    with pytest.raises(Bad, match="not there"):
        read_list(folder)
    write_list(folder, [Recording("../1.wav", "cats")], False)
    with pytest.raises(Bad, match="wrong about"):
        read_list(folder)
    (folder / "said.toml").write_text("sentences = 3")
    with pytest.raises(Bad):
        read_list(folder)


def test_recordings_never_come_into_this_repository() -> None:
    with pytest.raises(Bad):
        hear.outside(ROOT / "agent" / "recordings")


# ---- listening ----


def test_the_delay_is_from_the_last_word_to_the_text(
    tmp_path: Path, ears: Ears
) -> None:
    sound = np.concatenate([quiet(1), ears.say("cats like fish"), quiet(0.1)])
    folder = recorded(tmp_path, {"adults/1.wav": ("cats like fish", sound)})
    [r], _ = read_list(folder)
    h = one(Hearing(ears.models, []), folder, r)
    assert h.words == "cats like fish" and not h.cut and not h.early
    assert LOOK - 0.02 <= h.delay <= LOOK + 0.2


def test_time_that_the_models_take_is_counted(ears: Ears) -> None:
    """Sound that arrives while he's busy waits, and so does what comes of it."""
    import time

    def slow(sound: Samples) -> str:
        time.sleep(0.3)
        return ears.text(sound)

    models = Models(ears.speech, ears.forget, slow, ears.whole)
    sound = np.concatenate([ears.say("fish"), quiet(0.6)])
    for live in (False, True):
        [(said, when)] = listen(Hearing(models, []), sound, live)
        assert said.ended + LOOK + 0.3 <= when <= said.ended + LOOK + 0.5


@pytest.mark.parametrize(
    ("words", "pause", "cut", "early"),
    [
        ("we like fish | and salt", 0.7, False, True),  # taken back in time
        ("we like | fish", 0.7, False, False),
        ("we like fish | and salt", 1.4, True, True),
        ("we like | fish", 1.4, True, True),
    ],
)
def test_cutting_in(
    tmp_path: Path, ears: Ears, words: str, pause: float, cut: bool, early: bool
) -> None:
    a, b = words.split("|")
    sound = np.concatenate([ears.say(a), quiet(pause), ears.say(b)])
    end = len(sound) / RATE
    made_up.write(tmp_path / "1.wav", sound)
    r = Recording("1.wav", " ".join((a + b).split()), pause, end)
    h = one(Hearing(ears.models, []), tmp_path, r)
    assert (h.cut, h.early, h.words) == (cut, early, r.said)
    assert UNFINISHED > 0.7 > LOOK  # or this test shows nothing


# ---- what it comes to ----


def many(
    kind: str,
    n: int = 50,
    words: str = "Is Marigold in?",
    pause: float | None = 0.5,
    **other: float | bool,
) -> list[Heard]:
    r = Recording(f"{kind}/1.wav", "Is Marigold in?", pause)
    how = {"cut": False, "early": False, "delay": 0.4} | other
    return [Heard(r, words, **how) for _ in range(n)]  # pyright: ignore[reportArgumentType]


ADULTS, NONE = many("adults"), (600, 0)
GOOD = [*ADULTS, *many("children")]


@pytest.mark.parametrize(
    ("heard", "nothing", "good"),
    [
        (GOOD, (700, 0), True),
        # Each kind by itself: 94 in 100 here, but only 44 of the children's 50.
        ([*ADULTS, *many("children", 44), *many("children", 6, "In?")], NONE, False),
        ([*ADULTS, *many("children", 45), *many("children", 5, "In?")], NONE, True),
        ([*many("adults", 44), *many("adults", 6, "In?"), *GOOD[50:]], NONE, False),
        ([*GOOD, *many("adults", 12, cut=True)], NONE, False),
        ([*GOOD, *many("adults", 11, cut=True)], NONE, True),
        ([*GOOD, *many("adults", 50, early=True)], NONE, True),
        ([*GOOD, *many("adults", 6, delay=0.7)], NONE, False),
        ([*GOOD, *many("adults", 5, delay=0.7)], NONE, True),
        (GOOD, (700, 1), False),
        (many("adults", 200), NONE, False),  # no children
        ([*ADULTS, *many("children", 49)], NONE, False),
    ],
)
def test_the_bar(
    tmp_path: Path, heard: Sequence[Heard], nothing: tuple[float, int], good: bool
) -> None:
    rulings = Rulings(tmp_path / "none")
    assert report(heard, nothing, NAMES, rulings, False)[1] is good


@pytest.mark.parametrize(("cut", "good"), [(10, True), (11, False)])
def test_cutting_in_counts_when_nobody_noted_the_pauses(
    tmp_path: Path, cut: int, good: bool
) -> None:
    """As in every real recording. Then it's one in ten of them all."""
    heard = [
        *many("children", pause=None),
        *many("adults", 50 - cut, pause=None),
        *many("adults", cut, pause=None, cut=True),
    ]
    assert report(heard, NONE, NAMES, Rulings(tmp_path / "none"), False)[1] is good


@pytest.mark.parametrize(
    ("heard", "nothing", "made", "some", "untried"),
    [
        (GOOD, NONE, False, False, ""),
        (ADULTS, NONE, True, False, ""),  # no made-up voice is a child's
        (ADULTS, NONE, False, False, "50 sentences in children/"),
        (GOOD, (0, 0), False, False, "10 minutes of nothing/"),
        (GOOD, (599, 0), False, False, "10 minutes of nothing/"),
        (ADULTS, (0, 0), True, False, "10 minutes of nothing/"),
        ([], NONE, True, False, "50 sentences in adults/"),
        (GOOD, NONE, False, True, "the rest of the sentences"),
        (ADULTS, NONE, True, True, "the rest of the sentences"),
    ],
)
def test_what_wasnt_tried_is_said_and_isnt_a_pass(
    tmp_path: Path,
    heard: Sequence[Heard],
    nothing: tuple[float, int],
    made: bool,
    some: bool,
    untried: str,
) -> None:
    rulings = Rulings(tmp_path / "none")
    out, good = report(heard, nothing, NAMES, rulings, made, some)
    assert good is not bool(untried)
    assert ("All of it is within the limits." in out) is good
    said = [x for x in out if x.startswith("Not tried: ")]
    assert said == ([f"Not tried: {untried}. So it isn't a pass."] if untried else [])


def test_names_are_counted_right_and_wrong(tmp_path: Path) -> None:
    r = Recording("adults/1.wav", "Is Marigold in?")
    heard = [
        Heard(r, "Is Marigold in?", False, False, 0),
        Heard(r, "Is Tuppence in?", False, False, 0),
    ]
    out, _ = report(heard, (0, 0), NAMES, Rulings(tmp_path / "none"), True)
    assert "names right: 1 of 2 (50.0%), and 1 that nobody said" in out
    assert any("not that it's enough" in x for x in out)  # because they're made up


def test_the_program_shows_no_words_unless_its_asked(
    tmp_path: Path, ears: Ears, capsys: pytest.CaptureFixture[str]
) -> None:
    def said(words: str) -> Samples:
        return np.concatenate([quiet(0.5), ears.say(words)])

    sounds = {
        "adults/1.wav": ("cats like fish", said("cats like fish")),
        "adults/2.wav": ("cats like salt", said("bats like salt")),
        "nothing/3.wav": ("", ears.say("salt fish")),
    }
    folder = recorded(tmp_path / "x", sounds, made=True)
    how = [str(folder), "--stand-in"]

    def people(stand_in: bool) -> Sequence[Called]:
        assert stand_in
        return [Called("Tuppence", "", ())]

    def models(names: Sequence[str]) -> Models:
        assert names == ["Tuppence"]
        return ears.models

    assert hear.main(people, how, models) == 1
    told = capsys.readouterr().out
    assert "1 of 2 (50.0%)" in told and "minutes, 1 heard" in told
    assert "nobody has ruled on 1" in told
    for word in ("cats", "bats", "like", "fish", "1.wav"):
        assert word not in told
    assert not (folder / "ruled.jsonl").exists()
    asked: list[str] = []
    hear.main(people, [*how, "--ask"], models, lambda q: (asked.append(q), "y")[1])
    assert len(asked) == 1 and "bats like salt" in capsys.readouterr().out
    hear.main(people, how, models)
    assert "2 of 2 (100.0%)" in capsys.readouterr().out
    assert hear.main(people, [*how, "--some", "1"], models) == 1
    assert "the rest of the sentences" in capsys.readouterr().out


# ---- what's made up ----


def test_the_made_up_sentences_are_as_the_program_needs_them() -> None:
    given = tomllib.loads(made_up.SENTENCES.read_text(encoding="utf-8"))
    assert set(given) == {"plain", "pauses"}
    assert len(given["plain"]) >= 50 and len(given["pauses"]) >= 40
    assert all(x.count("|") == 1 for x in given["pauses"])
    assert not any("|" in x for x in given["plain"])


def test_the_longest_quiet_in_a_sentence(ears: Ears) -> None:
    sound = [quiet(2), ears.say("cats"), quiet(0.5), ears.say("like fish"), quiet(3)]
    assert made_up.longest_quiet(np.concatenate(sound)) == pytest.approx(0.5, abs=0.02)
    assert made_up.longest_quiet(ears.say("fish")) < WORD / 10


def test_the_noises_are_the_same_every_time() -> None:
    a, b = (made_up.noises(np.random.default_rng(1), 3) for _ in range(2))
    assert len(a) >= 5 and all((a[k] == b[k]).all() for k in a)
    assert all(0.2 < np.abs(x).max() <= 0.31 for x in a.values())


# ---- the models' files ----


def test_only_the_right_file_gets_its_name(tmp_path: Path) -> None:
    good = File("a.onnx", "https://x/a", hashlib.sha256(b"good").hexdigest())
    said: list[str] = []
    with pytest.raises(Wrong):
        fetch(tmp_path, [good], lambda _: io.BytesIO(b"bad"), said.append)
    assert list(tmp_path.iterdir()) == [] and said == []
    (tmp_path / "a.onnx").write_bytes(b"half of it")
    fetch(tmp_path, [good], lambda _: io.BytesIO(b"good"), said.append)
    assert (tmp_path / "a.onnx").read_bytes() == b"good"

    def closed(_: str) -> io.BytesIO:
        raise AssertionError("it's here already, so no network is needed")

    fetch(tmp_path, [good], closed, said.append)
    assert said == ["a.onnx: fetched", "a.onnx: here already"]
    assert [p.name for p in tmp_path.iterdir()] == ["a.onnx"]


def test_every_file_is_one_version_from_a_safe_address() -> None:
    for f in FILES:
        assert f.url.startswith("https://") and len(f.sha256) == 64
        assert "/main/" not in f.url and "/master/" not in f.url
