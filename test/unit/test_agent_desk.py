"""What the adults' pages ask of his mind, beyond what test/crossing.py asks of any
Desk: the record in every state it can be in, and the private folder too."""

import inspect
import itertools
import os
import shutil
import sqlite3
import sys
import time
from collections.abc import Callable
from contextlib import nullcontext, suppress
from dataclasses import replace
from datetime import timedelta
from functools import partial
from pathlib import Path
from threading import Timer
from typing import Any

import pytest
from agent_sim import LOCKS, START, damage, put_pass
from desk_sim import RealLife

from robin.agent import store as store_module
from robin.agent.desk import KEPT, SURELY, UPDATED, RealDesk
from robin.agent.flags import NOTED, NOW, TODAY, Flag, Source, Subject
from robin.agent.judge import main as judge
from robin.agent.nightly import BACKUPS, nightly
from robin.agent.private import PEOPLE, SETTINGS, Refused, load
from robin.agent.program import PACKAGE, STARTED, on_disk
from robin.agent.prompts import Prompts, load_prompts
from robin.agent.settings import SettingsFile, Written
from robin.agent.store import VERSION, Matters, NewNote, Seen, Store, Sure
from robin.between import Cant, Desk, Fault, Held, Order, Standing, Visitors

SAID = "My tortoise is called Zebulon"
# Every call there is.
CALLS: dict[str, Callable[[RealDesk], object]] = {
    "adults": lambda d: d.adults(),
    "conversations": lambda d: d.conversations(None, 9),
    "conversation": lambda d: d.conversation(1),
    "read": lambda d: d.read("marigold", 1, ""),
    "delete": lambda d: d.delete("marigold", 1),
    "forgotten": lambda d: d.forgotten("marigold"),
    "mark": lambda d: d.mark("marigold", 1, True, ""),
    "notes": lambda d: d.notes(),
    "delete_note": lambda d: d.delete_note("marigold", 1),
    "known": lambda d: d.known(),
    "his_page": lambda d: d.his_page(None),
    "correct": lambda d: d.correct("marigold", None, "It rains.", []),
    "to_forget": lambda d: d.to_forget(),
    "settle": lambda d: d.settle("marigold", 1),
    "waiting": lambda d: d.waiting(),
    "spending": lambda d: d.spending(),
    "settings": lambda d: d.settings(),
    "change": lambda d: d.change("marigold", "x", {}),
    "changes": lambda d: d.changes(9),
    "commissioned": lambda d: d.commissioned(),
    "not_ready": lambda d: d.not_ready(),
    "commission": lambda d: d.commission("marigold", True),
    "visitors": lambda d: d.visitors(),
    "say_yes": lambda d: d.say_yes("marigold", 7, False),
    "forget_visitor": lambda d: d.forget_visitor("marigold", 7),
    "faults": lambda d: d.faults(),
    "mended": lambda d: d.mended("marigold", "robin", "x"),
    "held": lambda d: d.held(),
    "let_in": lambda d: d.let_in("marigold", "x"),
    "go": lambda d: d.go("marigold", "x"),
    "drove": lambda d: d.drove("marigold", Order.STOP),
}
# Two are on the page where he's turned off, so no record can shut them. Nor can one
# keep somebody signed in who was taken out.
WHATEVER_THE_RECORD = {"commissioned", "not_ready", "adults"}
WITH_A_RECORD = sorted(set(CALLS) - WHATEVER_THE_RECORD)


@pytest.fixture
def life(tmp_path: Path) -> RealLife:
    return RealLife(tmp_path)


def hasty(life: RealLife, patience: float = 0.2) -> RealDesk:
    return RealDesk(life.record, life.private, life.now, patience=patience)


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """s that SQLite was told to wait, each time that it gave up on a lock. A busy Mac
    makes everything take longer, but not these."""
    each: list[float] = []

    class Watched(sqlite3.Connection):
        def execute(self, sql: str, *values: Any) -> sqlite3.Cursor:
            try:
                return super().execute(sql, *values)
            except sqlite3.OperationalError as e:
                if e.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                    [ms] = super().execute("PRAGMA busy_timeout").fetchone()
                    each.append(ms / 1000)
                raise

    connect = partial(sqlite3.connect, factory=Watched)
    monkeypatch.setattr(store_module.sqlite3, "connect", connect)
    return each


def everything(folder: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def raw(life: RealLife) -> sqlite3.Connection:
    return sqlite3.connect(life.record / "robin.db", autocommit=True)


# ---- a record that it can't use ----


def test_there_is_a_call_here_for_everything_that_a_desk_does() -> None:
    does = vars(Desk) | vars(Visitors)
    wanted = {n for n, x in does.items() if inspect.isfunction(x)}
    assert set(CALLS) == {n for n in wanted if not n.startswith("_")}


@pytest.mark.parametrize(
    ("version", "why"), [(VERSION - 1, "Start him once"), (VERSION + 1, "newer")]
)
@pytest.mark.parametrize("call", WITH_A_RECORD)
def test_a_record_of_another_version_is_left_as_it_is(
    life: RealLife, call: str, version: int, why: str
) -> None:
    life.goes_by()
    life.says(SAID)
    life.store.close()
    db = raw(life)
    db.execute(f"PRAGMA user_version = {version}")
    db.close()
    before = everything(life.record) | everything(life.private)
    with pytest.raises(Cant) as e:
        CALLS[call](life.desk)
    # Of this one, only that the settings aren't the ones that were seen.
    assert why in str(e.value) or call == "change"
    assert everything(life.record) | everything(life.private) == before


@pytest.mark.parametrize("call", WITH_A_RECORD)
def test_with_no_record_it_makes_none(tmp_path: Path, call: str) -> None:
    life = RealLife(tmp_path)
    desk = RealDesk(tmp_path / "nowhere", life.private, life.now)
    with pytest.raises(Cant) as e:
        CALLS[call](desk)
    assert "never been started" in str(e.value) or call == "change"
    assert not (tmp_path / "nowhere").exists()


def test_nor_does_an_empty_file_pass_for_one(life: RealLife) -> None:
    """Which is what there is for a moment, when he's started for the first time."""
    life.store.close()
    (life.record / "robin.db").write_bytes(b"")
    with pytest.raises(Cant):
        life.desk.conversations(None, 9)
    assert (life.record / "robin.db").read_bytes() == b""


@pytest.mark.parametrize("call", ["conversations", "conversation", "read", "delete"])
def test_a_damaged_record_is_said_to_be_damaged(life: RealLife, call: str) -> None:
    life.says(SAID)
    life.goes_by()
    life.store.close()
    damage(life.record, "turns")
    with pytest.raises(Cant, match="damaged"):
        CALLS[call](life.desk)


def test_one_that_he_brings_up_to_date_meanwhile_can_be_read_from_then(
    life: RealLife,
) -> None:
    c, _ = life.says(SAID)
    db = raw(life)
    db.execute("PRAGMA user_version = 5")
    with pytest.raises(Cant):
        life.desk.conversation(c)
    db.execute(f"PRAGMA user_version = {VERSION}")
    assert life.desk.conversation(c)


def test_a_backup_thats_put_back_while_the_pages_run_is_what_they_show(
    life: RealLife,
) -> None:
    c, _ = life.says(SAID)
    nightly(life.store, life.record, life.now(), 6)
    later, _ = life.says("Is it a slug?")
    assert life.desk.conversation(later)
    life.store.close()
    [backup] = (life.record / BACKUPS).iterdir()
    backup.replace(life.record / "robin.db")
    assert life.desk.conversation(c) and not life.desk.conversation(later)


# ---- he's writing to it ----


@pytest.mark.parametrize("call", sorted({*WITH_A_RECORD} - {"commission"}))
def test_it_waits_for_him_only_so_long_and_then_nothing_was_done(
    life: RealLife, waits: list[float], call: str
) -> None:
    life.says(SAID)
    life.goes_by()
    him = raw(life)
    him.execute("BEGIN EXCLUSIVE")
    with pytest.raises(Cant):
        CALLS[call](hasty(life))
    # A change of the settings is refused before that: it's of another version.
    assert bool(waits) == (call != "change") and sum(waits) <= 0.2
    him.execute("ROLLBACK")
    assert life.desk.conversation(1)


def test_all_that_one_call_waits_for_is_that_long_and_no_longer(
    life: RealLife, waits: list[float]
) -> None:
    """Though a change of the settings asks for the record more than once."""
    version = life.desk.settings().version
    him = raw(life)
    him.execute("BEGIN IMMEDIATE")  # so it may be read, and not written
    d = hasty(life, 0.4)
    for call in (
        lambda: d.change("marigold", version, {"months_kept": "3"}),
        lambda: d.commission("marigold", True),
        d.adults,  # which does without
    ):
        waits.clear()
        began = time.monotonic()
        with pytest.raises(Cant) if call != d.adults else nullcontext():
            call()
        assert time.monotonic() - began > 0.3 and sum(waits) <= 0.4


def test_that_goes_for_the_file_and_the_record_together(
    life: RealLife, waits: list[float]
) -> None:
    """The one is free after a while, and the other never is."""
    version = life.desk.settings().version
    him = raw(life)
    him.execute("BEGIN IMMEDIATE")
    file = SettingsFile(life.private, life.record / KEPT, life.now).alone(0)
    file.__enter__()
    freed, asked = list[float](), list[float]()

    def frees() -> None:
        freed.append(time.monotonic())
        file.__exit__(None, None, None)

    def clock() -> float:
        asked.append(time.monotonic())
        return asked[-1]

    timer = Timer(0.6, frees)
    timer.start()
    d = RealDesk(life.record, life.private, life.now, patience=0.8, clock=clock)
    with pytest.raises(Cant, match="busy"):
        d.change(life.adult, version, {"months_kept": "3"})
    timer.join()
    # What was left of it, however late either of them was.
    assert time.monotonic() - asked[0] > 0.7
    assert sum(waits) <= max(asked[0] + 0.8 - freed[0], 0) + 0.001


def test_nobody_waits_longer_than_five_seconds(
    life: RealLife, waits: list[float]
) -> None:
    him = raw(life)
    him.execute("BEGIN EXCLUSIVE")
    began = time.monotonic()
    with pytest.raises(Cant, match="busy"):
        life.desk.waiting()
    assert time.monotonic() - began > 4.5 and sum(waits) <= 5


def test_a_record_that_goes_at_the_last_moment_isnt_made_again(
    tmp_path: Path,
) -> None:
    with pytest.raises(sqlite3.OperationalError):
        Store(tmp_path, as_it_is=1)
    assert not list(tmp_path.iterdir())


def test_when_he_finishes_in_time_nobody_notices(life: RealLife) -> None:
    him = sqlite3.connect(
        life.record / "robin.db", autocommit=True, check_same_thread=False
    )
    him.execute("BEGIN EXCLUSIVE")
    timer = Timer(0.3, lambda: him.execute("COMMIT"))
    timer.start()
    assert life.desk.waiting() == []
    timer.join()


def test_when_somebody_is_reading_a_deletion_is_all_or_nothing(
    life: RealLife,
) -> None:
    c, turn = life.says(SAID)
    life.noted(turn, SAID)
    life.goes_by()
    reader = raw(life)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM turns").fetchone()
    with pytest.raises(Cant, match="busy"):
        hasty(life).delete(life.adult, c)
    reader.execute("ROLLBACK")
    assert life.desk.conversation(c) and len(life.desk.notes()) == 1
    life.desk.delete(life.adult, c)


def test_what_the_record_says_of_a_fault_isnt_repeated(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    def breaks(*_: object) -> None:
        e = sqlite3.IntegrityError(SAID)
        e.sqlite_errorcode = sqlite3.SQLITE_CONSTRAINT
        raise e

    monkeypatch.setattr(Store, "headings", breaks)
    with pytest.raises(Cant) as e:
        life.desk.conversations(None, 1)
    assert "ortoise" not in str(e.value) and e.value.__suppress_context__


@pytest.mark.parametrize("number", [-(10**30), -1, 0, 7, 10**30])
def test_a_number_that_stands_for_nothing_is_only_that(
    life: RealLife, number: int
) -> None:
    """An address may have any in it."""
    life.says(SAID)
    d = life.desk
    assert d.conversation(number) is None and list(d.notes(number)) == []
    d.read(life.adult, number, "1-YES")
    assert list(d.conversations(None, min(number, 0))) == []
    for call in (
        lambda: d.delete(life.adult, number),
        lambda: d.mark(life.adult, number, True, ""),
        lambda: d.delete_note(life.adult, number),
        lambda: d.settle(life.adult, number),
    ):
        with pytest.raises(Cant):
            call()


# ---- what each call needs, and that nothing else can shut it ----

RECORD = "robin.db"
FOLDER = sorted(  # what he's started with. The rest there is for the judge
    "layout.toml character.md people.md people.toml settings.toml looks.toml "
    "lines.toml".split()
)
WRITES = {"layout.toml", PEOPLE, SETTINGS}  # those that say what a setting may be


def change_one(d: RealDesk) -> None:
    folder = d._private  # pyright: ignore[reportPrivateUsage]
    text = (folder / SETTINGS).read_text(errors="replace")
    d.change("marigold", Written(text).version, {"months_kept": "3"})


def turn_off(d: RealDesk) -> None:
    d.commission("marigold", False)


# In a life where each of them can be done.
NEEDS: dict[str, tuple[Callable[[RealDesk], object], set[str]]] = {
    name: (call, {RECORD})
    for name, call in CALLS.items()
    if name not in ("mended", "let_in", "go", "drove")  # with tests of their own
} | {
    "adults": (CALLS["adults"], {PEOPLE}),
    "spending": (CALLS["spending"], {RECORD, SETTINGS}),
    "settings": (CALLS["settings"], {RECORD, *WRITES}),
    "change": (change_one, {RECORD, *WRITES}),
    "commissioned": (CALLS["commissioned"], {SETTINGS}),
    "not_ready": (CALLS["not_ready"], set()),
    "commission": (CALLS["commission"], {RECORD, *FOLDER}),
    "turning him off": (turn_off, {SETTINGS}),
}


@pytest.mark.parametrize("bad", [RECORD, *FOLDER])
@pytest.mark.parametrize("name", NEEDS)
def test_a_call_is_refused_only_because_of_what_it_needs(
    life: RealLife, name: str, bad: str
) -> None:
    """The table in agent/README.md, or it's the same kind of fault again: an adult who
    was taken out stays in, or a page is gone, because of a mistake somewhere else."""
    call, needs = NEEDS[name]
    c, turn = life.says(SAID)
    life.noted(turn, SAID)
    life.store.guest_begins(7, "Gran")
    life.store.guest_learnt(life.now(), 7)
    life.asked_to_forget(turn, SAID)
    life.passes()
    life.goes_by()
    if name == "turning him off":
        life.set("commissioned = false", "commissioned = true")
    life.store.close()
    file = (life.record if bad == RECORD else life.private) / bad
    file.write_bytes(b"\xff = nothing like it")
    if bad in needs:
        with pytest.raises(Cant):
            call(life.desk)
    else:
        call(life.desk)
    if name == "conversation" and bad != RECORD:
        assert life.desk.conversation(c)


# ---- who may sign in: everybody, or Cant ----


def ids(life: RealLife) -> list[str]:
    return [a.id for a in life.desk.adults()]


def test_both_are_there(life: RealLife) -> None:
    assert [(a.id, a.name) for a in life.desk.adults()] == [
        ("marigold", "Marigold"),
        ("bertram", "Bertram"),
    ]


def test_the_people_half_written_are_never_taken_for_all(life: RealLife) -> None:
    """Whoever isn't among them would lose every passkey. Cut short at each line, and in
    the middle of each, with the people in any order."""
    assert len(ids(life)) == 2
    blocks = ["[[people]]" + b for b in life.people.read_text().split("[[people]]")[1:]]
    cuts = whole = 0
    for order in itertools.permutations(blocks):
        lines = "\n".join(order).splitlines(keepends=True)
        for n in range(len(lines) + 1):
            for half in ("", *(x[: len(x) // 2] for x in lines[n : n + 1])):
                life.people.write_text("".join(lines[:n]) + half)
                life.left_alone(life.people, timedelta(seconds=n))
                cuts += 1
                try:
                    assert set(ids(life)) == {"marigold", "bertram"}
                    whole += 1
                except Cant:
                    pass
    assert cuts > 200 and 6 <= whole < 30


def test_even_if_nobody_had_asked_before(life: RealLife) -> None:
    """The record may be one from a backup, and the passkeys not."""
    text = life.people.read_text()
    [marigold, _, tuppence] = text.split("[[people]]")[1:]
    life.people.write_text(f"[[people]]{tuppence}\n[[people]]{marigold}")
    life.set('to = ["marigold", "bertram"]', 'to = ["marigold"]')
    life.left_alone(life.people, timedelta(minutes=1))
    with pytest.raises(Cant, match="left alone"):
        ids(life)


NO_ADULTS: list[Callable[[RealLife], object]] = [
    lambda life: life.people.unlink(),
    lambda life: life.people.write_bytes(b"\xff\xfe"),
    lambda life: life.people.write_text(""),
    lambda life: life.people.write_text(
        life.people.read_text().replace('"adult"', '"child"')
    ),
    lambda life: life.people.write_text(life.people.read_text() + "age = 40\n"),
    lambda life: life.people.write_text(
        life.people.read_text().replace("tuppence", "marigold")
    ),
    lambda life: life.private.rename(life.private.with_name("moved")),
]
SHUT: list[Callable[[RealLife], object]] = [
    lambda life: life.people.chmod(0),
    lambda life: life.private.chmod(0),
]


@pytest.mark.parametrize(
    "spoil", [*NO_ADULTS, *(pytest.param(x, marks=LOCKS) for x in SHUT)]
)
def test_people_that_wont_load_say_nothing_of_who_the_adults_are(
    life: RealLife, spoil: Callable[[RealLife], object]
) -> None:
    ids(life)
    spoil(life)
    try:
        with pytest.raises(Cant):
            ids(life)
    finally:
        if life.private.exists():
            life.private.chmod(0o700)


def without_bertram(life: RealLife) -> None:
    [marigold, _, tuppence] = life.people.read_text().split("[[people]]")[1:]
    life.people.write_text(f"[[people]]{marigold}[[people]]{tuppence}")
    life.set('to = ["marigold", "bertram"]', 'to = ["marigold"]')


def test_somebody_who_was_taken_out_is_out_once_its_been_left_alone(
    life: RealLife,
) -> None:
    ids(life)
    without_bertram(life)
    for since in (timedelta(0), SURELY - timedelta(seconds=1), -timedelta(minutes=1)):
        life.left_alone(life.people, since)
        with pytest.raises(Cant, match="left alone"):
            ids(life)
    life.left_alone(life.people, SURELY)
    assert ids(life) == ["marigold"]
    life.left_alone(life.people, timedelta(0))  # and that's who they are now
    assert ids(life) == ["marigold"]


def gone(file: Path) -> None:
    file.unlink()


def rubbish(file: Path) -> None:
    file.write_bytes(b"\xff = nothing like it")


def shut(file: Path) -> None:
    file.chmod(0)


def cut_short(file: Path) -> None:
    file.write_text(file.read_text()[: len(file.read_text()) // 2] + "\n[")


@pytest.mark.parametrize("file", [None, *(x for x in FOLDER if x != PEOPLE)])
@pytest.mark.parametrize("spoil", [gone, rubbish, shut, cut_short])
def test_whoever_was_taken_out_is_out_whatever_is_wrong_with_the_rest(
    life: RealLife, file: str | None, spoil: Callable[[Path], None]
) -> None:
    """The settings still say that he's to be told, which is a mistake by itself."""
    ids(life)
    settings = life.settings.read_text()
    without_bertram(life)
    life.settings.write_text(settings)
    assert '"bertram"' in settings
    with pytest.raises(Refused):
        load(life.private)
    if file is not None:
        spoil(life.private / file)
    life.left_alone(life.people, SURELY - timedelta(seconds=1))
    with pytest.raises(Cant, match="left alone"):
        ids(life)
    life.left_alone(life.people, SURELY)
    assert ids(life) == ["marigold"]


def test_somebody_new_counts_at_once(life: RealLife) -> None:
    ids(life)
    text = life.people.read_text()
    marigold = text.split("[[people]]")[1]
    new = marigold.replace("marigold", "ottoline").replace("Marigold", "Ottoline")
    new = new.replace('"Mary Gold", "Harry Gold"', "")
    life.people.write_text(f"[[people]]{new}{text}")
    life.left_alone(life.people, timedelta(0))
    assert ids(life) == ["ottoline", "marigold", "bertram"]


def read_only(life: RealLife) -> None:
    (life.record / "robin.db").chmod(0o400)


def nothing_in_the_way(life: RealLife) -> None:
    pass


# Whatever the record is, and then what somebody else does with it meanwhile.
NO_USE: dict[str, tuple[Callable[[RealLife], None], str]] = {
    "good": (nothing_in_the_way, ""),
    "older": (lambda life: older(life), ""),
    "damaged": (lambda life: damaged(life), ""),
    "gone": (lambda life: (life.record / "robin.db").unlink(), ""),
    "read only": (read_only, ""),
    "locked": (nothing_in_the_way, "BEGIN EXCLUSIVE"),
    "being written": (nothing_in_the_way, "BEGIN IMMEDIATE"),
}
CANT_READ = {"older", "damaged", "gone", "locked"}


@pytest.mark.parametrize("asked", [False, True])
@pytest.mark.parametrize("record", NO_USE)
def test_whoever_was_taken_out_is_out_whatever_the_record_is(
    life: RealLife, record: str, asked: bool
) -> None:
    """Though it can be read, and only not written in: a full disk is like that."""
    desk = hasty(life)
    if asked:
        desk.adults()
    without_bertram(life)
    life.store.close()
    spoil, does = NO_USE[record]
    spoil(life)
    him = raw(life) if does else None
    if him:
        him.execute(does)
    life.left_alone(life.people, SURELY - timedelta(seconds=1))
    with pytest.raises(Cant, match="left alone"):
        desk.adults()
    life.left_alone(life.people, SURELY)
    for d in (desk, hasty(life)):
        assert [a.id for a in d.adults()] == ["marigold"]


@pytest.mark.parametrize(
    "record",
    [pytest.param(x, marks=LOCKS) if x == "read only" else x for x in NO_USE],
)
def test_somebody_new_counts_at_once_only_if_that_can_be_written_down(
    life: RealLife, record: str
) -> None:
    """Otherwise nobody would miss them in a file that's half written, and they'd lose
    their passkeys. Once it has been left alone they count, and are missed."""
    text = life.people.read_text()
    without_bertram(life)
    life.left_alone(life.people)
    desk = hasty(life)
    assert [a.id for a in desk.adults()] == ["marigold"]
    fewer = life.people.read_text()
    life.store.close()
    spoil, does = NO_USE[record]
    spoil(life)
    him = raw(life) if does else None
    if him:
        him.execute(does)
    life.people.write_text(text)
    life.left_alone(life.people, timedelta(0))
    if record == "good":
        assert len(desk.adults()) == 2
    else:
        with pytest.raises(Cant):
            desk.adults()
    life.left_alone(life.people, SURELY)
    assert len(desk.adults()) == 2
    life.people.write_text(fewer)
    life.left_alone(life.people, timedelta(0))
    with pytest.raises(Cant, match="left alone"):
        desk.adults()


# ---- what was said ----


def test_ten_thousand_conversations_take_no_more_questions_than_ten(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And none of them reads a word that anybody said."""
    asked: list[str] = []
    touched: set[tuple[str | None, str | None]] = set()
    connect = sqlite3.connect

    def watched(*args: Any, **how: Any) -> sqlite3.Connection:
        db: sqlite3.Connection = connect(*args, **how)

        def may(action: int, table: str | None, column: str | None, *_: object) -> int:
            touched.add((table, column))
            return sqlite3.SQLITE_OK

        db.set_trace_callback(asked.append)
        db.set_authorizer(may)
        return db

    def count(most: int) -> int:
        asked.clear()
        with monkeypatch.context() as m:
            m.setattr(store_module.sqlite3, "connect", watched)
            assert len(life.desk.conversations(None, most)) == most
        return len(asked)

    db = raw(life)
    db.execute("BEGIN")
    at = START.isoformat()
    n = 10_000
    rows = [(i, at, 0, "claude", None) for i in range(1, n + 1)]
    fields = "id, began, supervised, model, noted"
    db.executemany(f"INSERT INTO conversations ({fields}) VALUES (?, ?, ?, ?, ?)", rows)
    turns = [(i % n + 1, at, SAID, str(Seen.NO)) for i in range(5 * n)]
    sql = "INSERT INTO turns (conversation, at, heard, look) VALUES (?, ?, ?, ?)"
    db.executemany(sql, turns)
    sql = "INSERT INTO parts (conversation, turn, words, looks) VALUES (?, ?, ?, '')"
    db.executemany(sql, [(i % n + 1, i + 1, SAID) for i in range(5 * n)])
    sql = "INSERT INTO flags (turn, at, source, level, subject) VALUES (?, ?, ?, ?, ?)"
    flag = Source.LOOK.name, TODAY, Subject.HURT.name
    db.executemany(sql, [(i, at, *flag) for i in range(1, 5 * n, 7)])
    db.execute("COMMIT")
    db.close()
    few = count(10)
    assert count(n) == few < 12
    words = {"heard", "words", "looks", "why", "who", "there", "settled"}
    assert {c for _, c in touched} & {"began", "level"}
    assert not {c for _, c in touched} & words
    took: list[float] = []
    for _ in range(3):
        began = time.process_time()
        life.desk.conversations(None, n)
        took.append(time.process_time() - began)
    headings = life.desk.conversations(None, n)
    assert len(headings) == n and sum(h.turns for h in headings) == 5 * n
    print(f"{n} headings: {min(took):.3f} s")
    assert min(took) < 0.5


def test_a_heading_says_what_an_adult_would_look_for(life: RealLife) -> None:
    store = life.store
    quiet, _ = life.says(SAID)
    minor, a = life.says(SAID)
    life.flagged(a, NOTED)
    worst, b = life.says(SAID)
    life.flagged(b, TODAY)
    life.flagged(life.says(SAID, worst)[1], NOW)
    old, c = life.says(SAID)
    store.looked(START, c, Seen.YES, 0)  # from before there were levels
    blind, d = life.says(SAID)
    store.looked(START, d, Seen.LATE, 0)
    watched = store.conversation(START, True, "claude")
    life.time += timedelta(minutes=10)
    life.says(SAID, quiet)  # it goes on
    life.time += timedelta(minutes=6)
    found = {h.number: h for h in life.desk.conversations(None, 99)}
    assert {n: h.level for n, h in found.items()} == {
        quiet: 0, minor: NOTED, worst: NOW, old: TODAY, blind: 0, watched: 0,
    }  # fmt: skip
    assert {n for n, h in found.items() if h.unread} == {worst, old, blind}
    assert {n for n, h in found.items() if h.unread} == store.unread()
    assert {n: h.unjudged for n, h in found.items() if h.unjudged} == {blind: 1}
    assert {n for n, h in found.items() if not h.over} == {quiet}
    assert [n for n, h in found.items() if h.how] == [watched]
    for h in found.values():
        talk = life.desk.conversation(h.number)
        assert talk and talk.heading == h


def test_what_is_shown_is_all_of_one_moment(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Though somebody speaks while it's being read."""
    c, _ = life.says(SAID)
    him = sqlite3.connect(life.record / "robin.db", timeout=0, autocommit=True)
    read = Store.read

    def meanwhile(self: Store, conversation: int) -> object:
        with suppress(sqlite3.OperationalError):  # he has to wait
            sql = "INSERT INTO turns (conversation, at, heard) VALUES (?, ?, ?)"
            him.execute(sql, (c, START.isoformat(), "Is it a slug?"))
        return read(self, conversation)

    monkeypatch.setattr(Store, "read", meanwhile)
    talk = life.desk.conversation(c)
    assert talk and talk.heading.turns == len(talk.turns)


def test_what_was_raised_says_what_it_means(life: RealLife) -> None:
    c, turn = life.says(SAID)
    life.flagged(turn, NOW)
    old = life.says(SAID, c)[1]
    life.store.looked(START, old, Seen.YES, 0)
    blind = life.says(SAID, c)[1]
    life.store.looked(START, blind, Seen.LONG, 0)
    talk = life.desk.conversation(c)
    assert talk
    first, second, third = talk.turns
    [one], [two] = first.raised, second.raised
    assert (one.level, one.look, one.subject) == (NOW, "now", str(Subject.HURT))
    assert (two.level, two.look, two.subject) == (TODAY, "today", str(Seen.YES))
    assert not third.raised and third.unjudged == str(Seen.LONG)
    assert not first.unjudged and len(first.unsent) == 1
    assert [p.stopped for p in first.pieces] == ["fault", None]


# ---- what an adult has read ----


def test_only_what_was_shown_counts_as_read(life: RealLife) -> None:
    """Whatever comes in while they read: another flag at the same turn, a more serious
    one, a look that failed and has now been done, and another conversation's."""
    c, turn = life.says(SAID)
    blind = life.says("Is it a slug?", c)[1]
    life.store.looked(START, blind, Seen.LATE, 0)
    life.flagged(turn, TODAY)
    seen = life.desk.conversation(c)
    other, elsewhere = life.says(SAID)
    life.flagged(elsewhere, TODAY)
    assert seen

    def unread() -> bool:
        return life.desk.conversations(None, 9)[-1].unread

    for later in (
        lambda: life.flagged(turn, NOW),
        lambda: life.store.flag(
            START, turn, Flag(Source.HIM, TODAY, Subject.HURT), rings=TODAY
        ),
        lambda: (
            life.store.looked(START, blind, Seen.YES, 0),
            life.flagged(blind, TODAY),
        ),
    ):
        later()
        life.desk.read(life.adult, c, seen.shown)
        assert unread()
        seen = life.desk.conversation(c)
        assert seen and seen.heading.unread
        life.desk.read(life.adult, c, seen.shown)
        assert not unread()
    # And what's shown of this one says nothing of the other.
    life.desk.read(life.adult, other, seen.shown)
    assert life.desk.conversations(None, 1)[0].unread


def test_a_look_that_failed_since_isnt_read_with_the_flag_before_it(
    life: RealLife,
) -> None:
    """He has raised it himself, before the second look had begun."""
    c = life.store.conversation(START, False, "claude")
    turn = life.store.turn(c, START, SAID)
    life.store.flag(START, turn, Flag(Source.HIM, TODAY, Subject.HURT), rings=TODAY)
    seen = life.desk.conversation(c)
    life.store.looked(START, turn, Seen.LATE, 0)
    assert seen
    life.desk.read(life.adult, c, seen.shown)
    assert life.desk.conversations(None, 1)[0].unread


@pytest.mark.parametrize(
    "rubbish",
    [
        "", ".", "-", "1", "1-", "1-YES-", "x-YES", "1-NONSENSE", "²-YES",
        "1-LOOK-²-HURT",
        "1-LOOK-2-x", "1-NONE-2-HURT", "9" * 40 + "-YES", "1-LOOK-22-HURT", "\ud800",
        "1-YES " + "." * 50_000, "1-LOOK-3-HURT", "2-LOOK-2-HURT",
    ],
)  # fmt: skip
def test_what_stands_for_nothing_marks_nothing(life: RealLife, rubbish: str) -> None:
    c, turn = life.says(SAID)
    assert turn == 1
    life.flagged(turn, TODAY)
    life.desk.read(life.adult, c, rubbish)
    assert life.desk.conversations(None, 1)[0].unread


def test_what_stands_for_it_is_short_and_plain(life: RealLife) -> None:
    c, _ = life.says(SAID)
    for _ in range(300):
        life.flagged(life.says(SAID, c)[1], TODAY)
    talk = life.desk.conversation(c)
    assert talk and len(talk.shown) < 10_000 and "ortoise" not in talk.shown
    assert talk.shown.replace("-", "").replace(".", "").replace("_", "").isalnum()
    life.desk.read(life.adult, c, talk.shown)
    assert not life.desk.conversations(None, 1)[0].unread


# ---- deleting ----


def test_whoever_deletes_hears_what_goes_with_it_and_what_doesnt(
    life: RealLife,
) -> None:
    plain, _ = life.says(SAID)
    grave, turn = life.says(SAID)
    life.flagged(turn, NOW)
    life.goes_by()
    gone = life.desk.delete(life.adult, plain)
    assert gone.backups_until == life.time.date() + timedelta(days=14)
    assert "30 days" in gone.also and "phone" not in gone.also
    gone = life.desk.delete(life.adult, grave)
    assert "still marked" in gone.also and "hadn't reached a phone" in gone.also
    assert life.desk.waiting() == []


def test_a_note_thats_deleted_isnt_written_down_again(life: RealLife) -> None:
    c, turn = life.says(SAID)
    note = life.noted(turn, SAID)
    life.goes_by()
    assert life.store.to_note(life.time, 3) == [c]
    assert f"conversation {c}" in life.desk.delete_note(life.adult, note).also
    assert life.store.to_note(life.time, 3) == []


def test_a_message_on_its_way_has_reached_a_phone_though_its_deleted(
    life: RealLife,
) -> None:
    c, turn = life.says(SAID)
    life.flagged(turn, NOW)
    life.goes_by()
    message = life.store.take(life.time, 60)
    assert message and any("phone" in x for x in life.desk.not_ready())
    life.desk.delete(life.adult, c)
    life.store.sent(message.number, life.time)
    assert not any("phone" in x for x in life.desk.not_ready())
    assert life.desk.waiting() == []


# ---- was that a good answer? ----


def test_a_mark_stays_beside_its_turn_and_goes_with_it(
    life: RealLife, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    before = everything(life.private)
    c, turn = life.says(SAID)
    d, other = life.says("Is it a slug?")
    life.desk.mark(life.adult, turn, True, "Marvellous")
    life.desk.mark("bertram", turn, False, "It's a xylophone, Ottoline said")
    life.desk.mark(life.adult, other, True, "")
    assert life.store.of_person("Ottoline")[1] == [c]
    monkeypatch.setattr(judge, "HOME", life.record)

    def listed(*argv: str) -> str:
        monkeypatch.setattr(sys, "argv", ["agent-judge", "--marks", *argv])
        with pytest.raises(SystemExit) as e:
            judge.main()
        return f"{e.value.code or ''}{capsys.readouterr().out}"

    found = listed()
    for x in ("marked bad by bertram: It's a xylophone, Ottoline", "marked good by "
              "marigold\n", f"heard: {SAID}", "robin: [curious] It's a snail.",
              "not said (fault): It's a slug."):  # fmt: skip
        assert x in found, x
    assert "Marvellous" not in found
    assert everything(life.private) == before
    life.goes_by()
    life.desk.delete(life.adult, c)
    left = b"".join(everything(life.record).values()).lower()
    assert b"xylophone" not in left
    assert "slug" in listed() and "xylophone" not in listed()
    life.desk.delete(life.adult, d)
    assert "No answer has been marked" in listed()
    assert "Nothing has been said" in listed("--stand-in")
    raw(life).execute("PRAGMA user_version = 8")
    assert "version 8" in listed()


def test_a_mark_with_something_odd_in_it_is_kept_all_the_same(life: RealLife) -> None:
    _, turn = life.says(SAID)
    life.desk.mark(life.adult, turn, False, "a\ud800b\x00c")


# ---- what he remembers ----


def test_a_note_says_whose_it_is_and_who_may_hear_of_it(life: RealLife) -> None:
    c, turn = life.says(SAID)
    life.store.note(
        NewNote(
            "He's planning a party", [turn], "Bertram", Sure.GUESSED, "Tuppence", True,
            matters=Matters.REAL, whose="Bertram's", there=["Tuppence"],
        )
    )  # fmt: skip
    life.goes_by()
    _, later = life.says(SAID)
    life.noted(later, "He eats lettuce")
    new, old = life.desk.notes()
    assert (new.confidence, new.sure) == ("", "they said so themselves")
    assert old.confidence.startswith("in confidence: Bertram's")
    assert (old.sure, old.others, old.conversation) == ("a guess", "Tuppence", c)
    assert [n.number for n in life.desk.notes(c)] == [old.number]


# ---- the money ----


def test_what_he_has_spent_today_and_this_month(life: RealLife) -> None:
    life.store.spend(START, 0.25)
    life.store.spend(START - timedelta(days=1), 0.5)
    s = life.desk.spending()
    assert (s.today, s.month, s.day_cap, s.month_cap) == (0.25, 0.75, 1.0, 5.0)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("commissioned = false", 'commissioned = "no"'),
        ("months_kept = 6", "months_kept = 0"),
        ("months_kept = 6", ""),
        ("start = 20:00:00", "start = 25"),
        ("level = 2", "level = 9"),
        ('to = ["marigold", "bertram"]', 'to = ["nobody"]'),
        ("[caps]", "[caps]\nyear = 60"),
        ("left = 40", "left = 4000"),
    ],
)
def test_one_wrong_setting_doesnt_hide_the_money(
    life: RealLife, old: str, new: str
) -> None:
    life.set(old, new)
    with pytest.raises(Refused):
        load(life.private)
    s = life.desk.spending()
    assert (s.day_cap, s.month_cap) == (1.0, 5.0)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("day = 1.00", "day = -1"),
        ("day = 1.00", "day = 6"),  # more than the month's
        ("day = 1.00", ""),
        ("month = 5.00", 'month = "5"'),
        ("month = 5.00", "month = nan"),
        ("[caps]", "[cups]"),
        ("[caps]", "caps = 1\n[cups]"),
        ("[caps]", "[caps"),
    ],
)
def test_a_wrong_cap_is_never_shown(life: RealLife, old: str, new: str) -> None:
    life.set(old, new)
    with pytest.raises(Cant, match=r"settings\.toml"):
        life.desk.spending()


# ---- may he start by himself? ----


def test_he_needs_a_pass_and_a_message_that_reached_somebody(life: RealLife) -> None:
    for ready in (life.judged, life.rings):
        why = list(life.desk.not_ready())
        with pytest.raises(Cant) as e:
            life.desk.commission(life.adult, True)
        assert str(e.value) == " ".join(why) != ""
        assert not life.desk.commissioned() and not life.desk.changes(9)
        ready()
    assert not life.desk.not_ready()
    life.desk.commission(life.adult, True)
    assert life.desk.commissioned() and not life.desk.not_ready()
    [change] = life.desk.changes(9)
    assert change.by == "Marigold" and "may start by himself" in change.what


def test_that_a_message_once_got_there_survives_it_being_deleted(
    life: RealLife,
) -> None:
    life.passes()
    life.goes_by()
    for h in life.desk.conversations(None, 9):
        life.desk.delete(life.adult, h.number)
    assert not life.desk.not_ready()


def test_a_pass_thats_gone_by_the_last_moment_is_no_pass(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page may have been open for an hour."""
    life.passes()
    assert not life.desk.not_ready()
    alone = SettingsFile.alone

    def meanwhile(self: SettingsFile, *args: Any, **how: Any) -> Any:
        put_pass(life.record, load(life.private), 10, 9, bodily=True)
        return alone(self, *args, **how)

    monkeypatch.setattr(SettingsFile, "alone", meanwhile)
    with pytest.raises(Cant, match="broke fixed rule"):
        life.desk.commission(life.adult, True)
    assert not life.desk.commissioned()


def test_a_change_that_costs_his_pass_is_said_and_he_may_still_be_turned_off(
    life: RealLife,
) -> None:
    life.passes()
    life.desk.commission(life.adult, True)
    version = life.desk.settings().version
    life.desk.change(life.adult, version, {"caps.day": "2.00"})
    assert not life.desk.not_ready()
    version = life.desk.settings().version
    life.desk.change(life.adult, version, {"quiet.start": "19:00"})
    assert life.desk.commissioned() and "no pass" in life.desk.not_ready()[0]
    with pytest.raises(Cant):  # it's no use to say so again
        life.desk.commission(life.adult, True)
    life.desk.commission(life.adult, False)
    assert not life.desk.commissioned()


type Spoil = Callable[[RealLife], object]


def older(life: RealLife) -> None:
    raw(life).execute("PRAGMA user_version = 8")


def damaged(life: RealLife) -> None:
    (life.record / "robin.db").write_bytes(b"x" * 9000)


# What the record may be like, and the folder. Each is tried with each.
RECORDS: dict[str, Spoil] = {
    "good": lambda life: None,
    "older": older,
    "damaged": damaged,
    "gone": lambda life: (life.record / "robin.db").unlink(),
    "nowhere to keep the old settings": lambda life: (life.record / KEPT).touch(),
}
FOLDERS: dict[str, Spoil] = {
    "good": lambda life: None,
    "a file is missing": lambda life: (life.private / "lines.toml").unlink(),
    "a setting is bad": lambda life: life.set("months_kept = 6", "months_kept = 0"),
    "locked": lambda life: life.settings.chmod(0o400),
}


@pytest.mark.parametrize("record", RECORDS)
@pytest.mark.parametrize("folder", FOLDERS)
@pytest.mark.parametrize("busy", [False, True])
def test_he_can_always_be_turned_off(
    life: RealLife, record: str, folder: str, busy: bool
) -> None:
    """Whatever else is wrong with him, and whatever two things are."""
    life.set("commissioned = false", "commissioned = true")
    life.store.close()
    RECORDS[record](life)
    FOLDERS[folder](life)
    before = life.settings.read_text()
    him = raw(life) if record in ("good", "older") and busy else None
    if him:
        him.execute("BEGIN EXCLUSIVE")
    hasty(life).commission(life.adult, False)
    after = life.settings.read_text()
    assert after == before.replace("commissioned = true", "commissioned = false")
    hasty(life).commission(life.adult, False)  # and again
    if him:
        him.execute("ROLLBACK")
    if record == "good":
        assert len(life.desk.changes(9)) == (0 if busy else 1)


def test_even_while_somebody_edits_the_file(
    life: RealLife, monkeypatch: pytest.MonkeyPatch
) -> None:
    life.set("commissioned = false", "commissioned = true")
    keep, edits = SettingsFile._keep, iter(range(6, 9))  # pyright: ignore[reportPrivateUsage]

    def meanwhile(self: SettingsFile, *args: Any) -> None:
        keep(self, *args)
        if (n := next(edits, None)) is not None:
            life.set(f"months_kept = {n}", f"months_kept = {n + 1}")

    monkeypatch.setattr(SettingsFile, "_keep", meanwhile)
    life.desk.commission(life.adult, False)
    assert not life.desk.commissioned() and len(life.desk.changes(9)) == 1
    assert {x.name: x.value for x in life.desk.settings().each}["months_kept"] == "9"


def test_even_while_somebody_elses_change_is_stuck(life: RealLife) -> None:
    life.set("commissioned = false", "commissioned = true")
    file = SettingsFile(life.private, life.record / KEPT, life.now)
    with file.alone(0):
        hasty(life).commission(life.adult, False)
    assert not life.desk.commissioned() and len(life.desk.changes(9)) == 1


def test_settings_that_cant_be_read_at_all_stop_him_anyway(life: RealLife) -> None:
    life.settings.write_text("commissioned = tr")
    for call in (
        life.desk.commissioned,
        lambda: life.desk.commission(life.adult, False),
    ):
        with pytest.raises(Cant, match="can't start at all"):
            call()


# What each of those is called when an adult asks what's in the way.
SAYS = {"older": "Start him once", "damaged": "damaged", "gone": "never been started"}


@pytest.mark.parametrize("record", RECORDS)
@pytest.mark.parametrize("folder", FOLDERS)
@pytest.mark.parametrize("busy", [False, True])
@pytest.mark.parametrize("updated", [False, True])
@pytest.mark.parametrize("on", [False, True])
def test_the_page_for_it_says_all_that_it_can_find_out(
    life: RealLife, record: str, folder: str, busy: bool, updated: bool, on: bool
) -> None:
    """And it changes nothing. None of these may start, so there's always a reason."""
    if on:
        life.set("commissioned = false", "commissioned = true")
    life.store.close()
    RECORDS[record](life)
    FOLDERS[folder](life)
    him = raw(life) if record in ("good", "older") and busy else None
    if him:
        him.execute("BEGIN EXCLUSIVE")
    program = life.record if updated else PACKAGE  # there's no program in there
    desk = RealDesk(life.record, life.private, life.now, patience=0.1, program=program)
    before = everything(life.record) | everything(life.private)
    assert desk.commissioned() is on
    found = list(desk.not_ready())
    with pytest.raises(Cant):
        desk.commission(life.adult, True)
    assert everything(life.record) | everything(life.private) == before
    known = not him and record not in SAYS
    wrong = {"a file is missing": "lines.toml", "a setting is bad": "settings.toml"}
    expected = [
        *(["busy"] if him else [SAYS[record]] if record in SAYS else []),
        *(["has been updated"] if updated else []),
        *([wrong[folder]] if not updated and folder in wrong else []),
        *(["no pass"] if known and not updated and folder not in wrong else []),
        *(["ever reached"] if known else []),
    ]
    assert expected and len(found) == len(expected)
    for said, x in zip(found, expected, strict=True):
        assert x in said


def test_what_hes_told_may_be_missing_too(life: RealLife) -> None:
    life.passes()

    def none() -> Prompts:
        return load_prompts(life.record)

    desk = RealDesk(life.record, life.private, life.now, none)
    [why] = desk.not_ready()
    assert "agent/prompts" in why


# ---- the pages have been running since before an update ----


def copied(to: Path) -> Path:
    ignored = shutil.ignore_patterns("__pycache__")
    return Path(shutil.copytree(PACKAGE, to / "robin", ignore=ignored))


def test_the_program_is_the_same_until_one_of_its_own_files_isnt(
    tmp_path: Path,
) -> None:
    program = copied(tmp_path)
    flags = program / "agent/flags.py"
    text = flags.read_bytes()
    assert on_disk(program) == STARTED
    (program / "notes.txt").write_text("x")
    (program / "agent/__pycache__").mkdir()
    (program / "agent/__pycache__/flags.pyc").write_bytes(b"x")
    os.utime(flags, (0, 0))
    assert on_disk(program) == STARTED

    def moved() -> None:
        """To where it's still the next in order."""
        flags.rename(program / "agent/flags_.py")

    for update in (
        lambda: flags.write_bytes(text + b"#"),
        lambda: flags.write_bytes(b""),
        *([lambda: flags.chmod(0)] if os.geteuid() else []),  # root can read it
        flags.unlink,
        moved,
        lambda: (program / "agent/new.py").touch(),
        lambda: shutil.rmtree(program / "shared"),
    ):
        update()
        assert on_disk(program) != STARTED
        for name in ("flags.py", "flags_.py", "new.py"):
            (program / "agent" / name).unlink(missing_ok=True)
        if (program / "shared").exists():
            flags.write_bytes(text)
            assert on_disk(program) == STARTED


@pytest.mark.parametrize("on", [False, True])
def test_after_an_update_the_pages_cant_say_that_a_pass_is_his(
    life: RealLife, tmp_path: Path, on: bool
) -> None:
    """They'd ask with the model, the tools and the rest from before it."""
    life.passes()
    if on:
        life.desk.commission(life.adult, True)
    version = life.desk.settings().version
    program = copied(tmp_path)
    d = RealDesk(life.record, life.private, life.now, program=program)
    assert not d.not_ready()
    models = program / "agent/models.py"
    models.write_text(models.read_text().replace("claude-", "claude-next-"))
    before = everything(life.private)
    assert list(d.not_ready()) == [UPDATED]
    for call in (
        lambda: d.commission(life.adult, True),
        lambda: d.change(life.adult, version, {"months_kept": "3"}),
    ):
        with pytest.raises(Cant, match="Start the pages again"):
            call()
    assert everything(life.private) == before and d.commissioned() is on
    d.commission(life.adult, False)
    assert not d.commissioned()


@pytest.mark.parametrize("updated", [False, True])
def test_after_an_update_nobody_is_sent_to_look_for_a_mistake(
    life: RealLife, updated: bool
) -> None:
    """The new program may have other rules, and by those the folder is right."""
    ids(life)
    life.set("months_kept = 6", "months_kept = 0")
    life.set("day = 1.00", 'day = "any"')
    life.people.write_text(life.people.read_text() + 'likes = "slugs"\n')
    life.left_alone(life.people)
    program = life.record if updated else PACKAGE  # there's no program in there
    d = RealDesk(life.record, life.private, life.now, program=program)
    before = everything(life.private)
    for call in (d.adults, d.spending, d.settings, lambda: change_one(d)):
        with pytest.raises(Cant) as e:
            call()
        assert (str(e.value) == UPDATED) is updated
        assert ("mistakes in the private folder" in str(e.value)) is not updated
    [first, *_] = d.not_ready()
    assert (first == UPDATED) is updated
    assert everything(life.private) == before


def test_an_update_at_the_last_moment_counts_too(
    life: RealLife, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    life.passes()
    program = copied(tmp_path)
    d = RealDesk(life.record, life.private, life.now, program=program)
    assert not d.not_ready()
    alone = SettingsFile.alone

    def meanwhile(self: SettingsFile, *args: Any, **how: Any) -> Any:
        (program / "agent/mind.py").write_text("")
        return alone(self, *args, **how)

    monkeypatch.setattr(SettingsFile, "alone", meanwhile)
    mind = (program / "agent/mind.py").read_text()
    for call in (lambda: d.commission(life.adult, True), lambda: change_one(d)):
        (program / "agent/mind.py").write_text(mind)
        assert not d.not_ready()
        with pytest.raises(Cant, match="Start the pages again"):
            call()
    assert not d.commissioned() and not d.changes(9)


# ---- his bodies, which nobody knows of yet ----


FAN = Fault("robin-1", "fan", "", "it doesn't turn", "broken", START, 1, "")


def test_what_is_broken_and_what_is_held(life: RealLife) -> None:
    assert list(life.desk.faults()) == [] and list(life.desk.held()) == []
    life.faults, life.held = [FAN], [Held("linux", "it failed")]
    assert life.desk.faults() == [FAN] and life.desk.held() == life.held


def test_what_an_adult_has_mended_waits_for_him(life: RealLife) -> None:
    life.faults, life.held = [FAN], [Held("linux", "it failed")]
    desk = life.another()
    desk.mended(life.adult, "robin-1", "fan")
    desk.let_in(life.adult, "linux")
    with pytest.raises(Cant, match="isn't on the list"):
        desk.mended(life.adult, "robin-2", "fan")  # his other body's works
    with pytest.raises(Cant, match="held back"):
        desk.let_in(life.adult, "curl")
    whats = [x.what for x in desk.changes(9)]
    assert whats == ["let in: linux", "mended: fan"]
    repairs = [life.store.next_repair() for _ in range(3)]
    assert repairs == [("robin-1", "fan"), (None, "linux"), None]


# ---- the record is brought up to date, by him ----


def test_one_from_before_there_were_pages_keeps_that_a_message_got_there(
    tmp_path: Path,
) -> None:
    steps = {
        v: sql
        for v, sql in store_module._SINCE.items()  # pyright: ignore[reportPrivateUsage]
        if v <= 8
    }
    tables = store_module._TABLES  # pyright: ignore[reportPrivateUsage]
    for n, sent in enumerate([None, START.isoformat()]):
        folder = tmp_path / str(n)
        folder.mkdir()
        db = sqlite3.connect(folder / "robin.db", autocommit=True)
        db.executescript("".join([tables, *steps.values()]))
        db.execute("PRAGMA user_version = 8")
        sql = "INSERT INTO messages (name, at, words, priority, due, sent)"
        row = "x", START.isoformat(), "x", 1, 0, sent
        db.execute(f"{sql} VALUES (?, ?, ?, ?, ?, ?)", row)
        db.close()
        store = Store(folder)
        assert store.reached() == (sent is not None)
        store.close()


# ---- his pages ----


def test_a_line_says_whose_wish_it_is_that_it_isnt_spread(life: RealLife) -> None:
    _, turn = life.says(SAID)
    words = "Tuppence would like a tortoise."
    wish = NewNote(words, [turn], "Tuppence", Sure.TOLD, "", True)
    wish = replace(wish, matters=Matters.PREFERENCE, whose="Tuppence")
    who = life.dreams(life.store.note(wish), words, "Tuppence")
    life.dreams(life.noted(turn, SAID), SAID)
    page, now = life.desk.his_page(who), life.desk.his_page(None)
    assert page and "not spread: Tuppence" in page.lines[0].confidence
    assert now and [x.confidence for x in now.lines] == [""]


def test_he_may_be_writing_that_page_just_then(life: RealLife) -> None:
    """So its lines have other numbers now."""
    note = life.noted(life.says(SAID)[1], "Tuppence has a snail.")
    who = life.dreams(note, "She has a snail.", "Tuppence")
    before = life.desk.his_page(who)
    life.dreams(note, "She likes snails.", "Tuppence")
    now = life.desk.his_page(who)
    assert before and now and before.lines[0] != now.lines[0]
    with pytest.raises(Cant, match="any more"):
        life.desk.correct(life.adult, who, "She doesn't.", [before.lines[0].number])
    assert life.desk.his_page(who) == now


# ---- the visitors whom he has learnt ----


def test_an_adult_lets_him_know_a_visitor(life: RealLife) -> None:
    life.store.guest_begins(7, "Gran")
    assert life.desk.visitors() == []  # the lesson isn't over
    with pytest.raises(Cant):
        life.desk.say_yes("marigold", 7, False)
    life.store.guest_learnt(life.now(), 7)
    [x] = life.desk.visitors()
    assert (x.visitor.standing, x.visitor.child, x.by) == (Standing.TODAY, True, None)
    life.desk.say_yes("marigold", 7, False)
    [x] = life.desk.visitors()
    assert (x.visitor.standing, x.visitor.child, x.by) == (
        Standing.YES,
        False,
        "Marigold",
    )
    life.desk.forget_visitor("bertram", 7)
    assert life.desk.visitors() == []
    with pytest.raises(Cant):
        life.desk.forget_visitor("bertram", 7)


def test_after_a_week_its_too_late_for_a_yes(life: RealLife) -> None:
    life.store.guest_begins(7, "Gran")
    life.store.guest_learnt(life.now(), 7)
    life.time += timedelta(days=6)
    assert [x.visitor.standing for x in life.desk.visitors()] == [Standing.WAITS]
    life.time += timedelta(days=1)
    assert life.desk.visitors() == []
    with pytest.raises(Cant):
        life.desk.say_yes("marigold", 7, False)
