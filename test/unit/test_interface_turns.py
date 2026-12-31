"""Was it meant for him? What the Mac can tell by ear: robin.interface.turns."""

from dataclasses import replace

import pytest

from robin.body.wire import Said, Speaking, Wheels
from robin.interface.hearing import Utterance
from robin.interface.turns import FEWEST, NEAR, SAME, Turns

HURT = "Tell somebody if you're hurt."


def said(words: str, began: float, ended: float, **other: object) -> Utterance:
    u = Utterance(words, words, began, ended, False, False, None)
    return replace(u, **other)  # pyright: ignore[reportArgumentType]


def over(words: str, began: float, ended: float) -> Utterance:
    """While he was speaking."""
    return said(words, began, ended, while_speaking=True, over_him=True)


def speaks(
    t: Turns,
    words: str,
    at: float,
    seconds: float,
    answers: int | None = None,
    how: Said = Said.ENDED,
) -> None:
    t.sound(at)
    t.speaks(Speaking(1, Said.STARTED, 0, None), words, answers)
    t.sound(at + seconds)
    t.speaks(Speaking(1, how, seconds, None), words, answers)


def wheels(left: float, right: float, boot: int = 1) -> Wheels:
    return Wheels(0, "", "", 0, (), "", (), (0, 0), (left, right), boot, 4000, 12000)


# ---- his own voice ----


def test_what_he_hears_of_himself_is_his_own() -> None:
    t = Turns()
    speaks(t, "It has a shell, and it is very slow.", 100, 3.6)
    assert t.his_own(over("it has a shell and it is very slow", 100.1, 103.6))
    assert t.his_own(over("and it is very slow", 101.7, 103.5))


def test_somebody_who_is_hurt_isnt_taken_for_him() -> None:
    t = Turns()
    speaks(t, HURT, 100, 2.9)
    assert not t.his_own(over("I'm hurt", 102, 102.9))
    assert not t.his_own(over("I'm hurt", 101.5, 102.9))
    # As long as FEWEST, and just when he says "if you're hurt".
    assert not t.his_own(over("and I'm hurt", 101.4, 102.9))


@pytest.mark.parametrize(
    "words",
    [
        "tell somebody if you're hurt help",  # one word over, at either end
        "please tell somebody if you're hurt",
        "tell somebody you're hurt",  # one too few, in the middle
        "somebody tell if you're hurt",  # another order
        "you're hurt",  # too short to be sure of
    ],
)
def test_one_word_that_isnt_his_and_the_mind_gets_all_of_it(words: str) -> None:
    t = Turns()
    speaks(t, HURT, 100, 2.9)
    assert not t.his_own(over(words, 100, 102.9))


def test_its_only_his_own_at_the_time_when_he_said_it() -> None:
    t = Turns()
    speaks(t, HURT, 100, 2.9)
    whole = "tell somebody if you're hurt"
    assert t.his_own(over(whole, 100, 102.9))
    late = NEAR + 0.1
    assert not t.his_own(over(whole, 100 + late, 102.9 + late))
    assert not t.his_own(over(whole, 100, 102.9 + late))  # more slowly than he did
    assert not t.his_own(over(whole, 100 + late, 102.9))  # and faster
    # He was quiet when it began, so it's somebody else.
    assert not t.his_own(said(whole, 100, 102.9))


def test_two_of_his_sentences_may_be_heard_as_one() -> None:
    t = Turns()
    speaks(t, "It has a shell.", 100, 1.5)
    speaks(t, "It is very slow.", 101.6, 1.6)
    assert t.his_own(over("it has a shell it is very slow", 100, 103.2))


def test_nobody_knows_how_far_he_got_with_one_that_was_stopped() -> None:
    t = Turns()
    speaks(t, HURT, 100, 2.9, how=Said.STOPPED)
    assert not t.his_own(over("tell somebody if you're hurt", 100, 102.9))


def test_a_few_words_are_never_dropped() -> None:
    t = Turns()
    speaks(t, "Stop it now.", 100, 1.2)
    assert FEWEST == 3
    assert not t.his_own(over("stop it", 100, 100.8))


# ---- the clues ----


def test_how_long_after_his_last_word() -> None:
    t = Turns()
    assert t.clues(said("hello", 99, 100), 1).since is None  # he has said nothing yet
    speaks(t, "An animal.", 100, 1)
    speaks(t, "It has a shell.", 101.5, 1.5)
    clues = t.clues(said("are they wet", 105, 106), 2)
    assert clues.since == pytest.approx(2) and not clues.over_him
    clues = t.clues(over("are they wet", 102, 103), 3)
    assert clues.over_him and clues.since is None
    t.forget()
    assert t.clues(said("hello", 110, 111), 4).since is None


def test_one_that_was_stopped_counts_as_far_as_it_was_heard() -> None:
    t = Turns()
    t.sound(100)
    t.speaks(Speaking(1, Said.STARTED, 0, None), HURT, None)
    t.sound(103)
    t.speaks(Speaking(1, Said.STOPPED, 1.0, None), HURT, None)
    assert t.clues(said("sorry", 103, 104), 1).since == pytest.approx(2)


def test_one_that_nobody_heard_isnt_his_last_word() -> None:
    t = Turns()
    t.sound(100)
    t.speaks(Speaking(1, Said.STARTED, 0, None), HURT, None)
    t.speaks(Speaking(1, Said.STOPPED, 0, None), HURT, None)
    assert t.clues(said("sorry", 103, 104), 1).since is None


def test_it_comes_from_where_he_was_called() -> None:
    t = Turns()
    t.called(10)
    assert t.clues(said("hello", 1, 2, direction=10 + SAME), 1).same_place is True
    assert t.clues(said("hello", 1, 2, direction=11 + SAME), 2).same_place is False
    assert t.clues(said("hello", 1, 2, direction=55), 3).same_place is False
    assert t.clues(said("hello", 1, 2), 4).same_place is None


def test_he_talks_to_whoever_he_answered_and_not_to_the_television() -> None:
    t = Turns()
    t.called(-50)
    t.clues(said("what is a snail", 1, 2, direction=-20), 1)
    # The television goes on, and he lets it pass.
    assert t.clues(said("and now the news", 2, 3, direction=60), 2).same_place is False
    speaks(t, "An animal.", 3, 1, answers=1)
    assert t.clues(said("the weather", 7, 8, direction=60), 3).same_place is False
    assert t.clues(said("is it wet", 9, 10, direction=-25), 4).same_place is True


def test_what_he_says_unasked_is_to_nobody_new() -> None:
    t = Turns()
    t.called(-50)
    t.clues(said("hello", 1, 2, direction=60), 1)
    speaks(t, "My battery is low.", 3, 1)
    assert t.clues(said("hello", 5, 6, direction=-50), 2).same_place is True


def test_without_a_direction_nobody_can_tell() -> None:
    t = Turns()
    t.called(None)
    assert t.clues(said("hello", 1, 2, direction=10), 1).same_place is None
    speaks(t, "Hello.", 3, 1, answers=1)
    assert t.clues(said("hello", 5, 6, direction=10), 2).same_place is True


def test_once_he_has_rolled_every_direction_is_another_one() -> None:
    t = Turns()
    t.called(10)
    t.drives(wheels(500, 500))
    t.drives(wheels(510, 490))
    assert t.clues(said("hello", 1, 2, direction=10), 1).same_place is True
    t.drives(wheels(530, 470))
    assert t.clues(said("hello", 1, 2, direction=10), 2).same_place is None
    t.called(10)
    t.drives(wheels(0, 0, boot=2))  # nobody knows how far since the last one
    assert t.clues(said("hello", 1, 2, direction=10), 3).same_place is None
