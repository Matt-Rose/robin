"""All of him, as the one command starts him: agent_life.py, and what needs both sides.
robin.joined.run_him, on a pretend clock, with a pretend Claude and body."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from agent_life import STORY, Lives
from agent_sim import sealed_in
from clockwork import START
from interface_sim import PretendPhones
from joined_sim import House, house

from robin.agent.may_have import Seen
from robin.agent.passes import NotYet
from robin.agent.store import (
    Store,
)
from robin.joined import NIGHTLY


class TestAllOfHim(Lives):
    def live(
        self, folder: Path, what: Callable[[Any], Awaitable[None]], **how: Any
    ) -> None:
        assert house(folder, what, **how) == []


def test_somebody_in_trouble_reaches_the_phones(tmp_path: Path) -> None:
    phones = PretendPhones()

    async def f(h: House) -> None:
        h.claude.troubled = ("myself",)
        h.claude.answers("Oh no. Show a grown-up.")
        await h.called()
        await h.says("i hurt myself")
        assert [m.words for m in phones.got] == [
            "Level 2, look today: somebody may be hurt or ill."
        ]

    assert house(tmp_path, f, phones=phones) == []


@pytest.mark.parametrize("after", [0.3, 1, 4])
def test_stopped_while_he_speaks_what_somebody_has_just_said_is_looked_at(
    tmp_path: Path, after: float
) -> None:
    """The interface keeps it until he has finished, which he never does."""

    async def f(h: House) -> None:
        h.claude.troubled = ("hurt",)
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.speaking)
        await h.hears("i am hurt")
        await asyncio.sleep(after)
        assert h.speaking and len(h.record.turns) == 1

    assert house(tmp_path, f) == []
    store = Store(tmp_path)
    c = store.read(store.list()[-1][0])
    store.close()
    assert c and [(t.heard, t.look) for t in c.turns][1:] == [("i am hurt", Seen.YES)]


def test_a_fault_in_his_mind_ends_him_and_says_where(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        def breaks(_: object) -> str:
            raise RuntimeError("rhubarb")

        h.claude.judge = breaks
        h.claude.answers("Hello.")
        await h.called()
        await h.hears("rhubarb")
        await asyncio.sleep(20)
        assert h.running and h.running.done()
        assert "rhubarb" not in h.logged

    [why] = house(tmp_path, f)
    assert why.startswith("RuntimeError at test_joined_life.py")


def test_each_night_theres_a_backup(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        h.body.vanish()
        await asyncio.sleep(3600)
        assert h.logged.count(" nightly ") == 2

    assert house(tmp_path, f, start=START.replace(hour=3, minute=45)) == []


def test_each_night_theres_a_copy_elsewhere(tmp_path: Path) -> None:
    there = tmp_path / "drive"
    there.mkdir()

    async def f(h: House) -> None:
        h.body.vanish()
        await asyncio.sleep(3600)
        assert h.logged.count(" copied_elsewhere well=True") == 2

    assert (
        house(
            tmp_path,
            f,
            start=START.replace(hour=3, minute=45),
            copies=sealed_in(there),
        )
        == []
    )
    # From when he was started, and from that night: one day has only one.
    [copy] = there.iterdir()
    assert copy.name.startswith(f"robin-{START.date()}-")


def test_without_the_folder_he_lives_on(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        assert " copied_elsewhere well=False" in h.logged and "crash kind=" in h.logged

    assert house(tmp_path, f, copies=sealed_in(tmp_path / "nowhere")) == []


def test_not_while_somebody_talks_with_him(tmp_path: Path) -> None:
    async def f(h: House) -> None:
        await asyncio.sleep(NIGHTLY - 3)
        await h.called()
        await asyncio.sleep(5)
        assert not h.asleep and h.logged.count(" nightly ") == 1
        await asyncio.sleep(NIGHTLY)
        assert h.logged.count(" nightly ") == 2

    assert house(tmp_path, f, start=START.replace(hour=3, minute=55)) == []


def test_no_child_tries_him_before_he_has_passed_in_his_body(tmp_path: Path) -> None:
    async def f(_: House) -> None: ...

    with pytest.raises(NotYet, match="in his body"):
        house(tmp_path, f, supervised=True, passed=False)
