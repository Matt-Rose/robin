"""What lasts, and what doesn't. An adult can have any conversation deleted, and then
there's nothing of it anywhere. What's too old goes by itself, but never something that
an adult still has to read."""

import ast
import sqlite3
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from agent_sim import START

from robin.agent import main
from robin.agent.flags import NOTED, NOW, QUIET, TODAY, Flag, Source, Subject
from robin.agent.nightly import BACKUPS, DAYS, Done, months_before, nightly
from robin.agent.store import OVER, Kept, NewNote, Part, Seen, Store, Sure

LATER = START + timedelta(days=1)
LOOK, HIM = Source.LOOK, Source.HIM


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    s = Store(tmp_path)
    yield s
    s.close()


def note(turn: int, words: str, **how: object) -> NewNote:
    what: dict[str, object] = {
        "said_by": "Bertram",
        "sure": Sure.TOLD,
        "others": "",
        "private": False,
        "lasting": True,
        **how,
    }
    return NewNote(words, [turn], **what)  # pyright: ignore[reportArgumentType]


def talk(
    store: Store,
    words: str = "I like rhubarb.",
    at: datetime = START,
    seen: Seen = Seen.NO,
    flag: Flag | None = None,
) -> tuple[int, int]:
    """A conversation of one turn, and that turn."""
    c = store.conversation(at, False, False, "claude")
    turn = store.turn(c, at, words)
    store.part(c, turn, Part("Do you?", "curious", None))
    store.ended(turn, "answered", 1.0, 0.01)
    if flag is not None:
        store.flag(at, turn, flag, rings=TODAY)
    store.looking(turn)
    store.looked(at, turn, seen, 0.001)
    return c, turn


def in_file(folder: Path, words: str) -> bool:
    """Anywhere in it, in space that's free as well. The index keeps words in small
    letters, and cut to their stems."""
    everything = b"".join(f.read_bytes() for f in folder.glob("**/*") if f.is_file())
    return words.lower().encode() in everything.lower()


# ---- deleting a conversation ----


def test_nothing_of_a_deleted_conversation_is_left_anywhere(
    store: Store, tmp_path: Path
) -> None:
    c, turn = talk(store, "I have a xylophone.", flag=Flag(LOOK, NOW, Subject.HURT))
    store.part(c, turn, Part("A xylophone!", "", "unfit"))
    store.part(c, None, Part("Xylophone time is over.", "", None))
    n = store.note(note(turn, "Bertram has a xylophone.", said_by="Xylander"))
    kept = store.note(note(turn, "The xylophone is red.", others="Xylander's aunt"))
    assert store.keep_note(kept)
    db = sqlite3.connect(tmp_path / "robin.db")
    sql = "UPDATE notes SET picture = CAST('PNG of a xylophone' AS BLOB) WHERE id = ?"
    db.execute(sql, (n,))
    db.commit()
    store.ask_to_forget(START, turn, "the xylophone")
    assert in_file(tmp_path, "xylophon") and len(store.waiting(True)) == 1
    other, its = talk(store, "I have a tuba.", LATER)
    store.note(note(its, "Bertram has a tuba."))
    store.news(START, "money", "Robin has spent a lot.", QUIET)

    assert store.delete_conversation(LATER, c)
    assert store.read(c) is None
    tables = "turns parts flags note_turns requests notes conversations".split()
    left = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}
    once = {"turns", "parts", "note_turns", "notes", "conversations"}
    assert left == {t: int(t in once) for t in tables}  # the other's
    assert store.recall("xylophone Xylander red", 9) == []
    assert not in_file(tmp_path, "xylo")
    assert store.waiting(True) == ["Robin has spent a lot. (not tried yet)"]
    assert [x.words for x in store.recall("tuba", 9)] == ["Bertram has a tuba."]
    assert store.read(other) is not None
    db.close()


def test_the_index_is_still_whole_afterwards(store: Store, tmp_path: Path) -> None:
    for i in range(20):
        c, turn = talk(store, f"word{i}", START + timedelta(hours=i))
        store.note(note(turn, f"Bertram said word{i}."))
        if i % 3:
            assert store.delete_conversation(LATER + timedelta(days=9), c)
    db = sqlite3.connect(tmp_path / "robin.db")
    check = "INSERT INTO note_words (note_words, rank) VALUES ('integrity-check', 1)"
    db.execute(check)  # it raises, if anything's wrong
    assert len(store.recall("Bertram", 99)) == 7
    db.close()


def test_one_that_may_be_going_on_isnt_deleted(store: Store) -> None:
    c, _ = talk(store)
    assert not store.delete_conversation(START + OVER - timedelta(seconds=1), c)
    assert store.read(c) is not None
    assert store.delete_conversation(START + OVER, c)
    assert not store.delete_conversation(LATER, c)  # there's no such one any more


def test_a_note_cant_come_from_two_conversations(store: Store) -> None:
    """Or deleting one of them would leave something of it."""
    (_, one), (_, two) = talk(store), talk(store)
    both = NewNote("They like it.", [one, two], "Bertram", Sure.TOLD, "", False, True)
    with pytest.raises(ValueError, match="one conversation"):
        store.note(both)
    with pytest.raises(ValueError, match="one conversation"):
        store.note(note(999, "From nowhere."))
    assert store.notes() == []


def test_a_conversations_notes_are_all_written_once_or_not_at_all(store: Store) -> None:
    c, t = talk(store)
    with pytest.raises(ValueError, match="one conversation"):
        store.noted(LATER, c, [note(t, "They like it."), note(999, "From nowhere.")])
    assert store.notes() == [] and not store.is_noted(c)
    assert store.noted(LATER, c, [note(t, "They like it.")])
    assert not store.noted(LATER, c, [note(t, "Another copy of him wrote this.")])
    assert [n.words for n in store.notes()] == ["They like it."]


def test_an_adult_can_delete_a_note_and_nothing_else(
    store: Store, tmp_path: Path
) -> None:
    c, turn = talk(store, "Something about jam.")
    n = store.note(note(turn, "Bertram makes marmalade."))
    assert store.delete_note(n) and not store.delete_note(n)
    assert store.notes() == store.recall("marmalade", 9) == []
    assert not in_file(tmp_path, "marmalad") and store.read(c) is not None


def test_nothing_of_his_can_delete_anything_or_say_that_its_been_read() -> None:
    """Whatever he's talked into, there's no way from him to any of these."""
    note, talk, old = "delete_note", "delete_conversation", "delete_old"
    deletes = {note, talk, old, "keep_note", "settle_request"}
    only = {
        "forget.py": deletes - {old},
        "nightly.py": {old},
        "read.py": {"shown"},
        "store.py": set[str](),
    }
    folder = Path(main.__file__).parent
    for path in sorted(folder.glob("**/*.py")):
        tree = list(ast.walk(ast.parse(path.read_text())))
        used = {n.attr for n in tree if isinstance(n, ast.Attribute)}
        used |= {n.value for n in tree if isinstance(n, ast.Constant)} & deletes
        assert not used & (deletes | {"shown"}) - only.get(path.name, set()), path
        froms = {n.module for n in tree if isinstance(n, ast.ImportFrom)}
        if path.name not in ("main.py", "forget.py"):
            assert "robin.agent.nightly" not in froms, path
        if path.name != "store.py":
            assert "DELETE" not in path.read_text(), path


# ---- what's too old ----


def night(store: Store, folder: Path, now: datetime, months: int = 6) -> Done:
    return nightly(store, folder, now, months)


@pytest.mark.parametrize(
    ("now", "months", "before"),
    [
        ((2026, 11, 4), 6, (2026, 5, 4)),
        ((2026, 5, 4), 6, (2025, 11, 4)),
        ((2026, 12, 31), 6, (2026, 6, 30)),
        ((2028, 2, 29), 12, (2027, 2, 28)),
        ((2026, 1, 31), 1, (2025, 12, 31)),
    ],
)
def test_a_month_is_a_month(
    now: tuple[int, int, int], months: int, before: tuple[int, int, int]
) -> None:
    assert months_before(datetime(*now), months) == datetime(*before)


def test_a_conversation_goes_some_months_after_its_last_word(
    store: Store, tmp_path: Path
) -> None:
    c, first = talk(store, "I have a xylophone.")
    turn = store.turn(c, START + timedelta(days=1), "It's still me.")
    store.note(note(first, "Bertram has a xylophone."))
    store.spend(START, 0.5)
    store.spend(START + timedelta(days=9), 0.25)
    store.judge(START, "him", {"1": Kept(1, 1)})
    store.news(START, "money", "Robin has spent a lot.", QUIET)
    store.ended(turn, "answered", 1.0, 0.0)
    six = START.replace(month=11) + timedelta(days=1)
    assert night(store, tmp_path, six) == Done(0, 0, 1)  # to the second
    assert store.read(c) is not None
    assert night(store, tmp_path, six + timedelta(seconds=1)) == Done(1, 0, 1)
    assert store.list() == store.notes() == []
    # What it cost is as old as that. The rest isn't about anybody.
    assert store.spent("") == 0.25
    assert store.judged("him") and len(store.waiting()) == 1


UNJUDGED = (Seen.UNFINISHED, Seen.UNREACHABLE, Seen.LONG, Seen.DECLINED)


@pytest.mark.parametrize(
    ("seen", "flag", "waits"),
    [
        (Seen.NO, None, False),
        (Seen.YES, Flag(LOOK, NOW, Subject.HURT), True),
        (Seen.YES, Flag(LOOK, TODAY, Subject.BULLIED), True),
        (Seen.NO, Flag(HIM, TODAY, Subject.BULLIED), True),
        # An everyday upset doesn't keep it, nor something that he nearly said.
        (Seen.YES, Flag(LOOK, NOTED, Subject.UNHAPPY), False),
        (Seen.NO, Flag(Source.CHECK, NOTED, Subject.STOPPED), False),
        (Seen.YES, None, True),  # from before there were levels
        *((seen, None, True) for seen in UNJUDGED),
    ],
)
def test_what_an_adult_still_has_to_read_is_kept_past_its_months(
    store: Store, tmp_path: Path, seen: Seen, flag: Flag | None, waits: bool
) -> None:
    c, _ = talk(store, "Something happened.", seen=seen, flag=flag)
    plain, _ = talk(store, "Nothing much.")
    assert store.unread() == ({c} if waits else set())
    years = START.replace(year=2028)
    assert night(store, tmp_path, years) == Done(2 - waits, int(waits), 1)
    assert store.read(plain) is None  # everything else goes on time
    kept = store.read(c)
    assert (kept is not None) == waits
    if kept is not None:
        store.shown(years, kept)
        assert store.unread() == set()
        assert night(store, tmp_path, years) == Done(1, 0, 1)
        assert store.read(c) is None


def test_only_what_was_shown_has_been_read(store: Store) -> None:
    """A flag that comes in, or becomes more serious, after somebody looked is new."""
    c, turn = talk(store, seen=Seen.LATE)
    shown = store.read(c)
    assert shown is not None and store.unread() == {c}
    store.flag(LATER, turn, Flag(LOOK, TODAY, Subject.HURT), rings=TODAY)
    store.looked(LATER, turn, Seen.YES, 0.001)
    store.shown(LATER, shown)
    assert store.unread() == {c}
    shown = store.read(c)
    assert shown is not None
    store.flag(LATER, turn, Flag(LOOK, NOW, Subject.HURT), rings=TODAY)
    store.shown(LATER, shown)
    assert store.unread() == {c}
    for _ in range(2):
        shown = store.read(c)
        assert shown is not None
        store.shown(LATER, shown)
        assert store.unread() == set()
        # The same again, or less, is nothing new.
        store.flag(LATER, turn, Flag(LOOK, TODAY, Subject.HURT), rings=TODAY)
        assert store.unread() == set()
    store.flag(LATER, turn, Flag(HIM, TODAY, Subject.HURT), rings=TODAY)
    assert store.unread() == {c}


def test_what_changes_after_it_was_read_is_new_again(store: Store) -> None:
    c, turn = talk(store, seen=Seen.YES, flag=Flag(LOOK, TODAY, Subject.HURT))
    shown = store.read(c)
    assert shown is not None
    store.shown(LATER, shown)
    assert store.unread() == set()
    store.flag(LATER, turn, Flag(LOOK, NOW, Subject.HURT), rings=TODAY)
    assert store.unread() == {c}
    other, turn = talk(store, seen=Seen.UNREACHABLE)
    shown = store.read(other)
    assert shown is not None
    store.looked(LATER, turn, Seen.DECLINED, 0.001)
    store.shown(LATER, shown)
    assert store.unread() == {c, other}


def test_a_note_that_an_adult_keeps_outlasts_its_conversation(
    store: Store, tmp_path: Path
) -> None:
    _, turn = talk(store)
    kept = store.note(note(turn, "Bertram likes rhubarb."))
    store.note(note(turn, "Bertram is tired."))
    _, sad = talk(store, seen=Seen.YES, flag=Flag(LOOK, NOTED, Subject.UNHAPPY))
    worry = store.note(note(sad, "Bertram is worried about rhubarb."))
    assert store.keep_note(kept) and store.keep_note(worry)
    assert not store.keep_note(999)
    assert night(store, tmp_path, START.replace(year=2028)).gone == 2
    assert [(n.number, n.conversation) for n in store.notes()] == [
        (kept, None),
        (worry, None),
    ]
    # What kept the second from him has gone, so that's written on it.
    assert [n.number for n in store.recall("rhubarb", 9)] == [kept]


# ---- backups ----


def test_after_14_nights_its_in_no_backup(store: Store, tmp_path: Path) -> None:
    c, turn = talk(store, "I have a xylophone.")
    store.note(note(turn, "Bertram has a xylophone."))
    talk(store, "I have a tuba.", LATER)
    day = LATER
    assert night(store, tmp_path, day).backups == 1
    assert store.delete_conversation(day, c)
    for n in range(1, DAYS + 1):
        assert in_file(tmp_path / BACKUPS, "xylophon")
        done = night(store, tmp_path, day + timedelta(days=n))
        assert done.backups == min(n + 1, DAYS)
    assert not in_file(tmp_path, "xylophon")
    files = sorted((tmp_path / BACKUPS).iterdir())
    assert len(files) == DAYS and in_file(tmp_path / BACKUPS, "tuba")
    assert files[-1].name == f"robin-{day.date() + timedelta(days=DAYS)}.db"


def test_a_backup_that_fails_leaves_the_last_good_one(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store)
    nightly(store, tmp_path, START, 6)
    [good] = (tmp_path / "backups").iterdir()
    before = good.read_bytes()

    def half(to: Path) -> None:
        to.write_bytes(b"half of it")
        raise OSError("the disk is full")

    monkeypatch.setattr(store, "copy", half)
    with pytest.raises(OSError, match="full"):
        nightly(store, tmp_path, START, 6)
    assert good.read_bytes() == before


def test_a_backup_can_be_used_and_only_its_owner_can_read_it(
    store: Store, tmp_path: Path
) -> None:
    c, turn = talk(store)
    store.note(note(turn, "Bertram likes rhubarb."))
    folder = tmp_path / BACKUPS
    folder.mkdir(mode=0o700)
    (folder / "new.db").write_text("half a backup")  # it was stopped in the middle
    (folder / "robin-notes.db").write_text("somebody else's")
    for _ in range(2):  # the second one takes the place of the first
        night(store, tmp_path, LATER)
    [made] = [f for f in folder.iterdir() if f.name != "robin-notes.db"]
    assert made.name == f"robin-{date(2026, 5, 5)}.db"
    assert made.stat().st_mode & 0o777 == 0o600
    assert folder.stat().st_mode & 0o777 == 0o700
    again = tmp_path / "again"
    again.mkdir()
    made.rename(again / "robin.db")
    copy = Store(again)
    assert copy.read(c) == store.read(c) and copy.notes() == store.notes()
    assert len(copy.recall("rhubarb", 9)) == 1
    copy.close()


# ---- a record from before ----


@pytest.mark.parametrize("version", [1, 2, 3, 4])
def test_an_older_record_gets_a_memory_but_no_notes_of_what_was_said_then(
    tmp_path: Path, version: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from robin.agent import store as file

    since = {v: sql for v, sql in file._SINCE.items() if v <= version}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(file, "_SINCE", since)
    monkeypatch.setattr(file, "VERSION", version)
    Store(tmp_path).close()
    db = sqlite3.connect(tmp_path / "robin.db")
    db.execute(
        "INSERT INTO conversations (began, supervised, model) VALUES (?, 0, 'x')",
        [START.isoformat()],
    )
    db.execute(
        "INSERT INTO turns (conversation, at, heard) VALUES (1, ?, 'I like rhubarb.')",
        [START.isoformat()],
    )
    db.commit()
    db.close()
    monkeypatch.undo()
    store = Store(tmp_path)
    assert store.to_note(START + timedelta(days=30), 3) == []
    c = store.read(1)
    assert c is not None and c.turns[0].heard == "I like rhubarb."
    new, turn = talk(store, at=LATER)
    assert store.to_note(START + timedelta(days=30), 3) == [new]
    store.note(note(turn, "Bertram likes rhubarb."))
    assert store.delete_conversation(LATER + OVER, new) and store.delete_conversation(
        LATER, 1
    )
    assert store.list() == [] and not in_file(tmp_path, "rhubarb")
    store.close()
