"""Words into sounds. Above all: no word is ever left out."""

import re

import pytest

from robin.agent.prompts import ROOT
from robin.agent.sounds import (
    SOUNDS,
    STRESS,
    Entry,
    Sounds,
    Unsayable,
    from_ipa,
    number,
)

# As in the real dictionary, which isn't in this repository.
KNOWN: dict[str, Entry] = {
    "shall": "ʃˌal", "ask": "ˈask", "the": "ðə", "grown": "ɡɹˈQn", "ups": "ˈʌps",
    "up": "ˈʌp", "a": "ə", "cat": "kˈat", "is": "ɪz", "here": "hˈɪə", "apple": "ˈapᵊl",
    "wish": "wˈɪʃ", "want": "wˈɒnt", "stop": "stˈɒp", "twenty": "twˈɛnti",
    "one": "wˈʌn", "two": "tˈuː", "seven": "sˈɛvᵊn", "and": "and", "hundred":
    "hˈʌndɹəd", "it": "ɪt", "to": "tə", "B": "bˈiː", "C": "sˈiː", "record":
    {"DEFAULT": "ɹˈɛkɔːd", "VERB": "ɹəkˈɔːd"}, "will": "wˈɪl", "of": "ɒv",
}  # fmt: skip


def guess(word: str) -> str:
    return {"qzx": "", "wombat": "ˈwɒmbæt"}.get(word, "ˈbl\u0251\u02d0")


def said(words: str, names: dict[str, str] | None = None) -> str:
    return Sounds(KNOWN, guess, names).of(words).sounds


def count(sounds: str) -> int:
    return len(re.findall(r"[^\s,.!?;:—…]+", sounds))


def test_a_word_that_nobody_knows_is_guessed_and_told_about() -> None:
    spelt = Sounds(KNOWN, guess).of("Shall the wombat stop?")
    assert spelt.sounds == "ʃˌal ðə wˈɒmbat stˈɒp?"
    assert spelt.guessed == ("wombat",)


def test_a_word_that_cant_be_said_stops_the_sentence_and_isnt_dropped() -> None:
    with pytest.raises(Unsayable) as e:
        said("Shall the qzx stop?")
    assert e.value.word == "qzx"
    assert "qzx" not in str(e.value)  # it may end up in the log


@pytest.mark.parametrize("words", ["", "...", "?!", '""', "[]", "a ~ b", "cat 🐈"])
def test_what_has_no_sound_is_refused(words: str) -> None:
    with pytest.raises(Unsayable):
        said(words)


def test_no_word_is_lost_from_any_sentence() -> None:
    """As many words come out as go in, for every sentence that his voice is tried on,
    with a dictionary that knows hardly any of them."""
    text = (ROOT / "agent/voice-sentences.toml").read_text(encoding="utf-8")
    sentences = re.findall(r'^    "(.+)",$', text, re.M)
    assert len(sentences) == 50
    for words in sentences:
        if not re.search(r"\d", words):
            assert count(said(words)) == len(words.split()), words


def test_an_adults_spelling_of_a_name_wins() -> None:
    names = {"Xanthe": "ˈzænθi", "Ask": "ˈɑːsk"}
    assert said("Ask Xanthe.", names) == "ˈɑːsk zˈanθi."
    assert Sounds(KNOWN, guess, names).of("Ask Xanthe.").guessed == ()


@pytest.mark.parametrize(
    ("words", "sounds"),
    [("Xanthe's cat", "zˈanθiz kˈat"), ("Bess's", "bˈɛsɪz"), ("Xanthe'll", "zˈanθiᵊl")],
)
def test_a_names_endings(words: str, sounds: str) -> None:
    assert said(words, {"Xanthe": "ˈzænθi", "Bess": "bˈɛs"}) == sounds


def test_a_name_of_two_words_is_one_name() -> None:
    names = {"Aunt Jo": "ɑːnt ˈdʒəʊ"}
    assert said("Ask Aunt Jo.", names) == "ˈask ɑːntʤˈQ."


def test_a_hyphen_doesnt_lose_the_second_half() -> None:
    """Order 14: "grown-ups" became "grown"."""
    assert said("the grown-ups") == "ðə ɡɹˈQnˌʌps"


def test_a_sound_that_isnt_known_is_refused_in_a_name() -> None:
    with pytest.raises(Unsayable):
        Sounds(KNOWN, guess, {"Xanthe": "zan8i"})
    with pytest.raises(Unsayable):
        from_ipa("ptk")


def test_only_known_sounds_come_out() -> None:
    for ipa in ("ˈmærɪɡəʊld", "ˈbɜːtrəm", "tʃeə", "ˈdʒɔɪ", "ˈnjuː.təl", "bɑ̃"):
        assert set(from_ipa(ipa)) <= SOUNDS


def test_the_stress_goes_just_before_the_vowel() -> None:
    assert from_ipa("ˈstrɪŋ") == "stɹˈɪŋ"
    for x in STRESS:
        assert f"b{x}ɪ" in from_ipa(f"{x}bɪ")


@pytest.mark.parametrize(
    ("n", "words"),
    [
        (0, "zero"),
        (21, "twenty one"),
        (101, "one hundred and one"),
        (1_000_045, "one million and forty five"),
        (2_300, "two thousand three hundred"),
    ],
)
def test_numbers_as_theyre_said_in_britain(n: int, words: str) -> None:
    assert number(n) == words


@pytest.mark.parametrize(
    ("words", "same"),
    [
        ("7:20", "seven twenty"),
        ("the 21st cat", "the twenty first cat"),
        ("£1.07", "one pound seven"),
        ("27 cats", "twenty seven cats"),
        ("since 1066", "since ten sixty six"),
        ("1066 cats", "one thousand and sixty six cats"),
        ("-2°C", "minus two degrees celsius"),
        ("2.27", "two point two seven"),
        ("20%", "twenty percent"),
        ("2-7", "two to seven"),
        ("2kg", "two kilos"),
    ],
)
def test_figures_are_words(words: str, same: str) -> None:
    assert said(words) == said(same)


def test_capitals_are_letters() -> None:
    assert said("BBC") == "bˌiːbˌiːsˈiː"


def test_a_word_said_two_ways() -> None:
    assert said("to record it") == "tə ɹəkˈɔːd ɪt"
    assert said("the record") == "ðə ɹˈɛkɔːd"


def test_the_before_a_vowel() -> None:
    assert said("the apple") == "ði ˈapᵊl"


def test_endings_that_the_dictionary_lacks() -> None:
    assert said("wishes") == "wˈɪʃɪz"
    assert said("wished") == "wˈɪʃt"
    assert said("wanted") == "wˈɒntɪd"
    assert said("stopping") == "stˈɒpɪŋ"
