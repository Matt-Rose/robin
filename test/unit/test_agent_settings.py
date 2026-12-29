"""An adult changes a setting on the pages: only that changes in the file, and it's all
done or none of it."""

import dataclasses
import os
import subprocess
import sys
import tomllib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from agent_sim import LOCKS, START
from desk_sim import RealLife

from robin.agent import settings
from robin.agent.desk import KEPT, RealDesk
from robin.agent.in_place import CantEdit, put, words
from robin.agent.passes import DOESNT_COUNT, fingerprint
from robin.agent.private import Settings, load
from robin.agent.prompts import load_prompts
from robin.agent.settings import EACH, SettingsFile
from robin.between import Cant, Value

COMMENTED = """\
# He's started with these.
commissioned = false  # until this is true he never starts by himself
months_kept = 6  # of what was said
goodbye = [  # said on their own
    "goodbye",  # the usual
    'bye # bye',  # with a hash in it, and "quotes" ] after it

    # the last one
    "go to sleep",
]  # and nothing more

[quiet]  # at night
start = 20:00:00  # after supper
end = 06:30:00  # before breakfast

[message]  # a phone
level = 2  # today
to = ["marigold", "bertram"]  # both

[caps]  # dollars
day = 1.00  # a day
month = 5.00  # a month

[[screens]]  # in degrees
name = "television"  # the big one
left = 40  # one way
right = 15  # the other
top = 20  # upwards
bottom = -10  # downwards
# The end.
"""
# Each comment that's in it. One has a hash before it that isn't its own.
COMMENTS = [line.split("# ")[-1] for line in COMMENTED.splitlines() if "# " in line]
NEW: dict[str, Value] = {
    "quiet.start": "21:15",
    "quiet.end": "07:00",
    "message.level": "3",
    "message.to": ("bertram",),
    "goodbye": ("ta-ta", 'say "bye"', "back\\slash", "Zoë"),
    "caps.day": "2.50",
    "caps.month": "12",
    "months_kept": "9",
}


@pytest.fixture
def life(tmp_path: Path) -> RealLife:
    return RealLife(tmp_path)


def change(life: RealLife, values: dict[str, Value]) -> None:
    life.desk.change(life.adult, life.desk.settings().version, values)


def values(life: RealLife) -> dict[str, Value]:
    return {x.name: x.value for x in life.desk.settings().each}


def left(life: RealLife) -> list[str]:
    """Files that nobody should find."""
    return [p.name for p in life.private.iterdir() if p.name.startswith(".")]


# ---- only that value changes ----


def test_there_is_a_new_value_here_for_each_setting() -> None:
    assert set(NEW) == {x.name for x in EACH}


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
@pytest.mark.parametrize("name", NEW)
def test_every_comment_survives_a_change_of_each(
    life: RealLife, name: str, ending: str
) -> None:
    before = COMMENTED.replace("\n", ending)
    life.settings.write_bytes(before.encode())
    was = values(life)
    change(life, {name: NEW[name]})
    after = life.settings.read_bytes().decode()
    assert values(life) == was | {name: values(life)[name]} != was
    for comment in COMMENTS:
        assert after.count(comment) == 1, comment
    assert ("\r" in after) == (ending == "\r\n")
    assert after.count("\r\n") == (after.count("\n") if ending == "\r\n" else 0)
    if name != "goodbye":  # which is on several lines
        pairs = zip(before.splitlines(), after.splitlines(), strict=True)
        assert sum(a != b for a, b in pairs) == 1


def test_all_of_them_at_once(life: RealLife) -> None:
    life.settings.write_text(COMMENTED)
    change(life, NEW)
    assert values(life) == NEW | {"caps.month": "12.00"}
    data = tomllib.loads(life.settings.read_text())
    assert data["screens"] == tomllib.loads(COMMENTED)["screens"]
    assert data["commissioned"] is False


@pytest.mark.parametrize(
    "text",
    [
        "caps = { day = 1.0, month = 5.0 }\n",  # on one line
        "[caps]\nmonth = 5.0\n",  # it isn't there
        "[[caps]]\nday = 1.0\n",  # one of several
        '[x]\ny = """\n[caps]\nday = 1.0\n"""\n',  # only in a text
    ],
)
def test_what_it_cant_follow_it_leaves_alone(text: str) -> None:
    with pytest.raises(CantEdit):
        put(text, {("caps", "day"): "2.0"})


@pytest.mark.parametrize(
    ("text", "new"),
    [
        ("caps.day=1#x", "caps.day=2.0#x"),
        ('caps."day" = 1', 'caps."day" = 2.0'),
        ("[ caps ]\n'day' = 1\t# x\n", "[ caps ]\n'day' = 2.0\t# x\n"),
        ("[a]\nday = 1\n[caps]\nday = 1", "[a]\nday = 1\n[caps]\nday = 2.0"),
        (
            "a = '''\n[caps]\nday = 1\n'''\n[caps]\nday = 1\n",
            "a = '''\n[caps]\nday = 1\n'''\n[caps]\nday = 2.0\n",
        ),
        (
            'a = "\\"\\n[caps]" # "\n[caps]\nday = 1_0.5\n[b]\nc = [{d = "]"}, 1]\n',
            'a = "\\"\\n[caps]" # "\n[caps]\nday = 2.0\n[b]\nc = [{d = "]"}, 1]\n',
        ),
    ],
)
def test_however_its_written(text: str, new: str) -> None:
    assert put(text, {("caps", "day"): "2.0"}) == new


@pytest.mark.parametrize("value", ["2\nmonth = 9", "2\n[more]\nx = 1"])
def test_only_that_value_changes_whatever_its_asked_to_write(value: str) -> None:
    text = "[caps]\nday = 1\n"
    with pytest.raises(CantEdit):
        put(text, {("caps", "day"): value})


def test_a_word_is_one_word_whatever_is_in_it() -> None:
    odd = ['"]', "\\", "#", "'", "é", "a, b"]
    assert tomllib.loads(f"x = {words(odd)}")["x"] == odd
    for bad in ("a\nb", "\x1b[2J", "\u202e", "\ud800"):
        with pytest.raises(CantEdit):
            words([bad])


# ---- a bad value ----


@pytest.mark.parametrize(
    "bad",
    [
        {"months_kept": "0"},  # the loader's own limits
        {"months_kept": "121"},
        {"months_kept": "6.5"},
        {"months_kept": "٣"},  # a digit, but not one of ours
        {"months_kept": ("6",)},
        {"months_kept": "6\n"},
        {"message.level": "4"},
        {"message.to": ()},
        {"message.to": ("tuppence",)},  # who isn't an adult
        {"message.to": ("zebulon",)},
        {"message.to": "marigold"},
        {"goodbye": ("bye", " ")},
        {"goodbye": ("bye\nbye",)},
        {"goodbye": "bye"},
        {"caps.day": "-1"},
        {"caps.day": "nan"},
        {"caps.day": "1e3"},
        {"caps.day": "1001"},
        {"caps.day": "1.005"},
        {"quiet.start": "24:00"},
        {"quiet.start": "20:00:00"},
        {"quiet.start": ""},
        {"commissioned": "yes"},  # that has a page of its own
        {"screens": "x"},
        {"": ""},
    ],
)
def test_a_bad_value_leaves_the_old_file_working(
    life: RealLife, bad: dict[str, Value]
) -> None:
    before = life.settings.read_bytes()
    with pytest.raises(Cant) as e:
        change(life, {"caps.month": "7.00", **bad})
    assert str(e.value)[0].isupper() and str(e.value).endswith(".")
    assert life.settings.read_bytes() == before
    assert list(life.desk.changes(9)) == [] and left(life) == []
    change(life, {"caps.month": "7.00"})
    assert values(life)["caps.month"] == "7.00"


def test_a_refusal_says_which_by_its_label_and_not_what_was_typed(
    life: RealLife,
) -> None:
    for bad in ("aubergine", "999"):
        with pytest.raises(Cant) as e:
            change(life, {"months_kept": bad})
        assert "How many months a conversation is kept" in str(e.value)
        assert bad not in str(e.value)


@pytest.mark.parametrize("file", ["lines.toml", "looks.toml", "character.md"])
def test_a_mistake_in_a_file_that_isnt_theirs_doesnt_stop_a_change(
    life: RealLife, file: str
) -> None:
    (life.private / file).write_text("")
    assert life.people.read_text().count("Marigold")
    change(life, {"months_kept": "9"})
    assert values(life)["months_kept"] == "9"
    [x] = life.desk.changes(9)
    assert x.by == "Marigold"


def test_the_settings_of_another_layout_arent_touched(life: RealLife) -> None:
    """These aren't its rules."""
    version = life.desk.settings().version
    before = life.settings.read_bytes()
    (life.private / "layout.toml").write_text("version = 99\n")
    for call in (
        life.desk.settings,
        lambda: life.desk.change(life.adult, version, {"months_kept": "9"}),
    ):
        with pytest.raises(Cant, match=r"layout\.toml"):
            call()
    assert life.settings.read_bytes() == before


def test_the_same_again_is_no_change(life: RealLife) -> None:
    life.set("day = 1.00", "day = 1")  # however it's written
    before = life.settings.read_bytes()
    change(life, values(life))
    assert life.settings.read_bytes() == before and not life.desk.changes(9)


# ---- who changed what ----


def test_who_changed_what_is_written_down_and_the_old_file_kept(
    life: RealLife,
) -> None:
    before = life.settings.read_text()
    change(life, {"caps.day": "2.00", "message.to": ("bertram",)})
    life.goes_by()
    life.desk.change("bertram", life.desk.settings().version, {"months_kept": "3"})
    last, first = life.desk.changes(9)
    assert (first.by, last.by) == ("Marigold", "Bertram")
    assert first.at == START and last.at == life.time
    assert "2.00. Was 1.00." in first.what
    assert "Bertram. Was Marigold, Bertram." in first.what
    assert life.desk.changes(1) == [last]
    kept = sorted((life.record / KEPT).iterdir())
    assert [p.stat().st_mode & 0o777 for p in kept] == [0o600] * 2
    assert kept[0].read_text() == before and "marigold" in kept[0].name


def test_the_file_stays_as_private_as_it_was(life: RealLife) -> None:
    life.settings.chmod(0o600)
    change(life, {"months_kept": "3"})
    assert life.settings.stat().st_mode & 0o777 == 0o600


def test_one_thats_a_link_stays_one(life: RealLife, tmp_path: Path) -> None:
    real = life.settings.rename(tmp_path / "elsewhere.toml")
    life.settings.symlink_to(real)
    change(life, {"months_kept": "3"})
    assert life.settings.is_symlink() and "months_kept = 3" in real.read_text()


# ---- somebody else is at it too ----


def test_a_file_edited_by_hand_in_between_is_never_written_over(
    life: RealLife,
) -> None:
    seen = life.desk.settings().version
    life.set("month = 5.00", "month = 6.00")
    with pytest.raises(Cant, match="since you looked"):
        life.desk.change(life.adult, seen, {"months_kept": "3"})
    assert values(life)["caps.month"] == "6.00" and values(life)["months_kept"] == "6"


def test_nor_one_edited_while_the_new_one_is_being_written(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    keep = SettingsFile._keep  # pyright: ignore[reportPrivateUsage]

    def edit(self: SettingsFile, *args: Any) -> None:
        keep(self, *args)
        life.set("month = 5.00", "month = 6.00")

    monkeypatch.setattr(SettingsFile, "_keep", edit)
    with pytest.raises(Cant, match="since you looked"):
        change(life, {"months_kept": "3"})
    assert values(life)["caps.month"] == "6.00" and values(life)["months_kept"] == "6"
    assert list(life.desk.changes(9)) == [] and left(life) == []


def did(desk: RealDesk, who: str, version: str, new: dict[str, Value]) -> bool:
    try:
        desk.change(who, version, new)
    except Cant:
        return False
    return True


def test_of_two_adults_at_the_same_moment_one_is_told_to_look_again(
    life: RealLife,
) -> None:
    desks, who = [life.another(), life.another()], ["marigold", "bertram"]
    for i in range(10):
        versions = [life.desk.settings().version] * 2
        new: list[dict[str, Value]] = [
            {"caps.day": f"{i + 2}.00"},
            {"caps.month": f"{i + 20}.00"},
        ]
        with ThreadPoolExecutor(2) as pool:
            done = list(pool.map(did, desks, who, versions, new))
        assert sorted(done) == [False, True]
        [(name, value)] = new[done.index(True)].items()
        assert values(life)[name] == value
        changes = life.desk.changes(99)
        assert len(changes) == i + 1 and left(life) == []
        assert changes[0].by.lower() == who[done.index(True)]


def test_while_somebody_elses_is_half_done_it_waits_and_then_says_so(
    life: RealLife,
) -> None:
    version = life.desk.settings().version
    hasty = RealDesk(life.record, life.private, life.now, patience=0.1)
    file = SettingsFile(life.private, life.record / KEPT, life.now)
    with file.alone(0):
        with pytest.raises(Cant, match="Somebody else"):
            hasty.change(life.adult, version, {"months_kept": "3"})
        assert values(life)["months_kept"] == "6"
    hasty.change(life.adult, version, {"months_kept": "3"})
    assert values(life)["months_kept"] == "3"


# ---- it goes wrong half way ----


@pytest.mark.parametrize("off", [False, True])
def test_a_crash_at_any_line_leaves_all_of_it_or_none(
    tmp_path: Path, off: bool
) -> None:
    """test/desk_crash.py says what has to be true after each."""
    script = Path(__file__).parents[1] / "desk_crash.py"
    done = subprocess.run(
        [sys.executable, script, tmp_path, *["off"] * off],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    before, after = map(int, done.stdout.split())
    assert before > 40 and after > 3


@pytest.mark.parametrize("call", ["open", "fchmod", "fsync", "replace", "access"])
@pytest.mark.parametrize("which", range(1, 5))
def test_whatever_the_disk_refuses_its_all_of_it_or_none(
    life: RealLife, monkeypatch: pytest.MonkeyPatch, call: str, which: int
) -> None:
    before, version = life.settings.read_bytes(), life.desk.settings().version
    real: Callable[..., Any] = getattr(os, call)
    calls: list[object] = []

    def refuses(*args: Any, **how: Any) -> Any:
        calls.append(args)
        if len(calls) == which:
            raise OSError(28, "aubergine")
        return real(*args, **how)

    with monkeypatch.context() as m:
        m.setattr(settings.os, call, refuses)
        try:
            life.desk.change(life.adult, version, {"months_kept": "3"})
        except Cant as e:
            assert "aubergine" not in str(e)
            assert life.settings.read_bytes() == before
            assert list(life.desk.changes(9)) == []
        else:
            assert values(life)["months_kept"] == "3"
            assert len(life.desk.changes(9)) == 1
    assert left(life) == []
    change(life, {"months_kept": "5"})
    assert values(life)["months_kept"] == "5"


@LOCKS
def test_a_locked_file_isnt_replaced(life: RealLife) -> None:
    life.settings.chmod(0o400)
    with pytest.raises(Cant, match="locked"):
        change(life, {"months_kept": "3"})
    assert values(life)["months_kept"] == "6" and left(life) == []


# ---- what a change does to his pass ----


def test_a_setting_costs_the_pass_just_when_it_says_so(life: RealLife) -> None:
    prompts = load_prompts()
    costs: set[str] = set()
    for x in life.desk.settings().each:
        before = fingerprint(prompts, load(life.private))
        change(life, {x.name: NEW[x.name]})
        assert (fingerprint(prompts, load(life.private)) != before) == x.costs_pass
        costs |= {x.name} if x.costs_pass else set()
    assert costs == {"quiet.start", "quiet.end", "message.level", "goodbye"}


def test_nor_do_the_two_that_the_pages_dont_change_cost_it(life: RealLife) -> None:
    prompts = load_prompts()
    before = fingerprint(prompts, load(life.private))
    life.set("commissioned = false", "commissioned = true")
    life.set("left = 40", "left = 41")
    assert fingerprint(prompts, load(life.private)) == before


def test_a_setting_that_nobody_has_thought_about_counts(life: RealLife) -> None:
    home, prompts = load(life.private), load_prompts()
    fields = {f.name for f in dataclasses.fields(Settings)}
    assert DOESNT_COUNT < fields
    assert fields - DOESNT_COUNT == {"quiet", "level", "goodbye"}
    more = dataclasses.make_dataclass(
        "More", [("mumbles", bool)], bases=(Settings,), frozen=True
    )
    old = {name: getattr(home.settings, name) for name in fields}
    found = [
        fingerprint(prompts, dataclasses.replace(home, settings=more(**old, mumbles=x)))
        for x in (False, True)
    ]
    assert found[0] != found[1]
