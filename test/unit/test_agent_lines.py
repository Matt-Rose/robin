"""The fixed lines, made beforehand."""

from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from types import MappingProxyType

import pytest
from agent_voice import Hum, sounds

from robin.agent import voice as v
from robin.agent.lines import ready
from robin.agent.private import Line
from robin.agent.sounds import Unsayable

LINES = {Line.GOODBYE: "Good night.", Line.QUIET: "Hello Robin, it's time to sleep."}
ONE = v.Choice("one", v.LIGHT)


@pytest.fixture(autouse=True)
def two_voices(monkeypatch: pytest.MonkeyPatch) -> None:
    two = {"one": v.Recipe((("x", 1),)), "two": v.Recipe((("y", 1),))}
    monkeypatch.setattr(v, "VOICES", two)


class Loads:
    def __init__(self) -> None:
        self.times = 0

    def __call__(self) -> v.Voice:
        self.times += 1
        return v.Voice(sounds(), Hum(), v.LIGHT)


def never() -> v.Voice:
    raise AssertionError("his voice isn't needed")


def test_the_second_time_they_need_no_voice(tmp_path: Path) -> None:
    load = Loads()
    first = ready(LINES, {}, ONE, tmp_path, load)
    assert load.times == 1 and all(x.sound for x in first.values())
    assert ready(LINES, {}, ONE, tmp_path, never) == first


def test_one_with_what_wakes_him_in_it_is_marked(tmp_path: Path) -> None:
    first = ready(LINES, {}, ONE, tmp_path, Loads())
    assert first[Line.QUIET].named and not first[Line.GOODBYE].named
    again = ready(LINES, {}, ONE, tmp_path, never)
    assert again[Line.QUIET].named and not again[Line.GOODBYE].named


def made(
    folder: Path,
    load: Loads,
    lines: Mapping[Line, str] = LINES,
    names: Mapping[str, str] = MappingProxyType({}),
    choice: v.Choice = ONE,
    chest: v.Chest = v.CHEST,
    maker: int = 1,
) -> set[str]:
    """The files that are there afterwards."""
    ready(lines, names, choice, folder, load, chest, maker)
    return {x.name for x in folder.iterdir()}


type Change = Callable[[Path, Loads], set[str]]


@pytest.mark.parametrize(
    "change",
    [
        partial(made, choice=v.Choice("two", v.LIGHT)),
        partial(made, choice=v.Choice("one", v.STRONG)),
        partial(made, names={"Robin": "ˈrɒbɪn"}),
        partial(made, lines=LINES | {Line.GOODBYE: "Good night, and sleep."}),
        partial(made, chest=v.Chest(hz=300)),
        partial(made, maker=99),
    ],
    ids=["voice", "effect", "a name", "words", "chest", "maker"],
)
def test_any_change_makes_them_again_and_the_old_ones_go(
    tmp_path: Path, change: Change
) -> None:
    before = made(tmp_path, Loads())
    load = Loads()
    after = change(tmp_path, load)
    assert load.times == 1 and len(after) == len(LINES) and after != before


def test_only_their_owner_can_read_them(tmp_path: Path) -> None:
    folder = tmp_path / "lines"
    ready(LINES, {}, ONE, folder, Loads())
    assert folder.stat().st_mode & 0o777 == 0o700
    assert {x.stat().st_mode & 0o777 for x in folder.iterdir()} == {0o600}
    assert not any("night" in x.name for x in folder.iterdir())


def test_a_line_that_cant_be_said_is_found_before_he_starts(tmp_path: Path) -> None:
    with pytest.raises(Unsayable):
        ready({Line.GOODBYE: "Good night, Zebulon."}, {}, ONE, tmp_path, Loads())
    assert not list(tmp_path.iterdir())
