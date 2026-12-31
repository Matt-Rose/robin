"""While he sees no way: robin.agent.no_way, without a mind or a Claude. What he then
says is in test_agent_remark.py."""

from datetime import timedelta

import pytest
from agent_sim import START

from robin.agent import no_way
from robin.agent.no_way import A_WAY_AGAIN, AHEAD, BEFORE, MOST, NO_WAY, NOW, NoWay
from robin.between import Ahead, Search, Trying

WAITS, MOVES, LOOKS = Trying.WAITS, Trying.MOVES, Trying.LOOKS
GAP, STILL = no_way.GAP.total_seconds(), no_way.STILL.total_seconds()


class _Trip:
    def __init__(self) -> None:
        self.at = START
        self.he = NoWay(lambda: self.at)
        self.again()

    def again(self) -> None:
        """He sets off once more."""
        self.he.begins()
        self.he.went(None)

    def after(self, seconds: float) -> None:
        self.at += timedelta(seconds=seconds)

    def tries(
        self, trying: Trying = WAITS, seconds: float = 4, ahead: Ahead | None = None
    ) -> None:
        self.he.went(Search(trying, seconds, ahead))

    def told(self) -> None:
        self.he.told()

    def asked(self, *says: str) -> bool:
        """He is, if it's time, and says that or nothing."""
        due = self.he.due
        if due:
            self.he.settled(self.he.news, self.he.asks())
            for words in says:
                self.he.says(words)
            self.he.answered()
        return due


# ---- what he's told ----


def test_as_long_as_he_sees_a_way_there_is_nothing_to_tell() -> None:
    trip = _Trip()
    assert trip.he.facts() == {} and not trip.he.due
    trip.told()
    trip.after(600)
    assert trip.he.facts() == {} and not trip.he.due


def test_hes_told_what_hes_trying_and_nothing_that_he_cant_know() -> None:
    trip = _Trip()
    trip.tries(WAITS, 4)
    assert trip.he.facts() == {
        "how": NO_WAY,
        "for": "a few seconds",
        "trying_now": NOW[WAITS],
    }
    trip.after(26)
    trip.tries(LOOKS, 30, Ahead.LOW)
    assert trip.he.facts() == {
        "how": NO_WAY,
        "for": "about half a minute",
        "trying_now": NOW[LOOKS],
        "tried_before": BEFORE[WAITS],
        "in_front_of_you": AHEAD[Ahead.LOW],
    }
    trip.tries(MOVES, 31)
    before = trip.he.facts()["tried_before"]
    assert before == f"{BEFORE[WAITS]}; {BEFORE[LOOKS]}"
    assert "in_front_of_you" not in trip.he.facts()


@pytest.mark.parametrize(
    ("seconds", "words"),
    [
        (4, "a few seconds"),
        (20, "about half a minute"),
        (45, "about a minute"),
        (89, "about a minute"),
        (100, "about 2 minutes"),
        (290, "about 5 minutes"),
    ],
)
def test_for_how_long_is_roughly_and_goes_on_since_his_legs_said_so(
    seconds: float, words: str
) -> None:
    trip = _Trip()
    trip.tries(seconds=seconds)
    assert trip.he.facts()["for"] == words
    trip = _Trip()
    trip.tries(seconds=1)
    trip.after(seconds - 1)
    assert trip.he.facts()["for"] == words


def test_a_way_again_is_news_only_if_hes_been_told_that_there_was_none() -> None:
    trip = _Trip()
    trip.tries()
    trip.he.went(None)
    assert trip.he.facts() == {} and not trip.he.due
    trip.tries()
    trip.told()
    trip.after(GAP)
    trip.he.went(None)
    assert trip.he.facts() == {"how": A_WAY_AGAIN} and trip.he.due
    trip.told()  # and once is enough
    assert trip.he.facts() == {}
    trip.after(STILL)
    assert not trip.he.due


SURE = "I'm not sure of the way."


def test_by_himself_only_what_people_heard_makes_a_way_again_news() -> None:
    trip = _Trip()
    trip.tries()
    assert trip.asked()  # and he says nothing
    trip.after(GAP)
    trip.he.went(None)
    assert trip.he.facts() == {} and not trip.he.due
    trip.tries()
    assert trip.asked(SURE, "I'll wait a bit.")
    trip.he.not_heard("I'll wait a bit.")  # but the first was
    trip.after(GAP)
    trip.he.went(None)
    assert trip.he.facts()["how"] == A_WAY_AGAIN and trip.he.due


def test_if_nobody_heard_it_theres_no_way_again_to_speak_of() -> None:
    trip = _Trip()
    trip.tries()
    assert trip.asked(SURE)
    trip.he.not_heard(SURE)
    trip.after(GAP)
    trip.he.went(None)
    assert trip.he.facts() == {} and not trip.he.due


def test_the_same_again_that_nobody_heard_doesnt_undo_what_they_heard() -> None:
    trip = _Trip()
    trip.tries()
    assert trip.asked(SURE)
    trip.after(GAP)
    trip.tries(MOVES)
    assert trip.asked(SURE)
    trip.he.not_heard(SURE)
    assert trip.he.facts()["you_said"] == SURE
    trip.after(GAP)
    trip.he.went(None)
    assert trip.he.facts()["how"] == A_WAY_AGAIN and trip.he.due


@pytest.mark.parametrize("heard", [True, False])
def test_a_way_again_is_offered_once_whether_or_not_he_says_it(heard: bool) -> None:
    trip = _Trip()
    trip.tries()
    assert trip.asked(SURE)
    trip.after(GAP)
    trip.he.went(None)
    assert trip.asked("I see it now.")
    if not heard:
        trip.he.not_heard("I see it now.")
    trip.after(STILL)
    assert not trip.he.due
    # Whoever speaks to him then is told, if nobody has been.
    assert ("how" in trip.he.facts()) is not heard


def test_what_he_tried_before_he_saw_a_way_is_over() -> None:
    trip = _Trip()
    trip.tries(MOVES)
    trip.he.went(None)
    trip.tries(WAITS)
    assert "tried_before" not in trip.he.facts()


def test_hes_told_what_he_has_said_of_it_and_once_more_when_hes_there() -> None:
    trip = _Trip()
    trip.tries()
    trip.he.says("I'm not sure of the way.")
    trip.he.says("I'll wait a bit.")
    trip.he.not_heard("I'll wait a bit.")
    trip.he.not_heard("I'm on my way.")  # that wasn't one of these
    said = "I'm not sure of the way."
    assert trip.he.facts()["you_said"] == said
    trip.he.went(None)
    assert trip.he.facts() == {"how": A_WAY_AGAIN, "you_said": said}
    trip.he.ends()
    assert trip.he.facts() == {"you_said": said}
    trip.again()
    assert trip.he.facts() == {}


# ---- when he may be asked to say something ----


def test_no_way_is_news_and_so_is_each_thing_that_he_tries() -> None:
    trip = _Trip()
    for trying in (WAITS, MOVES, LOOKS):
        trip.tries(trying)
        assert trip.asked()
        trip.after(GAP)
        trip.tries(trying)
        assert not trip.asked()


def test_what_changes_too_soon_after_that_comes_with_the_next() -> None:
    trip = _Trip()
    trip.tries(WAITS)
    assert trip.asked()
    trip.after(4)
    trip.tries(MOVES)
    trip.after(GAP - 5)
    trip.tries(LOOKS)
    assert not trip.asked()
    trip.after(1)
    assert trip.asked()
    trip.after(GAP)
    assert not trip.asked()


def test_somebody_who_was_just_told_neednt_hear_it_again_at_once() -> None:
    trip = _Trip()
    trip.tries(WAITS)
    trip.told()  # with the answer to what they said
    trip.after(GAP - 1)
    trip.tries(MOVES)
    assert not trip.asked()
    trip.after(1)
    assert trip.asked()


def test_still_at_it_is_news_after_a_while_if_his_legs_say_so() -> None:
    trip = _Trip()
    trip.tries()
    assert trip.asked()
    trip.after(STILL - 1)
    trip.tries()
    assert not trip.asked()
    trip.after(1)
    assert trip.asked()
    trip.after(STILL)
    assert not trip.asked()  # nobody knows if he still is


def test_no_more_than_so_often_on_one_trip() -> None:
    trip = _Trip()
    for _ in range(MOST):
        trip.tries()
        assert trip.asked()
        trip.after(STILL)
    trip.tries(LOOKS)
    assert not trip.asked()
    trip.again()
    trip.tries()
    assert trip.asked()


def test_if_he_never_got_to_say_its_still_news_but_not_at_once() -> None:
    trip = _Trip()
    trip.tries()
    trip.he.asks()
    trip.he.answered()
    assert not trip.he.due
    trip.after(GAP)
    assert trip.he.due


def test_until_nothing_more_comes_of_it_he_isnt_asked_again() -> None:
    """Or he'd say two at once: he may still be talking after the gap."""
    trip = _Trip()
    trip.tries(WAITS)
    trip.he.settled(trip.he.news, trip.he.asks())
    trip.after(GAP)
    trip.tries(MOVES)
    assert not trip.he.due
    trip.he.answered()
    assert trip.he.due


def test_what_happens_while_hes_thinking_of_it_is_news_after_that() -> None:
    trip = _Trip()
    trip.tries(WAITS)
    asked = trip.he.asks()
    news = trip.he.news
    trip.after(4)
    trip.tries(MOVES)
    trip.he.settled(news, asked)
    trip.he.answered()
    trip.after(GAP - 5)
    assert not trip.he.due
    trip.after(1)
    assert trip.he.due


def test_what_he_says_is_too_late_once_he_sees_a_way_or_isnt_going() -> None:
    trip = _Trip()
    trip.tries(WAITS)
    before = trip.he.situation
    trip.tries(MOVES)
    assert trip.he.situation == before  # near enough
    trip.he.went(None)
    assert trip.he.situation != before
    trip.tries(WAITS)
    assert trip.he.situation == before
    trip.he.ends()
    assert trip.he.situation != before and not trip.he.due
    trip.again()
    trip.tries(WAITS)
    assert trip.he.situation != before


def test_told_to_be_quiet_he_says_no_more_of_it_on_that_trip() -> None:
    trip = _Trip()
    trip.tries(WAITS)
    trip.he.hush()
    assert not trip.asked()
    trip.told()  # somebody asks him how it's going
    trip.after(GAP)
    trip.tries(MOVES)
    assert not trip.asked()
    trip.again()
    trip.tries(WAITS)
    assert trip.asked()


def test_if_they_went_on_its_as_if_he_hadnt_been_told() -> None:
    trip = _Trip()
    trip.tries()
    was = trip.he.known
    trip.told()
    trip.he.hush()
    trip.he.not_told(was)
    assert trip.he.due
    trip.again()  # and that's another trip
    now = trip.he.known
    trip.he.not_told(was)
    assert trip.he.known == now
