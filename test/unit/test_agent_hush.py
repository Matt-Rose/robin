"""What silences him: robin.agent.hush, without a mind. test_agent_living.py has the
same in his whole life."""

from dataclasses import dataclass

import pytest

from robin.agent import hush
from robin.agent.hush import HisSilence, Order
from robin.agent.wheels import only_stops
from robin.between import CERTAIN, PERSON, Said, Speaker

GOODBYE = "goodbye", "bye", "go to sleep"
NOTHING, HALTED, SILENCED = Order(), Order(halted=True), Order(silenced=True)


@dataclass
class _Answer:
    unheard: bool = False


class _Wheels:
    """Any word for stopping stops him, whatever else is said, if he's going."""

    def __init__(self, going: bool) -> None:
        self.going, self.stops = going, 0

    def stopped_by(self, words: str) -> tuple[bool, bool]:
        if not any(x in words.casefold() for x in ("stop", "wait", "don't")):
            return False, False
        going, self.going = self.going, False
        self.stops += going
        return going, only_stops(words)


class _His:
    def __init__(self, going: bool = False) -> None:
        self.wheels = _Wheels(going)
        self.silence = HisSilence(self.wheels.stopped_by, GOODBYE)
        self.answer: _Answer | None = None  # the one that he's at
        self.at_it = True  # may there be more of it?

    def at_once(self, words: str) -> bool:
        return self.silence.at_once(words, self.answer)

    def told(self, words: str, half: Order | None = None) -> Order:
        """What his turn goes by. The mind hears whether he was silenced before that."""
        said = _said(words)
        silenced = self.silence.obeys(said, self.answer, self.at_it)
        assert silenced == self.silence.made_of(said, None).silenced
        return self.silence.made_of(said, half)


def _said(words: str) -> Said:
    return Said(words, Speaker(PERSON, CERTAIN))


# ---- the words ----


@pytest.mark.parametrize(
    ("words", "silence"),
    [
        *((x, True) for x in ("stop", "Robin, stop!", "wait", "Be quiet.", "Quiet!")),
        *((x, True) for x in ("Stop talking.", "Hold on, please.", "stop it", "halt")),
        *((x, True) for x in ("quiet, Robyn", "Please be quiet, please, Robin.")),
        *((x, True) for x in ("Stop! Stop!", "Wait, stop it", "stop. be quiet.")),
        *((x, True) for x in ("goodbye", "Robin, go to sleep", "bye, bye, Robin")),
        *((x, False) for x in ("don't go", "Don't move!", "stay here", "stand still")),
        *((x, False) for x in ("be quiet about it", "quiet as a mouse", "be", "talk")),
        *((x, False) for x in ("stop i'm hurt", "why do buses stop", "goodbye all")),
        *((x, False) for x in ("please", "Robin!", "...", "")),
    ],
)
def test_only_a_few_words_silence_him_and_nothing_with_them(
    words: str, silence: bool
) -> None:
    his = _His()
    his.answer = _Answer()
    assert his.at_once(words) == silence
    assert his.told(words) == (SILENCED if silence else NOTHING)


def test_that_can_be_turned_off_and_his_wheels_stop_all_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hush, "CUTS_OFF", False)
    his = _His(going=True)
    his.answer = _Answer()
    assert not his.at_once("stop") and his.wheels.stops == 1
    assert his.told("stop") == HALTED
    assert not his.at_once("be quiet") and his.told("be quiet") == NOTHING


# ---- was there anything to silence? ----


def test_with_nothing_to_silence_its_a_word_like_any_other() -> None:
    his = _His()
    assert his.at_once("stop") and his.told("stop") == NOTHING


def test_an_answer_that_nobody_has_heard_any_of_is_dropped() -> None:
    his = _His()
    his.answer, his.at_it = _Answer(unheard=True), False
    his.at_once("be quiet")
    his.answer = None
    assert his.told("be quiet") == SILENCED


def test_a_word_of_his_own_doesnt_silence_him() -> None:
    """The interface didn't cut him off, so he had finished before they got a turn."""
    his = _His()
    his.answer = _Answer()
    assert his.at_once("quiet")
    his.answer = None
    assert his.told("quiet") == NOTHING


def test_what_he_was_saying_was_cut_off() -> None:
    """Also if that was no answer, but something that he said by himself."""
    his = _His()
    his.at_once("quiet")
    assert his.silence.cut_off()
    assert his.told("quiet") == SILENCED


def test_cut_off_by_his_name_nobody_has_silenced_him() -> None:
    his = _His()
    assert not his.silence.cut_off()
    his.answer = _Answer()
    his.at_once("what is that")
    assert not his.silence.cut_off()
    assert his.told("what is that") == NOTHING


def test_between_two_sentences_he_was_still_at_it() -> None:
    his = _His()
    his.answer = _Answer()
    his.at_once("stop")
    assert his.told("stop") == SILENCED
    his.at_once("stop")
    his.at_it = False  # his mouth has the last of it
    assert his.told("stop") == NOTHING


def test_by_the_time_its_their_turn_hes_at_another_answer() -> None:
    his = _His()
    his.answer = _Answer()
    his.at_once("stop")
    his.answer = _Answer()
    assert his.told("stop") == NOTHING


# ---- his wheels ----


def test_only_a_stop_that_stopped_him_is_an_order() -> None:
    for words, going, order in (
        ("stop right there", True, HALTED),
        ("don't go, please", True, HALTED),
        ("stop right there", False, NOTHING),
        ("wait, what is that", True, NOTHING),
        ("what is that", True, NOTHING),
    ):
        his = _His(going)
        his.at_once(words)
        assert his.wheels.stops == (going and words != "what is that")
        assert his.told(words) == order


def test_the_same_words_stop_his_wheels_only_once() -> None:
    his = _His(going=True)
    his.at_once("stop")
    his.wheels.going = True  # somebody has sent him on
    assert his.told("stop") == HALTED
    assert his.wheels.going and his.wheels.stops == 1


def test_words_that_never_came_at_once_stop_him_all_the_same() -> None:
    his = _His(going=True)
    his.answer = _Answer()
    his.at_once("something else")
    assert his.told("stop") == Order(halted=True, silenced=True)


# ---- if they go on ----


def test_said_twice_he_may_get_it_as_one() -> None:
    his = _His(going=True)
    his.answer = _Answer(unheard=True)
    his.at_once("Stop!")
    his.answer = None
    his.at_once("Stop! Stop!")
    assert his.told("Stop! Stop!") == Order(halted=True, silenced=True)


@pytest.mark.parametrize("whole", ["stop i'm hurt", "bystander"])
def test_the_first_of_it_counts_only_if_theres_nothing_more(whole: str) -> None:
    """As one, or one after the other."""
    his = _His(going=True)
    his.answer = _Answer(unheard=True)
    for words in ("stop", "bye", whole):
        his.at_once(words)
    his.answer = None
    assert his.told(whole) == NOTHING
    assert his.told(whole, half=Order(halted=True, silenced=True)) == NOTHING


def test_somebody_elses_words_before_it_dont_count() -> None:
    his = _His(going=True)
    his.answer = _Answer(unheard=True)
    his.at_once("don't move")
    his.at_once("be quiet")
    his.answer = None
    his.at_once("bye")
    assert his.told("bye") == NOTHING


def test_whats_still_nothing_but_that_holds() -> None:
    both = Order(halted=True, silenced=True)
    assert _His().told("stop stop", half=both) == both
    assert _His().told("stop stop", half=HALTED) == HALTED
    assert _His().told("stop stop", half=SILENCED) == SILENCED
    # What only stops his wheels is no silence, however it began.
    assert _His().told("stop, don't move", half=both) == HALTED


def test_what_was_made_of_one_isnt_made_of_the_next() -> None:
    his = _His()
    his.answer = _Answer()
    assert his.told("stop") == SILENCED
    assert his.silence.made_of(_said("what is that"), None) == NOTHING
    assert his.silence.made_of(_said("stop"), None) == NOTHING
