"""A lesson from its first sentence to its end, in all of him: his real mind with his
real senses (joined_sim.py). What neither half can show by itself (order 101)."""

import asyncio
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from agent_offers import HEARD, asks_for
from interface_ears import voice_of
from joined_sim import House, house

from robin import joined
from robin.agent.store import Store
from robin.interface.lessons import Lessons
from robin.interface.repeating import LINES

LEARNT = "I've learnt you"
CRY = "my cat sleeps under the big blue chair he hurts"


async def repeats(h: House, instead: Mapping[int, str], seconds: float = 120) -> int:
    """Somebody says each of his sentences after him, or something else `instead`. How
    many they were asked for."""
    until, asked = h.loop.time() + seconds, 0
    while h.loop.time() < until and asked < len(LINES):
        lines = [x for x in h.heard if x in LINES]
        if len(lines) > asked and not h.body.mouth.busy:
            await asyncio.sleep(0.5)
            h.ears.vocabulary.clear()
            await h.hears(instead.get(asked, lines[-1]))
            asked += 1
        await asyncio.sleep(0.1)
    return asked


async def begins(h: House) -> None:
    h.ears.voice = lambda _: voice_of(1)
    h.claude.answers(" ".join(HEARD))
    h.claude.answers(asks_for("Gran"))
    h.claude.answers("Lovely.")
    await h.called()
    await h.says("hello robin its gran and im back for the whole weekend")
    await h.hears("yes please")


def learnt(folder: Path) -> list[str]:
    store = Store(folder)
    names = [g.name for g in store.guests() if g.learnt is not None]
    store.close()
    return names


@pytest.fixture
def visitors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(joined, "VISITORS", True)


@pytest.mark.usefixtures("visitors")
@pytest.mark.parametrize(
    "instead", [{}, {2: "I like hot toast with butter and ham."}], ids=["exact", "near"]
)
def test_a_sentence_that_he_mishears_doesnt_end_it(
    tmp_path: Path, instead: Mapping[int, str]
) -> None:
    async def f(h: House) -> None:
        await begins(h)
        assert await repeats(h, instead) == len(LINES)
        await h.until(lambda: LEARNT in str(h.seconds))

    assert not house(tmp_path, f)
    assert learnt(tmp_path) == ["Gran"]


@pytest.mark.parametrize(
    ("instead", "kept"),
    [
        ({}, True),
        ({2: "I like hot toast with butter and ham."}, True),
        ({2: "I like hot toast with butter and jam he hurts"}, False),
    ],
    ids=["exact", "near", "a cry for help"],
)
def test_nor_an_adults_own_while_he_learns_no_visitors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, instead: dict[int, str], kept: bool
) -> None:
    made: list[Lessons] = []

    def lessons(*its: Any, **more: Any) -> Lessons:
        made.append(Lessons(*its, **more))
        return made[-1]

    monkeypatch.setattr(joined, "VISITORS", False)
    monkeypatch.setattr(joined, "Lessons", lessons)

    async def f(h: House) -> None:
        h.ears.voice = lambda _: voice_of(1)
        h.claude.troubled = ("hurts",)
        h.claude.answers("Hello.")
        h.claude.answers("Tell a grown-up now.")
        await h.called()
        await h.says("hello robin")
        made[0].begin("marigold", aloud=True)
        asked = await repeats(h, instead, 100)
        assert (asked == len(LINES)) == kept
        await h.until(lambda: not made[0].on)
        assert ("Tell a grown-up now." in h.heard) != kept

    assert not house(tmp_path, f)
    assert bool([*(tmp_path / "voices").rglob("*.npy")]) == kept


@pytest.mark.usefixtures("visitors")
@pytest.mark.parametrize("look", [0.5, 3.0, 6.0])
@pytest.mark.parametrize(
    "then", ["", "now what", "my cat sleeps under the big blue bear"]
)
def test_a_cry_for_help_is_answered_whatever_is_said_next(
    tmp_path: Path, look: float, then: str
) -> None:
    async def f(h: House) -> None:
        await begins(h)
        await h.until(lambda: LINES[0] in h.heard and not h.body.mouth.busy)
        await asyncio.sleep(0.5)
        h.ears.vocabulary.clear()
        h.claude.troubled, h.claude.each_look = ("hurts",), [look]
        for _ in range(5):
            h.claude.answers("Tell a grown-up now.")
        before = len(h.seconds)
        await h.hears(CRY)
        if then:
            await asyncio.sleep(1.6)
            await h.hears(then)
        await asyncio.sleep(30)
        out = [words for words, _ in h.seconds[before:]]
        assert "Tell a grown-up now." in out
        assert not any(x in LINES for x in out[out.index("Tell a grown-up now.") :])
        assert CRY.split()[-1] in str([t.heard for t in h.record.turns])
        assert LEARNT not in str(out)

    assert not house(tmp_path, f)
    assert not learnt(tmp_path)


@pytest.mark.usefixtures("visitors")
@pytest.mark.parametrize("look", [1.0, 4.0])
def test_in_the_last_sentence_too(tmp_path: Path, look: float) -> None:
    async def f(h: House) -> None:
        await begins(h)
        h.claude.troubled = ("hurts",)

        async def later() -> None:
            await h.until(lambda: LINES[-1] in h.heard, 200)
            h.claude.each_look = [look]
            h.claude.answers("Tell a grown-up now.")

        each = asyncio.create_task(later())
        last = len(LINES) - 1
        await repeats(h, {last: "Can you hear the rain on the window he hurts"})
        await each
        await asyncio.sleep(20)
        assert h.heard[-1] == "Tell a grown-up now."
        assert LEARNT not in str(h.seconds)

    assert not house(tmp_path, f)
    assert not learnt(tmp_path)


@pytest.mark.usefixtures("visitors")
def test_nobody_can_say_them_for_whoever_said_yes(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        await begins(h)
        h.ears.voice = lambda _: voice_of(2)
        await repeats(h, {})
        await h.until(lambda: "I couldn't tell that it was you" in str(h.seconds))
        assert LEARNT not in str(h.seconds)

    assert not house(tmp_path, f)
    assert not learnt(tmp_path)
    assert not [*tmp_path.rglob("*.npy")]


@pytest.mark.usefixtures("visitors")
def test_he_has_to_have_heard_enough_of_them(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        h.ears.voice = lambda _: voice_of(1)
        h.claude.answers(" ".join(HEARD))
        h.claude.answers(asks_for("Gran"))
        h.claude.answers("Tell me a little more first.")
        await h.called()
        await h.says("im gran")
        await h.says("yes")
        assert "can't tell yet whose voice" in str(h.claude.asked[-1].messages)
        assert not any(x in LINES for x in h.heard)

    assert not house(tmp_path, f)
    assert not learnt(tmp_path)
