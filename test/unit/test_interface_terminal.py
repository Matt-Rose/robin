"""Somebody who types to him: what reaches the mind, and who it's said to be."""

import asyncio
import os

import pytest

from robin.between import ADULT, CERTAIN, CHILD, PERSON, Speaker
from robin.interface import terminal


def test_lines_come_as_they_are_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    reads, writes = os.pipe()
    os.write(writes, "one\n\ntwo \N{SNOWMAN}\n".encode() + b"\xff")
    os.close(writes)
    monkeypatch.setattr(terminal, "STDIN", reads)

    async def all_of_them() -> list[str]:
        return [said.words async for said in terminal.typed(Speaker(PERSON, CERTAIN))]

    lines = asyncio.run(all_of_them())
    assert lines == ["one", "", "two \N{SNOWMAN}", "\N{REPLACEMENT CHARACTER}"]


@pytest.mark.parametrize(
    ("adult", "supervised", "label"),
    [(True, False, ADULT), (False, True, CHILD), (False, False, PERSON)],
)
def test_only_the_switches_say_who_is_typing(
    adult: bool, supervised: bool, label: str
) -> None:
    assert terminal.typist(adult, supervised) == Speaker(label, CERTAIN)
