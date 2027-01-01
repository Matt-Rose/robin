"""What Claude is told of who's there without a name to it: which of today's voices is
speaking (order 99), and who was there a few minutes ago (order 57). Both are a help in
talking. Neither is a reason to let anybody hear something again."""

import json
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, World, fact

from robin.agent.store import Note
from robin.between import ADULT, CERTAIN, PERSON, Lately, Said, Speaker, TodaysVoice

SOMEBODY = Speaker(PERSON, CERTAIN)
NELL = Speaker("Nell", CERTAIN)
BERTRAM = Speaker("Bertram", CERTAIN)
TWO = TodaysVoice(2, 0.9)


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[..., World]]:
    made: list[World] = []

    def make(start: datetime = START) -> World:
        made.append(World(tmp_path, start=start))
        return made[-1]

    yield make
    for w in made:
        w.close()


@pytest.fixture
def w(make: Callable[..., World]) -> World:
    return make()


def hears(w: World, words: str, **how: Any) -> None:
    w.claude.answers("I see.")
    w.runner.run(w.mind.hear(Said(words, how.pop("who", SOMEBODY), **how)))


def noted(w: World) -> list[dict[str, Any]]:
    """The turns, as whoever takes the notes was sent them."""
    return json.loads(w.claude.noted[-1].messages[0]["content"])["turns"]


def earlier(w: World) -> list[dict[str, Any]]:
    """What he has in mind of the day, at the start of the last conversation."""
    first = w.claude.asked[-1].messages[0]["content"]
    day = {} if isinstance(first, str) else json.loads(first[0]["text"])
    return [x for talk in day.get("earlier_today", []) for x in talk["said"]]


def test_claude_is_told_which_of_todays_voices_it_is(w: World) -> None:
    hears(w, "I'm Gran.", voice=TWO)
    assert w.sent()["voice"] == 2
    assert w.sent()["who"].startswith("not known")  # the number is no name
    hears(w, "Hello.")
    assert "voice" not in w.sent()


def test_so_is_whoever_takes_the_notes(w: World) -> None:
    hears(w, "I'm Gran.", voice=TWO)
    hears(w, "I've got a dog.")
    w.talk("goodbye")
    assert [x.get("voice") for x in noted(w)] == [2, None, None]


def test_a_sentence_that_goes_on_has_the_voice_of_all_of_it(w: World) -> None:
    hears(w, "I'm", voice=TWO)
    hears(w, "I'm Gran.", voice=TodaysVoice(3, 0.9), again=True)
    hears(w, "I'm Gran and", voice=TWO)
    hears(w, "I'm Gran and I'm old.", again=True)
    w.talk("goodbye")
    assert [x.get("voice") for x in noted(w)] == [3, None, None]


def test_he_still_knows_them_in_the_afternoon(w: World) -> None:
    hears(w, "I'm Gran.", voice=TWO)
    w.talk("goodbye")
    hears(w, "Hello again.", voice=TWO)
    assert [x.get("voice") for x in earlier(w)] == [2, None]


def test_but_not_once_he_has_been_switched_off(make: Callable[..., World]) -> None:
    """Then the numbers begin at 1 again, so voice 2 is somebody else."""
    w = make()
    hears(w, "I'm Gran.", voice=TWO)
    w.talk("goodbye")
    w.close()
    w = make(START + timedelta(hours=1))
    hears(w, "Hello.", voice=TWO)
    assert [x.get("voice") for x in earlier(w)] == [None, None]


def test_claude_is_told_who_was_there_lately(w: World) -> None:
    child = Speaker("Otis", 0.9)
    hears(w, "Whose go is it?", lately=(Lately(NELL, 20), Lately(child, 290)))
    assert w.sent()["lately_there"] == [
        {"who": "Nell", "how_sure": "sure", "minutes_ago": 1},
        {"who": "Otis", "how_sure": "fairly sure", "minutes_ago": 5},
    ]
    hears(w, "Whose?")
    assert "lately_there" not in w.sent()


def test_neither_lets_anybody_hear_a_confidence(w: World) -> None:
    """Somebody who was there a minute ago didn't hear what's being said now, and a
    voice without a name is nobody."""
    hears(w, "I've got a plan.", who=BERTRAM)
    company: dict[str, Any] = {"lately": (Lately(NELL, 1),), "voice": TWO}
    hears(w, "It's a secret plan.", who=BERTRAM, **company)
    for asked in w.claude.checked:
        assert "Nell" not in json.dumps(asked) and "voice" not in json.dumps(asked)
    for t in w.record.turns:
        assert [*t.there] == []
    how = {"told_in_front_of": ["Nell"], "in_confidence": True}
    w.claude.notes = [[fact("Bertram has a plan.", 2, whose="Bertram", **how)]]
    w.talk("goodbye")
    [n] = w.store.notes()
    assert (n.whose, [*n.there]) == ("Bertram", [])
    assert "lately" not in json.dumps(noted(w))


def secret(w: World, *lines: tuple[str, dict[str, Any]], **how: Any) -> Note:
    """These are said, and whoever takes the notes writes one from the second."""
    for words, one in lines:
        hears(w, words, **one)
    note = {"said_by": "Marigold", "whose": "Marigold", "in_confidence": True, **how}
    w.claude.notes = [[fact("Somebody broke the vase.", 2, **note)]]
    w.talk("goodbye")
    [n] = w.store.notes()
    return n


@pytest.mark.parametrize("words", ["I broke it.", "I broke it. Don't tell Marigold."])
def test_a_number_never_says_whose_secret_it_is(w: World, words: str) -> None:
    """A child may have got the number of the parent who said her name."""
    lines = ("Hello, it's Marigold.", {"voice": TWO}), (words, {"voice": TWO})
    n = secret(w, *lines)
    assert (n.whose, n.said_by) == (PERSON, PERSON)


def test_nor_who_heard_one(w: World) -> None:
    n = secret(
        w,
        ("Hello, it's Marigold.", {"voice": TWO}),
        ("I've got a plan.", {"who": BERTRAM}),
        ("Ooh, I won't tell.", {"voice": TWO}),
        said_by="Bertram",
        whose="Bertram",
        told_in_front_of=["Marigold"],
    )
    assert (n.whose, [*n.there]) == ("Bertram", [])


def test_in_the_small_hours_the_numbers_begin_again(make: Callable[..., World]) -> None:
    """In the middle of a conversation too. So then it's somebody else's."""
    w = make(START.replace(hour=3, minute=58))
    awake = Speaker(ADULT, CERTAIN)  # quiet hours aren't what this is about
    hears(w, "I'm Gran.", who=awake, voice=TWO)
    assert w.sent()["voice"] == 2
    w.wait(180)
    hears(w, "I'm not.", who=awake, voice=TWO)
    assert "voice" not in w.sent()
    w.talk("goodbye")
    assert [x.get("voice") for x in noted(w)] == [2, None, None]
