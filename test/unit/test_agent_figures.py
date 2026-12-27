"""Figures and signs into words. A wrong number is worse than one that isn't said."""

import re

import pytest
from agent_written import FOUND, REFUSED, WRITTEN

from robin.agent.figures import Unsayable, in_words, number
from robin.agent.sounds import Sounds


def flat(words: str) -> str:
    """Only the words. A capital by itself is a letter's name, and counts."""
    each = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", words)
    return " ".join(x if len(x) == 1 else x.lower() for x in each)


@pytest.mark.parametrize(("written", "said"), WRITTEN + FOUND)
def test_whats_written_is_said_as_a_person_would(written: str, said: str) -> None:
    assert flat(in_words(written)) == flat(said)


@pytest.mark.parametrize("written", REFUSED)
def test_what_could_be_two_things_is_refused(written: str) -> None:
    with pytest.raises(Unsayable):
        in_words(written)


@pytest.mark.parametrize(
    ("written", "said"), [x for x in WRITTEN + FOUND if not x[0].isupper()]
)
def test_it_has_the_same_sounds_as_the_words(written: str, said: str) -> None:
    """So nothing is lost or changed after they're words. "A" has a sound of its own,
    and every other word has one that shows how it's spelt."""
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


def test_every_ordinary_number_is_read_whole() -> None:
    """In any sentence that says nothing about what it is, it's that number."""
    for n in [*range(1, 1100), *range(1100, 40_000, 37), 999_999, 10**9 + 1]:
        want = flat(f"I see {number(n)}")
        assert flat(in_words(f"I see {n} of them.")) == f"{want} of them"
        assert flat(in_words(f"I see {n:,}.")) == want


@pytest.mark.parametrize("sign", ["+", "-", "−", "–", "×", "x", "*", "÷"])
@pytest.mark.parametrize("space", ["", " "])
def test_every_small_sum_is_said_right(sign: str, space: str) -> None:
    said = {"+": "plus", "×": "times", "x": "times", "*": "times", "÷": "divided by"}
    for a in range(13):
        for b in range(13):
            words = f"{number(a)} {said.get(sign, 'minus')} {number(b)} equals seven"
            sum_ = f"{a}{space}{sign}{space}{b}{space}={space}7"
            assert flat(in_words(sum_)) == words, sum_
            asked = in_words(f"What is {a}{space}{sign}{space}{b}?")
            assert flat(asked) == "what is " + words.removesuffix(" equals seven")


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


def test_every_day_of_the_year_and_ordinal() -> None:
    first = "first second third fourth fifth sixth seventh eighth ninth tenth"
    for n, nth in enumerate(first.split(), 1):
        assert flat(in_words(f"{n} June")) == f"the {nth} of june"
    tens = {20: "twentieth", 30: "thirtieth", 40: "fortieth", 90: "ninetieth"}
    for n, nth in tens.items():
        assert flat(in_words(f"the {n}th")) == f"the {nth}"
