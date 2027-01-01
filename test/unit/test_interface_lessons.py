"""An adult teaches him their voice: robin.interface.lessons."""

import asyncio
import json
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from interface_ears import voice_of

from robin.between import How
from robin.interface.hearing import Utterance
from robin.interface.learnt import Numbers
from robin.interface.lessons import LASTS, LINES, Lessons, Now, Read, Silent, ask
from robin.interface.together import judge
from robin.interface.whose_voice import Shelf, Voice, learnt, place

ADULTS = {"marigold": "Marigold", "bramble": "Bramble"}
MINE, A_CHILDS = voice_of(1, 0.9), voice_of(5)


class Class:
    def __init__(self, record: Path) -> None:
        self.record, self.now = record, 0.0
        self.lessons = Lessons(record, ADULTS, lambda: self.now)

    def say(
        self, words: str, voice: Numbers = MINE, seconds: float = 4, over: bool = False
    ) -> Read | None:
        said = Utterance(words, words, 0, seconds, False, over, None)
        return self.lessons.heard(replace(said, voices=(Voice(voice, seconds),)))

    def read(self, voice: Numbers = MINE) -> Read | None:
        return self.say(self.lessons.now().line, voice)


@pytest.fixture
def a(tmp_path: Path) -> Class:
    return Class(tmp_path)


@pytest.fixture
def short() -> Iterator[Path]:
    """A socket's path may only have 104 letters."""
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        yield Path(folder)


@pytest.mark.parametrize("line", range(len(LINES)))
@pytest.mark.parametrize(
    "more", ["help me", "help", "I feel sick", "999", "помогите", "no"]
)
def test_nothing_that_goes_with_the_sentence_is_kept_from_him(
    a: Class, line: int, more: str
) -> None:
    """Whatever is dropped is never looked at for somebody in trouble."""
    a.lessons.begin("marigold")
    for _ in range(line):
        assert a.read() is Read.EXACTLY
    words = LINES[line].split()
    for at in (0, 4, len(words)):
        said = " ".join([*words[:at], more, *words[at:]])
        assert a.say(said, seconds=1) is not Read.EXACTLY
    begins = " ".join([*words[:5], more])
    assert a.say(begins, seconds=1) is not Read.EXACTLY


def test_a_word_that_he_misheard_goes_to_him_and_counts(a: Class) -> None:
    a.lessons.begin("marigold")
    assert a.say("The cattle is on, and there are two clean cups beside the bread.")
    assert a.lessons.now().done == 1
    assert a.say("we walked down to the river") is Read.EXACTLY
    assert a.say("we walked down to the rover") is Read.NEARLY


def test_he_knows_the_voice_of_whoever_has_read_all_of_it(a: Class) -> None:
    assert a.lessons.begin("marigold") and a.lessons.on
    for i, line in enumerate(LINES):
        assert a.lessons.now() == Now("marigold", line, i)
        assert learnt(a.record, "marigold") is None
        assert a.read()
    assert not a.lessons.on and a.lessons.now() == Now()
    found = judge(Shelf(a.record, ADULTS).likes([Voice(MINE, 3)]), None)
    assert found.person == "Marigold" and found.sure > 0.95
    [kept] = place(a.record).iterdir()
    assert kept.stat().st_mode & 0o777 == 0o600
    assert place(a.record).parent.stat().st_mode & 0o777 == 0o700
    assert np.load(kept).shape == (len(LINES), 192)  # and no sound


def test_what_a_child_says_in_between_isnt_learnt_from(a: Class) -> None:
    """And his mind hears it: they may be hurt."""
    a.lessons.begin("marigold")
    a.read()
    before = a.lessons.now()
    for words in ("can I have a go", "I hurt my knee", "yes", LINES[0], LINES[5]):
        assert not a.say(words, A_CHILDS)
    assert a.lessons.now() == before


@pytest.mark.parametrize("theirs", [{1, 3, 5, 7}, {0, 1, 2, 3}, {0, 4, 6}])
def test_two_people_who_take_turns_arent_one(a: Class, theirs: set[int]) -> None:
    """Each of them is a part of the average, so nothing may be compared with that."""
    a.lessons.begin("marigold")
    for i in range(len(LINES)):
        a.read(A_CHILDS if i in theirs else MINE)
    assert a.lessons.on and learnt(a.record, "marigold") is None
    assert a.lessons.now().done <= len(LINES) - len(theirs)


def test_if_a_child_reads_one_that_one_has_to_be_read_again(a: Class) -> None:
    a.lessons.begin("marigold")
    for i in range(len(LINES)):
        a.read(A_CHILDS if i == 3 else MINE)
    now = a.lessons.now()
    assert now.line == LINES[3] and now.done == len(LINES) - 1
    assert "didn't sound like the rest" in now.why
    assert learnt(a.record, "marigold") is None
    a.read()
    assert learnt(a.record, "marigold")


@pytest.mark.parametrize(
    "heard",
    [
        "the kettle is on and there are two clean cups beside the bread",
        "The kettle's on, and there are two clean cups beside the bread.",
        "The kettle is on and there are two green cups beside the bread",
    ],
)
def test_he_may_mishear_a_word(a: Class, heard: str) -> None:
    a.lessons.begin("marigold")
    assert a.say(heard) and a.lessons.now().done == 1


def test_a_sentence_that_they_stop_in_isnt_for_his_mind_either(a: Class) -> None:
    a.lessons.begin("marigold")
    assert a.say("The kettle is on")
    assert a.lessons.now().done == 0 and "first part" in a.lessons.now().why
    assert not a.say("The kettle")  # that could be anything
    assert a.read() and a.lessons.now().done == 1 and not a.lessons.now().why


def test_what_he_hears_badly_has_to_be_read_again(a: Class) -> None:
    a.lessons.begin("marigold")
    line = LINES[0]
    assert a.say(line, over=True) and "speaking himself" in a.lessons.now().why
    assert a.say(line, seconds=1) and "too little" in a.lessons.now().why
    assert a.lessons.heard(Utterance(line, line, 0, 4, False, False, None))
    assert a.lessons.now().done == 0


def test_nothing_is_kept_of_a_lesson_that_isnt_finished(a: Class) -> None:
    a.lessons.begin("marigold")
    a.read()
    a.lessons.stop("bramble")  # it isn't theirs to stop
    assert a.lessons.on
    a.lessons.stop("marigold")
    assert not a.lessons.on and not a.say(LINES[1])
    a.lessons.begin("marigold")
    assert a.lessons.now().done == 0
    a.now = LASTS
    assert not a.lessons.on and not a.read()
    assert not place(a.record).exists()


def test_one_adult_at_a_time_and_nobody_else(a: Class) -> None:
    assert not a.lessons.begin("a-child") and not a.lessons.on
    assert a.lessons.begin("marigold") and not a.lessons.begin("bramble")
    assert a.lessons.now().person == "marigold"


def test_whose_lesson_it_is_isnt_shown_by_mistake(a: Class) -> None:
    a.lessons.begin("marigold")
    assert "marigold" not in repr(a.lessons.now())


# ---- from the page, which is another program ----


def test_one_that_he_gives_aloud_isnt_read_from_the_page(a: Class) -> None:
    assert a.lessons.begin("marigold", aloud=True) and a.lessons.aloud
    a.lessons.goes_on(3)
    assert a.lessons.now() == Now("marigold", done=3, aloud=True)
    assert a.say(LINES[0]) is None  # those are the page's sentences
    assert a.lessons.over(How.DONE, np.stack([MINE] * 8))
    assert learnt(a.record, "marigold") and a.lessons.now() == Now()


@pytest.mark.parametrize("how", [How.STOPPED, How.COULDNT, How.MIXED])
def test_if_it_came_to_nothing_the_page_says_why(a: Class, how: How) -> None:
    a.lessons.begin("marigold", aloud=True)
    assert not a.lessons.over(how, None)
    now = a.lessons.now()
    assert now.over and now.why and now.person == "marigold"
    assert not a.lessons.on and learnt(a.record, "marigold") is None
    assert a.lessons.begin("bramble") and not a.lessons.now().over


def test_the_page_begins_it_and_sees_how_it_stands(short: Path) -> None:
    a = Class(short)

    async def f() -> None:
        async with a.lessons.listening():
            assert await asyncio.to_thread(ask, short) == Now()
            begun = await asyncio.to_thread(lambda: ask(short, learn="marigold"))
            assert begun == Now("marigold", LINES[0])
            a.read()
            assert (await asyncio.to_thread(ask, short)).done == 1
            theirs = await asyncio.to_thread(lambda: ask(short, learn="bramble"))
            assert theirs.person == "marigold"
            assert (short / "run").stat().st_mode & 0o777 == 0o700
            with pytest.raises(Silent):
                await asyncio.to_thread(lambda: ask(short, forget="marigold"))
            assert await asyncio.to_thread(lambda: ask(short, stop="marigold")) == Now()

    asyncio.run(f())
    with pytest.raises(Silent):
        ask(short)


@pytest.mark.parametrize("junk", [b"", b"x", b"[]", b"1", b'{"learn": 1}', b'{"a": 0}'])
def test_junk_begins_nothing(a: Class, junk: bytes) -> None:
    with pytest.raises(ValueError):
        a.lessons.answer(junk)
    assert not a.lessons.on
    assert a.lessons.answer(json.dumps({}).encode()) == Now()
