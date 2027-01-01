"""Which of today's voices is it? robin.interface.todays_voices."""

from datetime import date, timedelta

import numpy as np
import pytest

from robin.between import TodaysVoice
from robin.interface.learnt import Numbers
from robin.interface.todays_voices import MOST, Today
from robin.interface.whose_voice import ENOUGH, Voice

DAY = date(2027, 5, 1)


def one(at: int) -> Numbers:
    """A voice that's like no other."""
    return np.eye(192, dtype=np.float32)[at]


ANA, BEN = one(0), one(1)


def like(voice: Numbers, much: float) -> Numbers:
    """A sentence that's that much like it, and like nobody else's."""
    return (much * voice + np.sqrt(1 - much**2) * one(191)).astype(np.float32)


def said(*each: Numbers, seconds: float = 3) -> list[Voice]:
    return [Voice(x, seconds) for x in each]


def number(today: Today, *each: Numbers) -> int | None:
    found = today.which(said(*each))
    return found and found.number


def new() -> Today:
    return Today(lambda: DAY)


def test_voices_are_numbered_as_they_come_and_known_again() -> None:
    today = new()
    assert [number(today, x) for x in (ANA, BEN, ANA, BEN, BEN)] == [1, 2, 1, 2, 2]


def test_hes_less_sure_that_a_voice_is_new_than_that_he_knows_it() -> None:
    today = new()
    first, again = today.which(said(ANA)), today.which(said(ANA))
    assert first and again and 0.5 < first.sure < again.sure < 1


@pytest.mark.parametrize("much", [0.25, 0.4, 0.55])
def test_if_its_neither_like_nor_unlike_it_gets_no_number(much: float) -> None:
    """Two children were 0.5 alike in 3 pairs of sentences of 100."""
    today = new()
    today.which(said(ANA))
    assert number(today, like(ANA, much)) is None
    assert number(today, BEN) == 2  # and none was used up


def test_as_much_like_one_as_like_the_other_he_cant_say() -> None:
    today = new()
    for x in (ANA, BEN):
        today.which(said(x))
    assert number(today, ((ANA + BEN) / np.sqrt(2)).astype(np.float32)) is None


def test_what_he_wasnt_sure_of_he_doesnt_learn_from() -> None:
    today = new()
    today.which(said(ANA))
    for _ in range(20):
        assert number(today, like(ANA, 0.55)) is None


def test_the_more_he_has_heard_of_somebody_the_better_he_knows_them() -> None:
    """Each sentence is something of its own, too, and that averages out."""

    def sentence(n: int) -> Numbers:
        return (0.7 * ANA + np.sqrt(1 - 0.49) * one(10 + n)).astype(np.float32)

    today = new()
    assert number(today, ANA) == 1
    assert [number(today, sentence(n)) for n in range(3)] == [1, 1, 1]
    faint = (0.62 * ANA + np.sqrt(1 - 0.62**2) * one(50)).astype(np.float32)
    assert number(today, faint) is None  # the average has something of them all
    for n in range(3, 30):
        assert number(today, sentence(n)) == 1
    assert number(today, faint) == 1


def test_a_word_or_two_isnt_enough() -> None:
    today = new()
    assert today.which(said(ANA, seconds=ENOUGH - 0.1)) is None
    assert today.which([]) is None
    assert today.which(said(ANA, seconds=ENOUGH)) == TodaysVoice(1, 0.9)


def test_if_two_people_may_have_said_it_its_nobodys() -> None:
    today = new()
    assert number(today, ANA, BEN) is None
    assert number(today, ANA, like(ANA, 0.5)) == 1


def test_numbers_that_arent_are_nobodys() -> None:
    today = new()
    assert number(today, np.full(192, np.nan, np.float32)) is None
    assert number(today, ANA) == 1


def test_the_next_day_hes_forgotten_them_all_without_being_asked() -> None:
    days = [DAY]
    today = Today(lambda: days[-1])
    for x in (ANA, BEN):
        today.which(said(x))
    today.tidy()
    assert number(today, BEN) == 2
    days.append(DAY + timedelta(days=1))
    today.tidy()
    assert not today._each  # pyright: ignore[reportPrivateUsage]
    assert number(today, BEN) == 1


def test_nor_does_he_know_them_if_nobody_tidied_in_between() -> None:
    days = [DAY]
    today = Today(lambda: days[-1])
    for x in (ANA, BEN):
        today.which(said(x))
    days.append(DAY + timedelta(days=1))
    assert number(today, BEN) == 1


def test_a_television_doesnt_push_out_who_is_talking_to_him() -> None:
    """Whoever was silent for longest is forgotten, and no number is given again."""
    today = new()
    today.which(said(ANA))
    for n in range(2 * MOST):
        assert number(today, one(20 + n)) == n + 2
        assert number(today, ANA) == 1
    assert number(today, one(20)) == 2 * MOST + 2


def test_nothing_of_a_voice_can_be_printed() -> None:
    today = new()
    today.which(said(ANA))
    [kept] = today._each  # pyright: ignore[reportPrivateUsage]
    assert "array" not in repr(kept)
