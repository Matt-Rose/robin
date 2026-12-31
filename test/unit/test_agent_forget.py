"""What lasts, and what doesn't. An adult can have any conversation deleted, and then
there's nothing of it anywhere. What's too old goes by itself, but never something that
an adult still has to read."""

import ast
import sqlite3
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from agent_sim import START, damage
from program import everything, imports, named

from robin.agent.flags import NOTED, NOW, TODAY, Flag, Source, Subject
from robin.agent.nightly import BACKUPS, DAYS, Done, months_before, nightly
from robin.agent.store import (
    OVER,
    Damaged,
    Kept,
    Matters,
    NewNote,
    Part,
    Seen,
    Settled,
    Store,
    Sure,
    Wanted,
)
from robin.between import ADULT, CERTAIN, PERSON, QUIET, Speaker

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
        "lasting": True,
        **how,
    }
    return NewNote(words, [turn], **what)  # pyright: ignore[reportArgumentType]


REAL: dict[str, object] = {"matters": Matters.REAL, "whose": "Bertram's"}


def talk(
    store: Store,
    words: str = "I like rhubarb.",
    at: datetime = START,
    seen: Seen = Seen.NO,
    flag: Flag | None = None,
) -> tuple[int, int]:
    """A conversation of one turn, and that turn."""
    c = store.conversation(at, False, "claude")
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
    store.note(note(turn, "The xylophone is red.", others="Xylander's aunt"))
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
    assert store.recall(Wanted(words="xylophone Xylander red"), 9) == []
    assert not in_file(tmp_path, "xylo")
    assert store.waiting(True) == ["Robin has spent a lot. (not tried yet)"]
    assert [x.words for x in store.recall(Wanted("tuba"), 9)] == ["Bertram has a tuba."]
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
    assert len(store.recall(Wanted("Bertram"), 99)) == 7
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
    both = NewNote("They like it.", [one, two], "Bertram", Sure.TOLD, "", True)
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
    assert store.delete_note(n) == (True, c) and store.delete_note(n) == (False, None)
    assert store.notes() == store.recall(Wanted("marmalade"), 9) == []
    assert not in_file(tmp_path, "marmalad") and store.read(c) is not None


def test_a_deleted_note_isnt_written_down_again(store: Store) -> None:
    """The conversation it came from is still there, for whoever takes the notes."""
    c, turn = talk(store)
    other, its = talk(store)
    n = store.note(note(turn, "Bertram makes marmalade.", asked=True))
    kept = store.note(note(its, "Bertram likes jam."))
    assert store.to_note(LATER, 3) == [c, other]
    assert store.delete_note(n) == (True, c)
    assert store.to_note(LATER, 3) == [other] and store.is_noted(c)
    # Somebody was at it already, and hadn't finished.
    assert not store.noted(LATER, c, [note(turn, "Bertram makes marmalade.")])
    assert [x.number for x in store.notes()] == [kept]
    # With its notes taken, there's nothing more to stop.
    assert store.noted(LATER, other, [note(its, "Bertram likes tea.")])
    assert store.delete_note(kept) == (True, None)


def test_no_number_is_ever_given_twice(store: Store, tmp_path: Path) -> None:
    """An adult may ask twice for the same thing to be deleted. And a message may be on
    its way when it's deleted."""

    def all_of_it() -> list[int]:
        flag = Flag(LOOK, NOW, Subject.HURT)
        c, turn = talk(store, flag=flag)
        n = store.note(note(turn, "Bertram likes rhubarb."))
        store.ask_to_forget(START, turn, "the rhubarb")
        [asked] = store.asked_to_forget()
        message = store.take(START, 60)
        assert message is not None
        return [c, turn, n, asked.number, message.number]

    before = all_of_it()
    assert store.delete_conversation(LATER, before[0])
    after = all_of_it()
    assert all(new > old for old, new in zip(before, after, strict=True))
    # So one that was being sent says nothing about the new one.
    store.sent(before[-1], LATER)
    assert len(store.waiting(True)) == 1
    assert store.delete_note(before[2]) == (False, None)
    assert not store.settle_request(LATER, before[3])
    assert not store.delete_conversation(LATER, before[0])
    assert store.delete_conversation(LATER, after[0])
    # A backup that's put back goes on from there too.
    store.copy(tmp_path / "copy.db")
    again = tmp_path / "again"
    again.mkdir()
    (tmp_path / "copy.db").rename(again / "robin.db")
    copy = Store(again)
    assert talk(copy)[0] > after[0]
    copy.close()


def test_nothing_of_his_can_delete_anything_or_say_that_its_been_read() -> None:
    """Whatever he's talked into, there's no way from him to any of these."""
    note, talk, old = "delete_note", "delete_conversation", "delete_old"
    right = "put_right"  # it takes a line off, and is believed before anybody
    deletes = {note, talk, old, "delete_person", "settle_request", right}
    only = {
        # The adults' pages, and only for them: nothing of his may import it.
        "agent/desk.py": {note, talk, "settle_request", "shown"},
        "agent/forget.py": deletes - {old, right},
        "agent/nightly.py": {old},
        "agent/put_right.py": {right},
        "agent/read.py": {"shown"},
        "agent/store.py": set[str](),
        # The adults' pages ask for it through a Desk. He can't import them.
        "interface/pages/his_mind.py": {note},
    }
    # The pages have a file of their own, of who may sign in.
    own = "agent/store.py", "interface/pages/accounts.py"
    files = everything("agent", "interface", "shared", "between.py", "joined.py")
    # The interface isn't there when his rules are broken on purpose.
    its = {x for x in only if x.startswith("agent/")}
    assert its <= {named(p) for p in files}
    for path in files:
        tree = list(ast.walk(ast.parse(path.read_text())))
        used = {n.attr for n in tree if isinstance(n, ast.Attribute)}
        used |= {n.value for n in tree if isinstance(n, ast.Constant)} & deletes
        assert not used & (deletes | {"shown"}) - only.get(named(path), set()), path
        if named(path) not in ("joined.py", "agent/forget.py", "agent/desk.py"):
            assert "robin.agent.nightly" not in imports(path), path
        if named(path) not in own:
            assert "DELETE" not in path.read_text(), path


# ---- all that's from or about one person ----


def test_all_from_or_about_somebody_goes_at_once(store: Store, tmp_path: Path) -> None:
    c, turn = talk(store, "It's Zoë. I like jam.")
    told, its = talk(store, "Bertram says hello.")
    # Nothing was noted of these two, and the second is still to be sorted.
    quiet, line = talk(store, "Zoe says hello.")
    done = [Settled(line, "Bertram", Sure.TOLD, Matters.NO)]
    assert store.noted(LATER, quiet, [], done)
    unsorted, _ = talk(store, "Where's Zoe?")
    other, plain = talk(store, "Nothing about anybody.")
    gone = [
        note(turn, "Somebody likes jam.", said_by="zoe"),
        note(its, "Bertram gave ZOË a hat."),
        note(its, "Bertram has a hat.", others="Nell and Zoe's aunt"),
        note(its, "Bertram has a plan.", **{**REAL, "whose": "Bertram's, not Zoë's"}),
        note(its, "Bertram has a cough.", **{**REAL, "there": ["Zoe"]}),
    ]
    stays = store.note(note(its, "Bertram saw Zoey, and a zoetrope."))
    for n in gone:
        store.note(n)
    found, talks = store.of_person(" Zoe ")
    assert len(found) == 5 and talks == [c, quiet, unsorted]
    assert store.delete_person("zoë") == 5
    assert [n.number for n in store.notes()] == [stays]
    assert store.recall(Wanted(words="jam hat plan cough"), 9) == []
    # And they aren't written down again, or in mind for the rest of the day.
    assert store.to_note(LATER, 3) == [other]
    assert store.noted(
        LATER, other, [], [Settled(plain, "Nell", Sure.TOLD, Matters.NO)]
    )
    [(_, day)] = [(t.began, t.turns) for t in store.day(START, None)]
    assert day is not None and [t.they for t in day] == ["Nothing about anybody."]
    # What was said is still there, for an adult to delete.
    assert store.read(c) is not None and told in {x[0] for x in store.list()}
    with pytest.raises(ValueError, match="no name"):
        store.delete_person("  ")


def test_whoever_spoke_is_somebody_too(store: Store) -> None:
    """Though nobody has said their name."""
    c = store.conversation(START, False, "x")
    store.turn(c, START, "Hello.", Speaker("Nell", 0.6))
    d = store.conversation(START, False, "x")
    turn = store.turn(d, START, "Hello.")
    store.part(d, turn, Part("Hello, Nell.", "", None))
    assert store.of_person("nell")[1] == [c, d]


def test_whoever_was_only_seen_is_somebody_too(store: Store) -> None:
    """Or a note that's written of it afterwards could still name them."""
    c = store.conversation(START, False, "x")
    there = [Speaker("Otis", CERTAIN), Speaker("Nell", 0.6)]
    turn = store.turn(c, START, "Hello.", Speaker("Bertram", CERTAIN), there)
    assert store.of_person("nell")[1] == [c]
    assert store.delete_person("Nell") == 0
    assert store.to_note(LATER, 3) == []
    assert not store.noted(LATER, c, [note(turn, "Bertram and Nell met.")])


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
    assert store.list() == [] and len(store.notes()) == 1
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


def test_a_request_to_forget_isnt_lost_before_somebody_settles_it(
    store: Store, tmp_path: Path
) -> None:
    c, turn = talk(store)
    talk(store, "Nothing much.")
    store.ask_to_forget(START, turn, "the rhubarb")
    [asked] = store.asked_to_forget()
    years = START.replace(year=2028)
    assert night(store, tmp_path, years) == Done(1, 1, 1)
    assert store.asked_to_forget() == [asked] and store.read(c) is not None
    assert store.settle_request(years, asked.number)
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


def test_what_he_remembers_outlasts_its_conversation(
    store: Store, tmp_path: Path
) -> None:
    """A visitor's too."""
    _, turn = talk(store)
    kept = store.note(note(turn, "Nell likes rhubarb.", said_by="Nell"))
    gone = store.note(note(turn, "Bertram is tired."))
    small = Flag(LOOK, NOTED, Subject.UNHAPPY)
    _, sad = talk(store, seen=Seen.YES, flag=small)
    worry = store.note(note(sad, "Bertram is worried about rhubarb.", **REAL))
    c, hurt = talk(store, seen=Seen.YES, flag=Flag(LOOK, TODAY, Subject.HURT))
    never = store.note(note(hurt, "Somebody hits Bertram with rhubarb."))
    talks = store.read(c)
    assert talks is not None
    store.shown(LATER, talks)
    assert night(store, tmp_path, START.replace(year=2028)).gone == 3
    assert [(n.number, n.conversation) for n in store.notes()] == [
        (n, None) for n in (kept, gone, worry, never)
    ]
    # What kept the last from him has gone with its turn, so that's written on it.
    assert {n.number for n in store.recall(Wanted("rhubarb"), 9)} == {kept, worry}
    assert [n.held for n in store.notes()] == [False, False, False, True]
    # And an adult can still delete one.
    assert store.delete_note(gone) == (True, None)
    assert {n.number for n in store.notes()} == {kept, worry, never}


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
    done = nightly(store, tmp_path, START, 6)
    assert [str(e) for e in done.troubles] == ["the disk is full"]
    assert done.backups == 1 and good.read_bytes() == before
    assert [*(tmp_path / "backups").iterdir()] == [good]  # not half of one either


@pytest.mark.parametrize("fails", ["copy", "delete_old", "an old backup"])
def test_whatever_fails_at_night_the_rest_is_done(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str
) -> None:
    """With a full disk, say, there's no new backup. The old ones go on time anyway, or
    what somebody deleted would never be gone."""
    c, _ = talk(store, "I have a xylophone.")
    folder = tmp_path / BACKUPS
    nightly(store, tmp_path, START, 6)
    [old] = folder.iterdir()
    if fails == "an old backup":
        old.unlink()
        old.mkdir()  # so it can't be unlinked
        (folder / "robin-2026-05-05.db").write_text("the next")
    else:

        def full(*_: object) -> None:
            raise OSError("the disk is full")

        monkeypatch.setattr(store, fails, full)
    late = START.replace(year=2028)
    done = nightly(store, tmp_path, late, 6)
    assert len(done.troubles) == 1 and isinstance(done.troubles[0], OSError)
    assert (store.read(c) is None) == (fails != "delete_old")
    new = folder / f"robin-{late.date()}.db"
    left = {*folder.iterdir()}
    if fails == "an old backup":
        assert left == {old, new}
    else:
        assert left == ({new} if fails == "delete_old" else set())
    assert done.backups == len(left)


@pytest.mark.parametrize("table", ["requests", "messages"])
def test_a_damaged_record_never_costs_the_last_good_backup(
    store: Store, tmp_path: Path, table: str
) -> None:
    talk(store)
    for days in (0, 1):
        night(store, tmp_path, START + timedelta(days=days))
    folder = tmp_path / BACKUPS
    good = folder / "robin-2026-05-05.db"
    before = good.read_bytes()
    damage(tmp_path, table)
    store = Store(tmp_path)  # or it may go by what it has already read
    late = START + timedelta(days=90)
    words = (
        "Robin's record is damaged, so it can't be backed up. The last good backup,"
        " from 5 May 2026, is kept."
    )
    for days in (0, 1):  # and it isn't told twice
        done = night(store, tmp_path, late + timedelta(days=days))
        assert any(isinstance(e, Damaged) for e in done.troubles)
        assert [*folder.iterdir()] == [good] and good.read_bytes() == before
        if table == "requests":
            assert store.waiting() == [f"{words} (not tried yet)"]
            assert not done.untold
        else:  # it can't even hold that
            assert done.untold == words
    store.close()


def test_damage_that_sqlite_would_copy_is_damage_too(
    store: Store, tmp_path: Path
) -> None:
    """A copy that has lost something would take the place of the good ones."""
    c, _ = talk(store)
    store.turn(c, START, "The index has its conversation, not its own number.")
    db = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    db.execute("PRAGMA writable_schema = ON")
    sql = "UPDATE sqlite_schema SET sql = replace(sql, '(conversation)', '(id)')"
    db.execute(f"{sql} WHERE name = 'turns_conversation'")
    db.close()
    broken = Store(tmp_path)
    assert broken.list()[0][0] == c
    with pytest.raises(Damaged):
        broken.copy(tmp_path / "copy.db")
    broken.close()
    assert not (tmp_path / "copy.db").exists()


def test_a_file_thats_nothing_like_a_record_is_damage(tmp_path: Path) -> None:
    (tmp_path / "robin.db").write_bytes(b"nothing like a record" * 99)
    with pytest.raises(Damaged):
        Store(tmp_path)


def test_without_any_backup_it_says_so(tmp_path: Path) -> None:
    Store(tmp_path).close()
    damage(tmp_path, "requests")
    store = Store(tmp_path)
    done = night(store, tmp_path, START)
    assert done.backups == 0 and "There's no backup" in store.waiting()[0]
    store.close()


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
    assert len(copy.recall(Wanted("rhubarb"), 9)) == 1
    copy.close()


# ---- a record from before ----


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5])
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
    # From version 5 on there would have been notes of it.
    assert store.to_note(START + timedelta(days=30), 3) == [1] * (version == 5)
    c = store.read(1)
    assert c is not None and c.turns[0].heard == "I like rhubarb."
    new, turn = talk(store, at=LATER)
    assert store.to_note(START + timedelta(days=30), 3)[-1] == new
    store.note(note(turn, "Bertram likes rhubarb."))
    assert store.delete_conversation(LATER + OVER, new) and store.delete_conversation(
        LATER, 1
    )
    assert store.list() == [] and not in_file(tmp_path, "rhubarb")
    store.close()


GONE = {"adult", "private", "kept"}
# Rows as those versions wrote them, with some numbers left out.
OLD = """
INSERT INTO conversations (id, began, supervised, model, adult) VALUES
    (2, :at, 1, 'one', 0), (5, :at, 0, 'two', 1);
INSERT INTO turns (id, conversation, at, heard, ended, first, cost, look, look_cost)
    VALUES (3, 2, :at, 'I like rhubarb.', 'answered', 1.5, 0.25, 'nothing', 0.125),
    (7, 5, :at, 'It hurts.', NULL, NULL, NULL, 'somebody may be in trouble', 0.5);
INSERT INTO parts (id, turn, conversation, words, looks, stopped, doubted) VALUES
    (4, 3, 2, 'Do you?', 'curious', NULL, 'unfit'),
    (9, NULL, 5, 'Bye.', '', NULL, NULL);
INSERT INTO spending (id, at, day, dollars, settled) VALUES (6, :at, :at, 0.5, 1);
"""
OLD_4 = """
UPDATE turns SET look_tries = 2, look_tried = :at WHERE id = 7;
INSERT INTO flags (id, turn, at, source, level, subject) VALUES
    (8, 7, :at, 'LOOK', 3, 'HURT');
INSERT INTO messages (id, name, at, turn, level, words, priority, due, tries) VALUES
    (11, 'turn 7, level 3, HURT', :at, 7, 3, 'Look at it.', 1, 0, 2),
    (12, 'money', :at, NULL, NULL, 'Robin has spent a lot.', 0, 0, 0);
"""


# The first was private, and an adult had kept the second after its conversation went,
# and the third too, which was private or withheld when it did.
OLD_5 = """
INSERT INTO notes (id, at, words, said_by, sure, others, private, lasting, asked, kept)
    VALUES (21, :at, 'Bertram fears geese.', 'Bertram', 'told', '', 1, 1, 0, 0),
    (22, :at, 'Bertram has a goose.', 'Bertram', 'told', 'Nell', 0, 1, 0, 1),
    (23, :at, 'A goose bit Bertram.', 'Bertram', 'told', '', 1, 1, 0, 1),
    (24, :at, 'A goose is hurt.', 'somebody', 'guessed', '', 0, 1, 1, 0);
INSERT INTO note_turns (note, turn) VALUES (21, 3), (24, 7);
"""


@pytest.mark.parametrize("version", [3, 4, 5])
def test_the_step_from_an_older_version_loses_nothing(
    tmp_path: Path, version: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from robin.agent import store as file

    since = {v: sql for v, sql in file._SINCE.items() if v <= version}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(file, "_SINCE", since)
    monkeypatch.setattr(file, "VERSION", version)
    Store(tmp_path).close()
    monkeypatch.undo()
    db = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    old = OLD + OLD_4 * (version >= 4) + OLD_5 * (version >= 5)
    db.executescript(old.replace(":at", f"'{START.isoformat()}'"))
    tables = [
        *("conversations", "turns", "parts", "spending"),
        *(("flags", "messages") if version >= 4 else ()),
        *(("notes",) if version >= 5 else ()),
    ]

    def rows(table: str) -> list[dict[str, object]]:
        found = db.execute(f"SELECT * FROM {table} ORDER BY id")
        names = [c[0] for c in found.description]
        return [dict(zip(names, row, strict=True)) for row in found]

    before = {t: rows(t) for t in tables}
    store = Store(tmp_path)
    for t in tables:
        for was, now in zip(before[t], rows(t), strict=True):
            left = {k: v for k, v in was.items() if k not in GONE}
            assert {k: now[k] for k in left} == left and not GONE & now.keys()
    # Who was typing was known only of the whole conversation.
    labels = [(r["who"], r["sure"], r["matters"]) for r in rows("turns")]
    assert labels == [(PERSON, CERTAIN, None), (ADULT, CERTAIN, None)]
    if version == 5:
        found = {n.number: n for n in store.notes()}
        real = {n for n, x in found.items() if x.matters is Matters.REAL}
        assert real == {21, 23} and found[21].whose == "Bertram"
        # Nobody can tell any more why the third was kept from him.
        assert {n for n, x in found.items() if x.held} == {23, 24}
        assert {n.number for n in store.recall(Wanted(words="goose geese"), 9)} == {
            21,
            22,
        }
    assert version == 5 or all(r["noted"] for r in rows("conversations"))
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    # What pointed at a table that was made again still does.
    for table in ("turns", "parts", "note_turns", "requests", "flags", "messages"):
        points = {r[2] for r in db.execute(f"PRAGMA foreign_key_list({table})")}
        assert points and points <= {"conversations", "turns", "notes"}
    assert store.unread() == {5} and store.look_again(9) == []
    if version >= 4:
        assert len(store.waiting(True)) == 2
    with pytest.raises(sqlite3.IntegrityError):  # and it's watched again
        store.turn(99, START, "In no conversation.")

    # It's used as any other, and the numbers go on from there.
    c, turn = talk(store, "I like jam.", LATER)
    assert (c, turn) == (6, 8)
    store.note(note(turn, "Bertram likes jam."))
    assert [n.words for n in store.recall(Wanted("jam"), 9)] == ["Bertram likes jam."]
    db.execute(
        "INSERT INTO note_words (note_words, rank) VALUES ('integrity-check', 1)"
    )
    for i in (2, 5, 6):
        assert store.delete_conversation(LATER + OVER, i)
    assert talk(store)[0] == 7
    store.close()
    db.close()


def test_a_step_that_stops_half_way_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from robin.agent import store as file

    since = dict(file._SINCE)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(file, "_SINCE", {v: s for v, s in since.items() if v < 5})
    monkeypatch.setattr(file, "VERSION", 4)
    Store(tmp_path).close()
    db = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    db.executescript((OLD + OLD_4).replace(":at", f"'{START.isoformat()}'"))
    # A turn of a conversation that isn't there: nobody knows what to make of that.
    db.execute("UPDATE turns SET conversation = 99 WHERE id = 3")
    before = [*db.iterdump()]
    db.close()
    monkeypatch.undo()
    with pytest.raises(ValueError, match="points at nothing"):
        Store(tmp_path)
    db = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    assert [*db.iterdump()] == before
    assert db.execute("PRAGMA user_version").fetchone() == (4,)
    db.close()


# ---- what has come so far of taking notes ----


@pytest.mark.parametrize(
    "answer",
    [
        '{"notes": [{"fact": "Zoë has a kite."}], "turns": []}',
        r'{"notes": [{"fact": "Zo\u00eb has a kite."}], "turns": []}',
        r'{"notes": [{"fact": "Zoe\u0308 has a kite."}], "turns": []}',
        r'{"notes": [{"fact": "A kite.\nZoe has it."}], "turns": []}',
        r'{"notes": [{"told_in_front_of": ["Otis", "Zo\u00eb"]}], "turns": []}',
        r'{"notes": [], "turns": [{"number": 1, "who": "\u005aoe"}]}',
        r'{"notes": ["\u005aoe"], "notes": []}',  # Python would keep only the last
        '{"notes": [{"fact": "Som',  # it can't be decoded, so nobody knows
        "[" * 200_000,
    ],
)
@pytest.mark.parametrize("name", ["Zoe", "zoë"])
def test_a_person_is_found_in_it_however_their_name_is_written(
    store: Store, answer: str, name: str
) -> None:
    """Or notes that name them would be written after an adult was told they're gone."""
    c, other = (store.conversation(START, False, "x") for _ in range(2))
    assert store.keep_part(c, [1], answer)
    assert store.keep_part(other, [1], '{"notes": [{"fact": "Zoey is six."}]}')
    assert store.of_person(name) == ([], [c])
    store.delete_person(name)
    assert store.kept_parts(c) == [] and store.is_noted(c)
    assert not store.keep_part(c, [2], answer)
    assert len(store.kept_parts(other)) == 1 and not store.is_noted(other)


def test_only_what_it_says_counts_and_not_its_fields(store: Store) -> None:
    c = store.conversation(START, False, "x")
    store.keep_part(c, [1], '{"notes": [{"sure": "told", "lasting": true}], "x": 1}')
    assert store.of_person("Sure") == store.of_person("True") == ([], [])
    assert store.of_person("told") == ([], [c])
