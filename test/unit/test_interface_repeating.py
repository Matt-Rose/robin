"""He says a sentence, and they say it after him: robin.interface.repeating."""

import re
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from interface_ears import voice_of

from robin.between import How
from robin.interface import repeating
from robin.interface.faces import Look
from robin.interface.hearing import Utterance
from robin.interface.learnt import Numbers
from robin.interface.lessons import Read
from robin.interface.repeating import (
    AGAIN,
    EYES,
    FIXED,
    LASTS,
    LINES,
    LOOKS,
    OPEN,
    THANKS,
    TRIES,
    WAITS,
    Repeating,
)
from robin.interface.whose_voice import Voice

MINE, A_FRIENDS = voice_of(1, 0.9), voice_of(5)


def look(who: int = 0, strength: float = 20) -> Look:
    return Look(np.eye(512, dtype=np.float32)[who], strength)


class Class:
    def __init__(self, faces: bool = True) -> None:
        self.now = 0.0
        self.lesson = Repeating(lambda: self.now, faces)
        self.said: list[str] = []

    def listens(self) -> str:
        """Until he waits for them. The last thing that he said."""
        while (words := self.lesson.next()) is not None:
            self.said.append(words)
            self.now += 2
            self.lesson.spoke(True)
        return self.said[-1]

    def say(
        self,
        words: str,
        voice: Numbers = MINE,
        seconds: float = 2.5,
        over: bool = False,
    ) -> Read | None:
        each = (Voice(voice, seconds),)
        u = Utterance(words, words, 0, seconds, False, over, None, voices=each)
        self.now += seconds
        return self.lesson.heard(u)

    def repeats(self, voice: Callable[[int], Numbers] = lambda _: MINE) -> None:
        """All of the sentences, and any that he asks for again."""
        for i in range(3 * len(LINES)):
            if self.lesson.over or self.lesson.looking:
                return
            self.say(self.listens(), voice(i))


def test_eight_sentences_and_their_face() -> None:
    c = Class()
    c.repeats()
    assert c.said == [OPEN, *LINES] and c.lesson.looking and not c.lesson.over
    assert c.listens() == EYES
    c.lesson.saw([look() for _ in range(LOOKS)])
    assert c.lesson.over is How.DONE
    assert c.lesson.voice is not None and c.lesson.voice.shape == (len(LINES), 192)
    assert c.lesson.face is not None and len(c.lesson.face) == LOOKS


def test_with_nothing_to_know_a_face_with_its_only_the_voice() -> None:
    c = Class(faces=False)
    c.repeats()
    assert c.lesson.over is How.DONE and c.lesson.face is None and EYES not in c.said


def test_nothing_else_can_ever_be_said_this_way() -> None:
    """It's the way round the check. So these are the words, and nothing is put in."""
    assert FIXED == {OPEN, AGAIN, EYES, THANKS, *LINES} and len(FIXED) == 12
    assert all(re.fullmatch(r"[A-Z][A-Za-z ,]+[.?]", x) for x in FIXED)
    code = Path(repeating.__file__).read_text()
    assert not re.search(r'\bf"|\.format\(|%', code)


def test_a_child_can_say_them() -> None:
    assert all(6 <= len(x.split()) <= 9 for x in LINES)


def test_what_isnt_the_sentence_isnt_learnt_from() -> None:
    c = Class()
    line = c.listens()
    assert c.say("can I have a biscuit please") is None
    assert c.say(f"{line} I feel sick") is not Read.EXACTLY
    c = Class()
    assert c.say(c.listens()) is Read.EXACTLY
    assert c.listens() == LINES[1]


@pytest.mark.parametrize("bad", ["short", "over him", "the first part"])
def test_what_he_hears_badly_has_to_be_said_again(bad: str) -> None:
    c = Class()
    line = c.listens()
    words = " ".join(line.split()[:5]) if bad == "the first part" else line
    seconds = 1.0 if bad == "short" else 2.5
    assert c.say(words, seconds=seconds, over=bad == "over him")
    assert c.listens() == line and c.said[-2:] == [AGAIN, line]


def test_if_they_say_it_along_with_him_he_waits_for_them_afterwards() -> None:
    c = Class()
    c.lesson.next()
    c.lesson.spoke(True)
    line = c.lesson.next()
    assert line == LINES[0] and c.say(line, over=True) is Read.EXACTLY
    c.lesson.spoke(True)
    assert c.lesson.next() is None  # he hasn't asked for it again
    c.say(line)
    assert c.lesson.next() == LINES[1]


def test_whoever_says_nothing_has_had_enough() -> None:
    c = Class()
    for _ in range(TRIES):
        assert c.listens() == LINES[0] and c.lesson.over is None
        c.now += WAITS
    assert c.lesson.next() is None and c.lesson.over is How.STOPPED


def test_whoever_cant_be_heard_is_told_so() -> None:
    c = Class()
    for _ in range(TRIES):
        c.say(c.listens(), seconds=1)
    assert c.lesson.over is How.COULDNT and c.lesson.voice is None


def test_somebody_else_who_says_one_of_them_isnt_learnt() -> None:
    c = Class()
    c.repeats(lambda i: A_FRIENDS if i == 3 else MINE)
    assert c.said == [OPEN, *LINES, LINES[3]] and c.lesson.looking


@pytest.mark.parametrize("theirs", [{3, 8}, {1, 3, 5}, {0, 2, 4, 6}])
def test_if_it_was_more_than_one_person_nobody_is_learnt(theirs: set[int]) -> None:
    c = Class()
    c.repeats(lambda i: A_FRIENDS if i in theirs else MINE)
    assert c.lesson.over is How.MIXED and c.lesson.voice is None


def test_nor_if_its_somebody_else_all_through() -> None:
    """Only whoever asked can know that, and it's asked once, about all eight."""
    asked: list[int] = []

    def theirs(each: Numbers) -> bool:
        asked.append(len(each))
        return False

    c = Class()
    c.lesson = Repeating(lambda: c.now, True, theirs=theirs)
    c.repeats(lambda i: A_FRIENDS if i == 3 else MINE)
    assert asked == [len(LINES)]
    assert c.lesson.over is How.MIXED and c.lesson.voice is None
    assert EYES not in c.said


def test_what_was_broken_off_he_says_again() -> None:
    c = Class()
    c.lesson.next()
    c.lesson.spoke(False)
    assert c.lesson.next() == LINES[0]
    c.lesson.spoke(False)
    assert c.lesson.next() == LINES[0]


def test_it_doesnt_go_on_for_ever() -> None:
    c = Class()
    c.say(c.listens())
    c.now = LASTS
    assert c.lesson.next() is None and c.lesson.over is How.COULDNT


def test_when_its_stopped_nothing_is_left() -> None:
    c = Class()
    c.repeats()
    c.lesson.stop()
    c.lesson.saw([look() for _ in range(LOOKS)])
    assert c.lesson.over is How.STOPPED and c.lesson.next() is None
    assert c.lesson.voice is None and c.lesson.face is None


def test_a_stop_counts_even_when_all_of_it_is_done() -> None:
    c = Class(faces=False)
    c.repeats()
    assert c.lesson.over is How.DONE
    c.lesson.stop()
    assert c.lesson.over is How.STOPPED and c.lesson.voice is None


def test_their_face_has_to_be_clear_and_theirs_alone() -> None:
    c = Class()
    c.lesson.saw([look() for _ in range(LOOKS)])  # before he has asked for it
    c.repeats()
    c.listens()
    c.lesson.saw([look(strength=10) for _ in range(LOOKS)])
    mine = [look() for _ in range(LOOKS - 1)]
    c.lesson.saw(mine)
    c.lesson.saw(mine)  # the same ones again
    assert c.lesson.over is None
    c.lesson.saw([look(3)])  # a friend leans in, and he begins again
    assert c.lesson.over is None
    c.lesson.saw([look() for _ in range(LOOKS)])
    assert c.lesson.over is How.DONE


def test_if_he_cant_see_them_he_has_their_voice() -> None:
    c = Class()
    c.repeats()
    for _ in range(TRIES):
        assert c.listens() == EYES
        c.now += WAITS
    assert c.lesson.next() is None and c.lesson.over is How.DONE
    assert c.lesson.face is None and c.lesson.voice is not None
