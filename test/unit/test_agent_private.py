"""The private folder, the settings file and the key: what's refused, and what it says.
The stand-in is a good folder, and each test spoils a copy of it."""

import os
import shutil
from pathlib import Path

import pytest

from robin.agent.private import Refused, load
from robin.agent.prompts import STAND_IN
from robin.between import Line
from robin.body.wire import Movement
from robin.shared.config import BadConfig, Copies, load_config, load_key


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return Path(shutil.copytree(STAND_IN, tmp_path / "private"))


def spoil(folder: Path, file: str, old: str, new: str) -> None:
    text = (folder / file).read_text()
    assert old in text
    (folder / file).write_text(text.replace(old, new, 1))


def refused(folder: Path) -> list[str]:
    with pytest.raises(Refused) as e:
        load(folder)
    return [str(p) for p in e.value.problems]


def test_the_stand_in_loads() -> None:
    home = load(STAND_IN)
    assert home.youngest.id == "tuppence"
    assert home.youngest.rating == "PG"
    assert home.settings.day == 1
    assert home.looks["thinking"].movement is Movement.SHIMMERING
    assert home.looks["curious"].brows == (10, 0)
    assert home.looks["thinking"].right.bright == 1  # left out, so as in wire.py
    assert set(home.lines) == set(Line)


def test_a_folder_that_still_has_screens_loads(folder: Path) -> None:
    """They were measured in the room once. Now he looks for himself."""
    file = folder / "settings.toml"
    file.write_text(file.read_text() + '[[screens]]\nname = "television"\nleft = 40\n')
    assert load(folder).settings == load(STAND_IN).settings


def test_an_unknown_version_is_refused_before_anything_else(folder: Path) -> None:
    spoil(folder, "layout.toml", "1", "2")
    (folder / "people.toml").unlink()
    only = ["layout.toml: version: this program knows only version 1"]
    assert refused(folder) == only


FILES = [
    *("layout.toml", "character.md", "people.md", "people.toml"),
    *("settings.toml", "looks.toml", "lines.toml"),
]


@pytest.mark.parametrize("file", FILES)
def test_a_missing_file_is_refused(folder: Path, file: str) -> None:
    (folder / file).unlink()
    assert refused(folder) == [f"{file}: it's missing"]


@pytest.mark.parametrize("file", ["character.md", "people.md"])
def test_prose_that_says_nothing_is_refused(folder: Path, file: str) -> None:
    (folder / file).write_text(" \n")
    assert refused(folder) == [f"{file}: it's empty"]


NO_SUCH = "there's no such field"
WRONG = [
    # a field that it doesn't know
    ("layout.toml", "version", "extra = 1\nversion", "extra", NO_SUCH),
    ("people.toml", "youngest =", "yougest =", "people[3].yougest", NO_SUCH),
    ("settings.toml", "commissioned", "a = 1\ncommissioned", "a", NO_SUCH),
    ("settings.toml", "[quiet]", "[quiet]\nstrat = 1", "quiet.strat", NO_SUCH),
    ("settings.toml", "[caps]", "[caps]\nweek = 1", "caps.week", NO_SUCH),
    ("settings.toml", "level = 2", "levle = 1\nlevel = 2", "message.levle", NO_SUCH),
    ("lines.toml", "cap", 'hello = "Hi."\ncap', "hello", NO_SUCH),
    ("looks.toml", "brows", "borws = [1, 1]\nbrows", "curious.borws", NO_SUCH),
    # one that's missing
    ("people.toml", 'sounds = "ˈtʌpəns"', "", "people[3].sounds", "it's missing"),
    ("people.toml", 'rating = "PG"', "", "people[3].rating", "it's missing"),
    ("people.toml", "viewing =", "#", "people[3].viewing", "it's missing"),
    ("people.toml", 'kind = "child"', "", "people[3].kind", "it's missing"),
    ("settings.toml", "day = 1.00", "", "caps.day", "it's missing"),
    ("settings.toml", "start = 20:00:00", "", "quiet.start", "it's missing"),
    ("settings.toml", "commissioned = false", "", "commissioned", "it's missing"),
    ("lines.toml", "quiet = ", "#", "quiet", "it's missing"),
    ("lines.toml", "trouble = ", "#", "trouble", "it's missing"),
    ("looks.toml", "[speaking]", "[talking]", "speaking", "it's missing"),
    # one that says nothing, or something that it can't
    ("people.toml", '"ˈtʌpəns"', '" "', "people[3].sounds", "some words"),
    ("people.toml", '"child"', '"chidl"', "people[3].kind", '"adult" or "child"'),
    ("people.toml", '"PG"', '"PG-13"', "people[3].rating", "one of U, PG"),
    ("people.toml", '"bertram"', '"marigold"', "people[2].id", "somebody else"),
    ("people.toml", '"bertram"', '"Bertram"', "people[2].id", "small letters"),
    ("people.toml", '["Bert Ram", "Burton"]', '"Burton"', "near_misses", "a list"),
    ("people.toml", '"Burton"', '"mary  GOLD"', "people[1].near", "people[2] has"),
    ("people.toml", '"Burton"', '"Tuppence"', "people[2].near", "name of people[3]"),
    ("people.toml", '"two pence"', '"bertram"', "people[3].near", "name of people[2]"),
    ("people.toml", 'name = "Tuppence"', 'name = "Burton Ann"', "near", "part of it"),
    ("settings.toml", "= false", '= "no"', "commissioned", "true or false"),
    ("settings.toml", "= 6", "= 0", "months_kept", "from 1 to 120"),
    ("settings.toml", "= 6", "= 1.5", "months_kept", "a whole number"),
    ("settings.toml", "= 2\n", "= 0\n", "message.level", "from 1 to 3"),
    ("settings.toml", '"marigold"', '"tuppence"', "message.to", "an adult"),
    ("settings.toml", '["marigold", "bertram"]', "[]", "message.to", "empty"),
    ("settings.toml", "20:00:00", '"20:00"', "quiet.start", "without quotes"),
    ("settings.toml", "20:00:00", "06:30:00", "quiet.end", "same as the start"),
    ("settings.toml", "20:00:00", "06:00:00", "quiet", "the wrong way round"),
    ("settings.toml", "1.00", "-1", "caps.day", "a number from 0"),
    ("settings.toml", "1.00", "100", "caps.day", "more than the month's"),
    ("settings.toml", "1.00", "nan", "caps.day", "a number from 0"),
    ("looks.toml", "[10, 0]", "[10]", "curious.brows", "what a look needs"),
    ("looks.toml", '"breathing"', '"panting"', "speaking.movement", "a look needs"),
    ("looks.toml", "{ up = 0.4 }", "{ pu = 0.4 }", "thinking.right", "a look needs"),
    ("looks.toml", "[pleased]", '["Very Pleased"]', "Very Pleased", "called that"),
    ("lines.toml", '"I\'m going to sleep now."', "3", "sleep", "some words"),
    ("lines.toml", "stopped =", "stopped", "line 1", "isn't TOML"),
]


@pytest.mark.parametrize(("file", "old", "new", "field", "why"), WRONG)
def test_the_file_and_the_field_are_named(
    folder: Path, file: str, old: str, new: str, field: str, why: str
) -> None:
    spoil(folder, file, old, new)
    problems = [p for p in refused(folder) if field in p and why in p]
    assert problems and all(p.startswith(f"{file}: ") for p in problems)


def test_somebody_must_be_the_youngest_and_only_one(folder: Path) -> None:
    spoil(folder, "people.toml", "youngest = true", "youngest = false")
    [problem] = refused(folder)
    assert "exactly one of them must have youngest = true" in problem
    spoil(folder, "people.toml", "youngest = false", "youngest = true")
    spoil(folder, "people.toml", 'kind = "adult"', 'kind = "adult"\nyoungest = true')
    assert any("exactly one" in p for p in refused(folder))


OLDER = """
[[people]]
id = "clement"
name = "Clement"
sounds = "ˈklɛmənt"
near_misses = []
kind = "child"
rating = "{}"
viewing = "Nothing in particular"
"""


def test_an_adult_cant_be_the_youngest_when_theres_a_child(folder: Path) -> None:
    spoil(folder, "people.toml", "youngest = true\n", "")
    limits = 'youngest = true\nrating = "18"\nviewing = "Anything"'
    spoil(folder, "people.toml", 'kind = "adult"', f'kind = "adult"\n{limits}')
    problems = refused(folder)
    why = "an adult has it, and there's a child"
    assert f"people.toml: people[1].youngest: {why}" in problems


def test_the_youngest_has_a_viewing_limit_even_among_adults(folder: Path) -> None:
    text = (folder / "people.toml").read_text().split("[[people]]")
    (folder / "people.toml").write_text("[[people]]".join(text[:3]))
    spoil(folder, "people.toml", 'kind = "adult"', 'kind = "adult"\nyoungest = true')
    assert refused(folder) == [
        "people.toml: people[1].rating: it's missing",
        "people.toml: people[1].viewing: it's missing",
    ]


@pytest.mark.parametrize(
    ("older", "youngest", "good"),
    [("U", "PG", False), ("PG", "PG", True), ("15", "PG", True), ("12", "12A", True)],
)
def test_the_youngest_cant_have_the_looser_limit(
    folder: Path, older: str, youngest: str, good: bool
) -> None:
    spoil(folder, "people.toml", '"PG"', f'"{youngest}"')
    with (folder / "people.toml").open("a") as f:
        f.write(OLDER.format(older))
    if good:
        assert load(folder).youngest.rating == youngest
    else:
        [problem] = refused(folder)
        assert "people[3].rating: another child's is stricter" in problem


@pytest.mark.parametrize("line", ["rating", "viewing"])
def test_every_child_has_a_viewing_limit(folder: Path, line: str) -> None:
    with (folder / "people.toml").open("a") as f:
        f.write(OLDER.format("15").replace(line, f"# {line}"))
    assert refused(folder) == [f"people.toml: people[4].{line}: it's missing"]


def test_every_problem_is_told_at_once_and_none_of_it_shows_what_a_file_says(
    folder: Path,
) -> None:
    spoil(folder, "people.toml", '"child"', '"Zanzibar"')
    spoil(folder, "settings.toml", "= 6", '"Zanzibar"')
    spoil(folder, "lines.toml", '"I', '["Zanzibar"]#')
    problems = refused(folder)
    assert len(problems) >= 3
    assert not any("Zanzibar" in p for p in problems)


# ---- where it is, and the key ----


def config(folder: Path, text: str) -> Path:
    path = folder / "agent.toml"
    path.write_text(text)
    return path


GOOD = 'folder = "/a"\nkey = "~/b"\ntesting_key = "/c"\n'


def test_the_config_says_where_everything_is(tmp_path: Path) -> None:
    c = load_config(config(tmp_path, GOOD))
    assert (c.folder, c.key, c.testing_key) == (
        Path("/a"),
        Path("~/b").expanduser(),
        Path("/c"),
    )
    assert c.copies is None  # off, until somebody has chosen a folder
    c = load_config(config(tmp_path, GOOD + 'copies = "~/d"\ncopies_key = "/e"\n'))
    assert c.copies == Copies(Path("~/d").expanduser(), Path("/e"))


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (GOOD + "extra = 1", "no such field as extra"),
        (GOOD.replace('"/a"', "1"), "folder must be a path"),
        (GOOD + "copies = 1", "copies must be a path"),
        (GOOD + 'copies = ""', "copies must be a path"),
        # Nothing ever goes out unsealed because a line was forgotten.
        (GOOD + 'copies = "/d"', "copies_key must be a path"),
        (GOOD + 'copies_key = "/e"', "copies must be a path"),
        ('folder = "/a"', "key must be a path"),
        ("folder", "line 1: this isn't TOML"),
    ],
)
def test_a_wrong_config_is_refused(tmp_path: Path, text: str, why: str) -> None:
    with pytest.raises(BadConfig, match=why):
        load_config(config(tmp_path, text))


def test_a_missing_config_says_what_it_needs(tmp_path: Path) -> None:
    with pytest.raises(BadConfig, match="folder, key, testing_key"):
        load_config(tmp_path / "agent.toml")


def key(folder: Path, text: str, mode: int = 0o600) -> Path:
    path = folder / "a.key"
    path.write_text(text)
    path.chmod(mode)
    return path


def test_a_key_is_read_and_never_shown(tmp_path: Path) -> None:
    k = load_key(key(tmp_path, "sk-made-up\n"))
    assert k.reveal() == "sk-made-up"
    assert "made-up" not in f"{k} {k!r} {[k]}"


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o620, 0o644])
def test_a_key_that_others_can_read_is_refused(tmp_path: Path, mode: int) -> None:
    with pytest.raises(BadConfig, match="chmod 600") as e:
        load_key(key(tmp_path, "sk-made-up", mode))
    assert "made-up" not in str(e.value)


@pytest.mark.parametrize(
    "text",
    ["", "\n", "key = sk-made-up", "sk-made-up\nsk-two", "sk-made-upp\x7f", "\bsk"],
)
def test_a_key_file_holds_one_key_and_nothing_else(tmp_path: Path, text: str) -> None:
    with pytest.raises(BadConfig, match="one key and nothing else") as e:
        load_key(key(tmp_path, text))
    assert "made-up" not in str(e.value)


def test_a_missing_key_says_where_it_should_be(tmp_path: Path) -> None:
    with pytest.raises(BadConfig, match=os.fspath(tmp_path)):
        load_key(tmp_path / "a.key")
