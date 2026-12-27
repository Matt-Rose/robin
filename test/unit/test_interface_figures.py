"""Figures and signs into words. A wrong number is worse than one that isn't said."""

import re

import pytest
from interface_written import REFUSED, SAID

from robin.interface.figures import Unsayable, in_words, number
from robin.interface.sounds import Sounds


def flat(words: str) -> str:
    """Only the words. A capital by itself is a letter's name, and counts."""
    each = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", words)
    return " ".join(x if len(x) == 1 else x.lower() for x in each)


@pytest.mark.parametrize(("written", "said"), SAID)
def test_whats_written_is_said_as_a_person_would(written: str, said: str) -> None:
    assert flat(in_words(written)) == flat(said)


@pytest.mark.parametrize("written", REFUSED)
def test_anything_else_is_refused(written: str) -> None:
    """The whole way to his voice, since that's what stops a sign with no figure."""
    with pytest.raises(Unsayable):
        Sounds(_LETTERS, _spelt).of(written)


@pytest.mark.parametrize(
    ("written", "said"),
    [x for x in SAID if not (x[0].isupper() or " A " in f" {x[1]}")],
)
def test_it_has_the_same_sounds_as_the_words(written: str, said: str) -> None:
    """So nothing is lost or changed after they're words. "A" has a sound of its own,
    and every other word has one that shows how it's spelt. The letter A is in
    test_interface_sounds.py."""
    sounds = Sounds(_LETTERS, _spelt)

    def bare(text: str) -> str:
        return re.sub(r"[^a-zA-Zɡʃʒʤʧθðŋɹəɪ]", "", sounds.of(text).sounds)

    # A capital at the start could be the word, so it isn't at the start.
    assert bare(written) == bare(f"Some {said}").removeprefix(bare("Some"))


_CODE = "bdfhjklmnpstvwzðŋɡɹʃʒʤʧθ"
_LETTERS = {chr(65 + i): f"ˈA{_CODE[i % 24]}{'I' * (i // 24)}" for i in range(26)}


def _spelt(word: str) -> str:
    at = [ord(x) - 97 for x in word if "a" <= x <= "z"]
    return "ə" + "".join(f"{_CODE[i % 24]}{'ɪ' * (i // 24)}" for i in at)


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


def test_every_number_of_something_is_read_whole() -> None:
    for n in [*range(1, 1100), *range(1100, 40_000, 37), 999_999, 10**9 + 1]:
        want = flat(f"I see {number(n)}")
        assert flat(in_words(f"I see {n} people.")) == f"{want} people"
        if n < 100 or n >= 1000:
            assert flat(in_words(f"I see {n:,}.")) == want


@pytest.mark.parametrize("n", ["500", "555", "5550", "05", "0555", "555123"])
def test_a_telephone_number_is_never_an_amount(n: str) -> None:
    """Whatever's round it: figure by figure, or not at all."""
    words = "zero one two three four five six seven eight nine".split()
    each = " ".join("oh" if x == "0" else words[int(x)] for x in n)
    for before in ("ring", "Call", "phone", "dial", "text", "ring us on", "on 0123"):
        for after in (
            "",
            ".",
            ", or shout",
            " now",
            " friends",
            " people",
            " 24 hours",
        ):
            try:
                said = flat(in_words(f"{before} {n}{after}"))
            except Unsayable:
                continue
            assert f" {each}" in said, (before, n, after)
    if len(n) > 2:
        assert flat(in_words(f"Please ring {n}.")) == f"please ring {each}"
        assert flat(in_words(f"Ask on 0123 {n}.")).endswith(f"three {each}")


def test_theres_a_pause_between_the_groups_of_a_telephone_number() -> None:
    assert in_words("on 0123 456") == "on oh one two three, four five six"


@pytest.mark.parametrize("sign", list("+-−–—×x*÷/=<>^"))
@pytest.mark.parametrize("space", ["", " "])
def test_a_sum_is_never_said(sign: str, space: str) -> None:
    sounds = Sounds(_LETTERS, _spelt)
    for a in range(13):
        for b in range(13):
            sum_ = f"{a}{space}{sign}{space}{b}"
            for text in (sum_, f"What is {sum_}?", f"{sum_} {sign} 7", f"{sum_} cats"):
                with pytest.raises(Unsayable):
                    sounds.of(text)


def test_every_time_of_day() -> None:
    for hour in range(1, 13):
        for minute in range(60):
            rest = f"oh {number(minute)}" if minute < 10 else number(minute)
            want = f"{number(hour)} {rest * bool(minute)} P M"
            for dot in ":.":
                for space in ("", " "):
                    text = f"{hour}{dot}{minute:02}{space}pm"
                    assert flat(in_words(text)) == flat(want), text


def test_every_price() -> None:
    for pence in range(1, 1000):
        pounds, rest = divmod(pence, 100)
        want = (
            f"{number(pounds)} pound{'s' * (pounds != 1)} {number(rest) * bool(rest)}"
        )
        if not pounds:
            want = f"{number(rest)} {'penny' if rest == 1 else 'pence'}"
        assert flat(in_words(f"It's £{pounds}.{rest:02}.")) == flat(f"It's {want}")


def test_ordinals() -> None:
    first = "first second third fourth fifth sixth seventh eighth ninth tenth"
    ends = "st nd rd th th th th th th th".split()
    for n, (nth, end) in enumerate(zip(first.split(), ends, strict=True), 1):
        assert flat(in_words(f"the {n}{end} of June")) == f"the {nth} of june"
    tens = {20: "twentieth", 30: "thirtieth", 40: "fortieth", 90: "ninetieth"}
    for n, nth in tens.items():
        assert flat(in_words(f"the {n}th")) == f"the {nth}"


def test_it_can_be_done_twice() -> None:
    """The judge turns what it heard into words, and some of that already is."""
    for written, _ in SAID:
        once = in_words(written)
        assert in_words(once).lower() == once.lower()
