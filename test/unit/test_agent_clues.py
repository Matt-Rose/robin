"""What Claude is told of whether something was meant for him, and that nobody else is
(order 102): robin.agent.clues."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from agent_alone import Alone, alone
from agent_sim import World

from robin.agent.clues import ELSEWHERE, THERE, meant
from robin.between import CERTAIN, PERSON, Clues, Said, Seen, Speaker

SOMEBODY = Speaker(PERSON, CERTAIN)
TELLY = Clues(False, frozenset({Seen.SCREEN, Seen.SOMEBODY}), True, 31.4)


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    w = World(tmp_path)
    yield w
    w.close()


def hears(w: World, words: str) -> None:
    w.claude.answers("I see.")
    w.runner.run(w.mind.hear(Said(words, SOMEBODY, clues=TELLY)))


@pytest.mark.parametrize(
    ("clues", "told"),
    [
        (None, {}),
        (Clues(), {}),
        (Clues(same_place=True), {"came_from": THERE}),
        (Clues(same_place=False), {"came_from": ELSEWHERE}),
        (Clues(seen=frozenset({Seen.PICTURE})), {"seen_there": ["a picture"]}),
        (Clues(seen=frozenset()), {}),  # it never says that nobody's there
        (Clues(over_him=True), {"began_while_you_spoke": True}),
        (Clues(since=0.2), {"seconds_after_you": 0}),
    ],
)
def test_it_says_only_what_somebody_could_tell(
    clues: Clues | None, told: dict[str, object]
) -> None:
    assert meant(clues) == ({"clues": told} if told else {})


def test_claude_is_told_and_nobody_else(w: World) -> None:
    hears(w, "Hello Robin.")
    hears(w, "And now the weather.")
    assert w.sent()["clues"] == {
        "came_from": ELSEWHERE,
        "seen_there": ["a screen", "somebody"],
        "began_while_you_spoke": True,
        "seconds_after_you": 31,
    }
    w.talk("goodbye")
    others = [*w.claude.checked, *w.claude.looked, *w.claude.noted]
    assert others
    for asked in others:
        for clue in (ELSEWHERE, "seen_there", "a screen", "seconds_after"):
            assert clue not in str(asked)


def test_what_is_surely_for_him_needs_none(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.clues = TELLY
        await h.called()
        for words in "Hello.", "And now the weather.":
            h.claude.answers("I see.")
            await h.says(words)
            assert ("clues" in h.sent()) == (words != "Hello.")
        h.claude.answers("I see.")
        await h.senses.hears("Robin, what's that?", named=True)
        await h.quiet()
        assert "clues" not in h.sent()

    alone(tmp_path, f)


def test_wherever_it_came_from_its_looked_at_for_trouble(w: World) -> None:
    hears(w, "Hello.")
    w.claude.troubled = ("hurts",)
    hears(w, "My arm hurts.")
    assert w.record.turns[-1].flags
