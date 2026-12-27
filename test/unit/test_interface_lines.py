"""The fixed lines, made beforehand."""

from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from types import MappingProxyType

import pytest
from interface_voice import Hum, sounds

from robin.between import Line
from robin.interface import lines as lines_module, voice as v
from robin.interface.lines import PROGRAMS, maker, ready
from robin.interface.sounds import Sounds, Unsayable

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


def test_one_that_only_sounds_like_it_is_marked_too(tmp_path: Path) -> None:
    def load() -> v.Voice:
        known = {"hello": "həlˈQ", "robyn": "ɹˈɒbɪn"}
        return v.Voice(Sounds(known, lambda _: ""), Hum(), v.LIGHT)

    lines = {Line.QUIET: "Hello, Robyn."}
    assert ready(lines, {}, ONE, tmp_path, load)[Line.QUIET].named
    assert ready(lines, {}, ONE, tmp_path, never)[Line.QUIET].named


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
    made_by: str = "1",
) -> set[str]:
    """The files that are there afterwards."""
    ready(lines, names, choice, folder, load, chest, made_by)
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
        partial(made, made_by="2"),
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


def test_a_changed_rule_makes_them_again(tmp_path: Path) -> None:
    """How a figure is read, how a word is said: nobody has to remember to say so."""
    here = Path(lines_module.__file__).parent
    programs = tmp_path / "programs"
    programs.mkdir()
    for name in PROGRAMS:
        (programs / f"{name}.py").write_bytes((here / f"{name}.py").read_bytes())
    same = maker(programs)
    assert same == maker()
    assert {"figures", "sounds", "voice", "kokoro"} <= set(PROGRAMS)
    folder = tmp_path / "lines"
    for name in PROGRAMS:
        with (programs / f"{name}.py").open("a") as f:
            f.write("#")
        load = Loads()
        before = made(folder, Loads(), made_by=same)
        same = maker(programs)
        after = made(folder, load, made_by=same)
        assert load.times == 1 and not before & after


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
