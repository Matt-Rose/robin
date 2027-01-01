"""Copies of his record outside this Mac, and getting him back from one. The folder
here is only a folder: no test goes near a real iCloud Drive or a real record."""

import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from agent_sim import COPIES_KEY, START, damage, sealed_in
from desk_sim import RealLife

from robin.agent import copies, elsewhere, sealed, store as store_file
from robin.agent.copies import (
    CantRestore,
    Copy,
    Restored,
    let_go,
    owed,
    restore,
)
from robin.agent.desk import RealDesk
from robin.agent.elsewhere import (
    LAST,
    NIGHTS,
    NOT_HIS,
    NOT_OUT,
    OUT,
    WEEKS,
    WORDS,
    Named,
    NoCopy,
    kept,
)
from robin.agent.nightly import nightly
from robin.agent.store import BadCopy, NewNote, Store, Sure
from robin.shared.config import BadConfig, Config, Copies, Key

TODAY = START.date()
NIGHT = timedelta(days=1)
NAMED = Named(1, TODAY, "0123abcd")
KEY = Key(COPIES_KEY)


@pytest.fixture(autouse=True)
def soon(monkeypatch: pytest.MonkeyPatch) -> None:
    """Some of these make a hundred copies."""
    monkeypatch.setattr(sealed, "SLOW", 1)


# With the key that each of these folders has here.


def each_night(
    store: Store, folder: Path, there: Path, now: datetime
) -> Sequence[Exception]:
    return elsewhere.each_night(store, folder, sealed_in(there), now)


def purge(store: Store, folder: Path, there: Path, now: datetime) -> str:
    return elsewhere.purge(store, folder, sealed_in(there), now)


def choose(
    there: Path, day: date | None = None, record: str | None = None
) -> tuple[Copy, Sequence[Named]]:
    return copies.choose(there, KEY, day, record)


def opened(file: Path) -> Copy | None:
    return copies.opened(file, NAMED, KEY)


def changed(file: Path, how: Callable[[Path], object]) -> None:
    """What's in a copy, once somebody has done that to the record in it."""
    inside = file.with_name("inside")
    inside.mkdir()
    (inside / "robin.db").write_bytes(sealed.unseal(file.read_bytes(), KEY))
    how(inside)
    file.write_bytes(sealed.seal((inside / "robin.db").read_bytes(), KEY))
    shutil.rmtree(inside)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "his"


@pytest.fixture
def store(folder: Path) -> Iterator[Store]:
    s = Store(folder)
    yield s
    s.close()


@pytest.fixture
def there(tmp_path: Path) -> Path:
    place = tmp_path / "drive" / "copies"
    place.mkdir(parents=True)
    sealed_in(place)  # so that the key is there before two programs ask for it
    return place


def talk(store: Store, words: str, at: datetime = START) -> tuple[int, int]:
    """The conversation, and a note of it."""
    c = store.conversation(at, False, "claude")
    turn = store.turn(c, at, words)
    store.ended(turn, "answered", 1.0, 0.01)
    n = NewNote(words, [turn], "Bertram", Sure.TOLD, "", True)
    store.note(n)
    return c, store.notes()[-1].number


def all_of(file: Path) -> dict[str, list[tuple[object, ...]]]:
    db = sqlite3.connect(file)
    tables = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
    found = {t: db.execute(f'SELECT * FROM "{t}"').fetchall() for (t,) in tables}
    db.close()
    return found


def days(there: Path) -> list[date]:
    return [x.day for x in sorted(elsewhere.copies(there))]


def the_copy(there: Path, day: date = TODAY) -> Path:
    [file] = [f for x, f in elsewhere.copies(there).items() if x.day == day]
    return file


def named(there: Path) -> str:
    """The one file that there is."""
    [file] = there.iterdir()
    return file.name


def in_any(there: Path, word: str) -> bool:
    """Once it's opened. Nobody can tell from the file itself."""
    files = [f.read_bytes() for f in there.iterdir()]
    assert not any(word.encode() in x for x in files)
    return any(word.encode() in sealed.unseal(x, KEY) for x in files)


# ---- a copy ----


def write(folder: Path, done: Event) -> int:
    his, n = Store(folder), 0
    while not done.wait(0.005):  # far more often than he ever does
        his.spend(START, 0.01)
        n += 1
    his.close()
    return n


def test_lost_and_put_back_hes_the_same(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    # He's writing all the while.
    with ThreadPoolExecutor() as pool:
        done = Event()
        writing = pool.submit(write, folder, done)
        try:
            for _ in range(5):
                assert each_night(store, folder, there, START) == ()
        finally:
            done.set()
        assert writing.result() > 0
    assert each_night(store, folder, there, START) == ()
    before = all_of(folder / "robin.db")
    store.close()
    shutil.rmtree(folder)
    this, bad = choose(there)
    assert (this.named.day, this.conversations, this.notes, bad) == (TODAY, 1, 1, [])
    assert restore(this, folder, START) == Restored(None, False, False)
    now = all_of(folder / "robin.db")
    # What the copies call it is another matter.
    assert now.pop("elsewhere") != before.pop("elsewhere") and now == before
    again = Store(folder)
    assert again.read(c) is not None and len(again.notes()) == 1
    again.close()
    assert sorted(f.name for f in folder.iterdir()) == ["robin.db", "robin.lock"]
    assert (folder / "robin.db").stat().st_mode & 0o777 == 0o600


def test_nobody_writes_between_the_copy_and_the_counting(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store, "I have a tuba.")
    real, refused = store_file._rows, list[str]()  # pyright: ignore[reportPrivateUsage]

    def meanwhile(db: sqlite3.Connection) -> object:
        # It's the record that's counted first, and then the copy.
        if not refused:
            other = sqlite3.connect(folder / "robin.db", autocommit=True, timeout=0)
            try:
                other.execute("INSERT INTO spending VALUES (99, '', '', 1, 1)")
            except sqlite3.OperationalError as e:
                refused.append(str(e))
            other.close()
        return real(db)

    monkeypatch.setattr(store_file, "_rows", meanwhile)
    assert each_night(store, folder, there, START) == ()
    assert refused == ["database is locked"]


def test_a_copy_that_lacks_something_never_counts(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    good = the_copy(there).read_bytes()
    real = store.copy

    def lacks(to: Path) -> None:
        real(to)
        db = sqlite3.connect(to, autocommit=True)
        db.execute("DELETE FROM parts")
        db.execute("DELETE FROM spending")
        db.execute("DELETE FROM note_turns")
        db.close()

    monkeypatch.setattr(store, "copy", lacks)
    [why] = each_night(store, folder, there, START)
    assert isinstance(why, BadCopy)
    assert the_copy(there).read_bytes() == good
    assert named(there) == the_copy(there).name


@pytest.mark.parametrize("how", ["cut short", "full", "read-only", "missing"])
def test_whatever_goes_wrong_the_good_ones_stay(
    store: Store,
    folder: Path,
    there: Path,
    monkeypatch: pytest.MonkeyPatch,
    how: str,
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    good = the_copy(there).read_bytes()
    match how:
        case "cut short" | "full":

            def half(a: Path, b: Path) -> None:
                b.write_bytes(a.read_bytes()[:5000])
                if how == "full":
                    raise OSError("the disk is full")

            monkeypatch.setattr(elsewhere.shutil, "copyfile", half)
        case "read-only":
            there.chmod(0o500)
        case _:
            there.rename(there.with_name("gone"))
    # Tonight's, which would have this name as well.
    [why] = each_night(store, folder, there, START)
    assert isinstance(why, OSError if how in ("full", "read-only") else NoCopy)
    assert not (folder / "copy-to-send.db").exists()
    if how == "missing":
        # Or with iCloud off it would seem to work.
        assert not there.exists()
        there.with_name("gone").rename(there)
    there.chmod(0o700)
    assert named(there) == the_copy(there).name
    assert the_copy(there).read_bytes() == good


def test_no_unfinished_file_ever_looks_like_a_copy(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store, "I have a tuba.")
    real, seen = elsewhere.shutil.copyfile, list[str]()

    def look(a: Path, b: Path) -> object:
        seen.extend(f.name for f in there.iterdir())
        assert elsewhere.copies(there) == {} and b.stat().st_mode & 0o777 == 0o600
        return real(a, b)

    monkeypatch.setattr(elsewhere.shutil, "copyfile", look)
    assert each_night(store, folder, there, START) == ()
    assert seen == [f"{named(there)}.tmp"]


def test_no_picture_leaves_the_mac(store: Store, folder: Path, there: Path) -> None:
    talk(store, "I have a tuba.")
    db = sqlite3.connect(folder / "robin.db", autocommit=True)
    db.execute("UPDATE notes SET picture = ?", (b"a picture of a tuba player",))
    db.close()
    assert each_night(store, folder, there, START) == ()
    assert not in_any(there, "tuba player") and in_any(there, "I have a tuba.")


def test_half_a_copy_from_before_is_cleared_away_and_nobody_elses_file(
    store: Store, folder: Path, there: Path
) -> None:
    mine = store.known_as[0]
    (there / f"robin-2026-05-01-{mine}-0001.sealed.tmp").write_text("half")
    others = {
        "robin-notes.sealed",
        "robin-2026-05-01.sealed",
        "robin-2026-13-45-0123abcd-0001.sealed",
        "robin-2026-05-01-0123abcd-0001.sealed.tmp",
    }
    for file in others:
        (there / file).write_text("somebody's own")
    assert each_night(store, folder, there, START) == ()
    assert {f.name for f in there.iterdir()} == others | {the_copy(there).name}


def test_a_copy_that_isnt_whole_never_costs_the_good_ones(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, _ = talk(store, "I have a tuba.")
    for n in range(3):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    before = {f: f.read_bytes() for f in there.iterdir()}
    assert store.delete_conversation(START + NIGHT, c)
    real = store.copy

    def spoilt(to: Path) -> None:
        real(to)
        (to.parent / "x").mkdir(exist_ok=True)
        moved = to.replace(to.parent / "x" / "robin.db")
        damage(moved.parent, "requests")
        moved.replace(to)

    monkeypatch.setattr(store, "copy", spoilt)
    assert purge(store, folder, there, START + 3 * NIGHT) == NOT_OUT
    assert {f: f.read_bytes() for f in there.iterdir()} == before


def test_the_old_ones_go_only_once_the_new_one_is_there(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, _ = talk(store, "I have a tuba.")
    for n in range(3):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    before = {*there.iterdir()}
    assert store.delete_conversation(START + NIGHT, c)

    def full(a: Path, b: Path) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(elsewhere.shutil, "copyfile", full)
    assert purge(store, folder, there, START + 3 * NIGHT) == NOT_OUT
    assert {*there.iterdir()} == before


def test_its_on_the_disk_before_it_counts(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Or after a power cut the new one could be empty, and the old ones gone."""
    synced: list[int] = []

    def sync(file: int) -> None:
        assert elsewhere.copies(there) == {}
        synced.append(file)

    monkeypatch.setattr(elsewhere.os, "fsync", sync)
    assert each_night(store, folder, there, START) == () and len(synced) == 1


# ---- sealed ----


def test_nobody_can_read_a_copy_without_the_key(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    data = the_copy(there).read_bytes()
    assert not any(x in data for x in (b"xylophone", b"SQLite", b"CREATE TABLE"))
    with pytest.raises(CantRestore, match="doesn't open robin-"):
        copies.choose(there, Key("another-key-entirely"))
    assert choose(there)[0].notes == 1
    # Nothing of it is left lying about, either, sealed or not.
    assert {f.name for f in folder.iterdir()} == {"robin.db", "robin.lock", LOCKED}


LOCKED = "copies.lock"


def test_nothing_in_the_folder_is_ever_unsealed(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not even while it's on its way: iCloud may send whatever is there."""
    talk(store, "I have a xylophone.")
    real, sent = elsewhere.shutil.copyfile, list[bytes]()

    def look(a: Path, b: Path) -> object:
        sent.append(a.read_bytes())
        return real(a, b)

    monkeypatch.setattr(elsewhere.shutil, "copyfile", look)
    assert each_night(store, folder, there, START) == ()
    assert [x.startswith(sealed.MAGIC) for x in sent] == [True]


@pytest.mark.parametrize(
    "wrong",
    ["missing", "others can read it", "short", "accents", "spoilt", "not typed"],
)
def test_without_a_good_key_theres_no_copy(
    store: Store, folder: Path, there: Path, wrong: str
) -> None:
    c, _ = talk(store, "I have a tuba.")
    place = sealed_in(there)
    match wrong:
        case "missing":
            place.key.unlink()
        case "short" | "accents":
            text = "k" * (elsewhere.KEY - 1) + "é" * (wrong == "accents")
            place.key.write_text(text)
            elsewhere.typed(place.key, Key(text))
        case "spoilt":  # it would do as a key, and nobody has it
            place.key.write_text(COPIES_KEY[:18])
        case "not typed":
            place.key.with_name("backup.key.typed").unlink()
        case _:
            place.key.chmod(0o644)
    [why] = elsewhere.each_night(store, folder, place, START)
    assert "key" in str(why) and COPIES_KEY not in str(why)
    assert [*there.iterdir()] == []
    assert store.delete_conversation(START + NIGHT, c)
    assert elsewhere.purge(store, folder, place, START + NIGHT) == NOT_OUT


def test_one_that_cant_be_opened_again_is_never_sent(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    good = the_copy(there).read_bytes()
    other = sealed.seal(b"something else", KEY)

    def slips(data: bytes, key: Key) -> bytes:
        return other

    monkeypatch.setattr(elsewhere, "seal", slips)
    [why] = each_night(store, folder, there, START)
    assert "can't be opened again" in str(why)
    assert the_copy(there).read_bytes() == good


def test_a_newer_key_costs_no_older_copy(
    store: Store, folder: Path, there: Path
) -> None:
    """Each is opened with the key from when it was made. Taking an older one instead,
    without a word, would lose him some days."""
    assert each_night(store, folder, there, START) == ()
    place, new = sealed_in(there), Key("another-key-entirely")
    place.key.write_text(new.reveal())
    elsewhere.typed(place.key, new)
    assert elsewhere.each_night(store, folder, place, START + NIGHT) == ()
    assert copies.choose(there, new)[0].named.day == TODAY + NIGHT
    with pytest.raises(CantRestore, match="doesn't open"):
        choose(there)
    assert choose(there, TODAY)[0].named.day == TODAY


def test_after_he_was_put_back_and_then_a_new_key_the_new_one_is_enough(
    store: Store, folder: Path, there: Path
) -> None:
    """The copies from before have another name and another key. A stolen Mac leads
    straight to that."""
    assert each_night(store, folder, there, START) == ()
    first = store.known_as[0]
    store.close()
    restore(choose(there)[0], folder, START)
    place, new = sealed_in(there), Key("another-key-entirely")
    place.key.write_text(new.reveal())
    elsewhere.typed(place.key, new)
    again = Store(folder)
    assert elsewhere.each_night(again, folder, place, START + NIGHT) == ()
    again.close()
    assert copies.choose(there, new)[0].named.day == TODAY + NIGHT
    # The old one opens only the older, which doesn't know that anything came later.
    with pytest.raises(CantRestore, match="whose newest copy this key doesn't open"):
        choose(there)
    assert choose(there, record=first)[0].named.day == TODAY
    with pytest.raises(CantRestore, match="--record"):
        copies.choose(there, Key("a-third-key-altogether"))


# ---- two at once, and a folder that doesn't answer ----


def test_two_never_copy_at_once(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One could take the other's empty file for a whole copy, and delete the good ones.
    It did, when it was tried with two programs."""
    talk(store, "I have a tuba.")
    monkeypatch.setattr(elsewhere, "PATIENCE", 0.2)
    real, tried = store.copy_to_send, list[Exception]()

    def meanwhile(to: Path, *more: Any) -> int:
        deleted, before = real(to, *more), to.read_bytes()
        other = Store(folder)
        tried.extend(each_night(other, folder, there, START))
        other.close()
        assert to.read_bytes() == before
        return deleted

    monkeypatch.setattr(store, "copy_to_send", meanwhile)
    assert each_night(store, folder, there, START) == ()
    assert [str(e) for e in tried] == ["Another copy is still being made"]
    assert opened(the_copy(there)) is not None


def test_nobody_comes_between_the_new_copy_and_the_old_ones(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Around midnight, each of two could take the other's copy for an old one."""
    c, _ = talk(store, "I have a tuba.")
    assert store.delete_conversation(START + NIGHT, c)
    monkeypatch.setattr(elsewhere, "PATIENCE", 0.2)
    real, tried = store.copy_sent, list[Exception]()

    def meanwhile(night: int, today: date) -> None:
        other = Store(folder)
        tried.extend(each_night(other, folder, there, START + NIGHT))
        other.close()
        real(night, today)

    monkeypatch.setattr(store, "copy_sent", meanwhile)
    assert purge(store, folder, there, START) == OUT
    assert [str(e) for e in tried] == ["Another copy is still being made"]
    assert days(there) == [TODAY]


def test_if_the_new_copy_is_gone_no_old_one_goes(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, _ = talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    assert store.delete_conversation(START + NIGHT, c)
    real = store.copy_sent

    def gone(night: int, today: date) -> None:
        real(night, today)
        the_copy(there, today).unlink()

    monkeypatch.setattr(store, "copy_sent", gone)
    assert purge(store, folder, there, START + NIGHT) == NOT_OUT
    assert days(there) == [TODAY] and store.to_purge


def test_he_waits_for_the_other_if_its_soon_done(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a tuba.")
    done, copied = Event(), 0

    def often() -> int:
        other, n = Store(folder), 0
        while not done.is_set():
            assert each_night(other, folder, there, START) == ()
            n += 1
        other.close()
        return n

    with ThreadPoolExecutor() as pool:
        running = pool.submit(often)
        try:
            for _ in range(10):
                assert each_night(store, folder, there, START) == ()
                copied += opened(the_copy(there)) is not None
        finally:
            done.set()
        assert running.result() > 0 and copied == 10


def test_a_folder_that_doesnt_answer_holds_nobody_up(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """macOS may be asking somebody for leave, on a screen that nobody looks at."""
    c, _ = talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    good = the_copy(there)
    assert store.delete_conversation(START + NIGHT, c)
    monkeypatch.setattr(elsewhere, "PATIENCE", 0.2)
    real, answers, ended = elsewhere.shutil.copyfile, Event(), Event()

    def hangs(a: Path, b: Path) -> object:
        answers.wait(20)
        try:
            return real(a, b)
        finally:
            ended.set()

    monkeypatch.setattr(elsewhere.shutil, "copyfile", hangs)
    [why] = each_night(store, folder, there, START + NIGHT)
    assert "didn't answer" in str(why) and store.to_purge
    # It's still in there somewhere, so nobody else begins.
    [why] = each_night(store, folder, there, START + NIGHT)
    assert "Another copy" in str(why)
    answers.set()
    assert ended.wait(5)
    monkeypatch.undo()
    # What it was about then can no longer count, or cost anything.
    assert good.exists()
    assert purge(store, folder, there, START + NIGHT) == OUT
    assert days(there) == [TODAY + NIGHT]


# ---- which are kept ----


def test_the_last_7_nights_and_one_from_each_of_the_4_weeks_before() -> None:
    ages = set[int]()
    for tonight in range(1, 100):
        ages = kept({a + 1 for a in ages} | {0})
        some = sorted(ages)
        assert some[: min(tonight, LAST)] == [*range(min(tonight, LAST))]
        if tonight > LAST * (WEEKS + 1):
            assert [a // LAST for a in some[LAST:]] == [*range(1, WEEKS + 1)]


@pytest.mark.parametrize("wrong", [timedelta(days=800), -timedelta(days=800)])
def test_a_clock_thats_wrong_for_a_while_costs_nothing(
    store: Store, folder: Path, there: Path, wrong: timedelta
) -> None:
    for n in range(20):
        off = wrong if 8 <= n < 16 else timedelta(0)
        now = START + n * NIGHT + off
        assert each_night(store, folder, there, now) == ()
        # Tonight's is there, and is the one that he'd be put back from.
        assert choose(there)[0].named.day == now.date()
    nights = sorted(x.night for x in elsewhere.copies(there))
    assert nights == [1, 8, *range(14, 21)]


def test_a_second_one_on_a_day_takes_the_firsts_place(
    store: Store, folder: Path, there: Path
) -> None:
    for _ in range(3):
        assert each_night(store, folder, there, START) == ()
    assert [x.night for x in elsewhere.copies(there)] == [1]


def test_only_what_isnt_kept_goes(store: Store, folder: Path, there: Path) -> None:
    for n in range(12):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    last = TODAY + 11 * NIGHT
    assert [(last - d).days for d in days(there)] == [11, 6, 5, 4, 3, 2, 1, 0]


def test_another_records_copies_are_never_touched(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    """On a new Mac he may be started before he's been put back, with the same folder.
    That record is empty, and what's deleted from it says nothing of these."""
    talk(store, "I have a tuba.")
    for n in range(9):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    good = {f: f.read_bytes() for f in there.iterdir()}
    new = Store(tmp_path / "new")
    now = START + 8 * NIGHT
    assert each_night(new, tmp_path / "new", there, now) == ()
    c, _ = talk(new, "Is this on?", now)
    assert new.delete_conversation(now + NIGHT, c)
    said = purge(new, tmp_path / "new", there, now + NIGHT)
    assert said == f"{OUT} {NOT_HIS}"
    mine = new.known_as[0]
    new.close()
    assert {f: f.read_bytes() for f in there.iterdir() if mine not in f.name} == good
    # And which of them is his, only a person knows.
    with pytest.raises(CantRestore, match="more than one record") as e:
        choose(there)
    his = store.known_as[0]
    assert f"  {his}: 12 May 2026, with 1 conversations and 1 notes" in str(e.value)
    assert f"  {mine}: 13 May 2026, with 0 conversations" in str(e.value)
    assert choose(there, record=his)[0].notes == 1


# ---- what an adult deletes ----


@pytest.mark.parametrize("what", ["conversation", "note", "person"])
def test_whats_deleted_is_in_no_copy(
    store: Store, folder: Path, there: Path, what: str
) -> None:
    c, note = talk(store, "I have a xylophone.")
    talk(store, "I have a tuba.", START + timedelta(hours=2))
    for n in range(3):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    now = START + 3 * NIGHT
    if what == "conversation":
        assert store.delete_conversation(now, c)
    elif what == "note":
        assert store.delete_note(note)[0]
    else:
        assert store.delete_person("Bertram") == 2
    assert store.to_purge
    assert purge(store, folder, there, now) == OUT
    assert days(there) == [now.date()] and not store.to_purge
    if what == "conversation":
        assert not in_any(there, "xylophon") and in_any(there, "tuba")
    this, _ = choose(there)
    assert this.notes == len(store.notes())


def test_if_it_cant_be_done_at_once_its_done_that_night(
    store: Store, folder: Path, there: Path
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    away = there.with_name("away")
    there.rename(away)
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, there, START + NIGHT) == NOT_OUT and store.to_purge
    away.rename(there)
    store.close()  # and he has been started again since
    store = Store(folder)
    assert each_night(store, folder, there, START + NIGHT) == ()
    store.close()
    assert days(there) == [TODAY + NIGHT] and not in_any(there, "xylophon")


def test_an_old_copy_that_cant_go_is_tried_again(
    store: Store, folder: Path, there: Path
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    old = there / f"robin-2026-05-03-{store.known_as[0]}-0000.db"
    old.mkdir()  # so it can't be unlinked
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, there, START) == NOT_OUT and store.to_purge
    old.rmdir()
    assert purge(store, folder, there, START) == OUT and not store.to_purge


def test_one_that_icloud_has_renamed_goes_too(
    store: Store, folder: Path, there: Path
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    shutil.copy(the_copy(there), there / f"{the_copy(there).stem} 2.db")
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, there, START) == OUT
    assert not in_any(there, "xylophon") and len([*there.iterdir()]) == 1


def test_a_copy_somewhere_else_settles_nothing(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    """The usual folder still has what was deleted, however many others haven't."""
    c, _ = talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    assert store.delete_conversation(START + NIGHT, c)
    other = tmp_path / "other"
    other.mkdir()
    store.not_copied(TODAY)
    elsewhere.copy(store, folder, other, KEY, TODAY + NIGHT, usual=False)
    assert store.to_purge and len(days(other)) == 1
    assert store.not_copied(TODAY + NIGHT)[0] == 2
    assert each_night(store, folder, there, START + NIGHT) == ()
    assert not in_any(there, "xylophon")


def test_a_name_in_a_line_alone_counts_as_deleted(store: Store, folder: Path) -> None:
    talk(store, "I have a xylophone.")
    db = sqlite3.connect(folder / "robin.db", autocommit=True)
    sql = "INSERT INTO lines (words) VALUES ('Zebulon has a drum.')"
    db.execute(sql)
    db.close()
    assert store.delete_person("Zebulon") == 0 and store.to_purge


def test_whats_deleted_while_a_copy_is_made_goes_with_the_next(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, note = talk(store, "I have a xylophone.")
    assert store.delete_note(note)[0]
    real = elsewhere.shutil.copyfile

    def meanwhile(a: Path, b: Path) -> object:
        other = Store(folder)  # the adults' pages, say
        assert other.delete_conversation(START + NIGHT, c)
        other.close()
        return real(a, b)

    monkeypatch.setattr(elsewhere.shutil, "copyfile", meanwhile)
    purge(store, folder, there, START)
    monkeypatch.undo()
    assert store.to_purge
    assert purge(store, folder, there, START) == OUT
    assert not in_any(there, "xylophon") and not store.to_purge


def test_what_goes_by_itself_costs_no_copy(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    assert store.delete_old(START + NIGHT) == (1, 0) and not store.to_purge
    assert each_night(store, folder, there, START + NIGHT) == ()
    assert len(days(there)) == 2


def test_the_page_says_what_became_of_the_copies(tmp_path: Path) -> None:
    life = RealLife(tmp_path)
    there = tmp_path / "drive"
    desk = copies_desk(life, there)
    c, _ = life.says("I have a xylophone.")
    life.time += NIGHT
    assert NOT_OUT in desk.delete("marigold", c).also  # and it's deleted all the same
    assert life.store.read(c) is None
    there.mkdir()
    c, turn = life.says("I have a tuba.")
    life.store.note(NewNote("Has a tuba.", [turn], "Bertram", Sure.TOLD, "", True))
    [note] = life.store.notes()
    aside = life.record / "moved-aside-2026-05-04-120000"
    aside.mkdir()
    c, _ = life.says("I have a drum.")
    life.time += NIGHT
    assert elsewhere.STILL_ASIDE in desk.delete("marigold", c).also
    aside.rmdir()
    assert OUT in desk.delete_note("marigold", note.number).also
    assert days(there) == [life.time.date()]


def copies_desk(life: RealLife, there: Path) -> RealDesk:
    return RealDesk(life.record, life.private, life.now, copies=sealed_in(there))


# ---- telling the adults ----


def test_the_adults_hear_of_it_after_3_nights_and_once(
    store: Store, folder: Path, tmp_path: Path, there: Path
) -> None:
    nowhere = tmp_path / "nowhere"
    for n in range(NIGHTS + 2):
        assert store.waiting() == ([] if n < NIGHTS else [f"{WORDS} (not tried yet)"])
        for _ in range(3):  # he may be started more than once in a day
            [why] = each_night(store, folder, nowhere, START + n * NIGHT)
            assert isinstance(why, NoCopy)
    assert len(store.waiting()) == 1
    # Once it has worked, it's another matter if it fails again.
    now = START + (NIGHTS + 2) * NIGHT
    assert each_night(store, folder, there, now) == ()
    for n in range(1, NIGHTS):
        each_night(store, folder, nowhere, now + n * NIGHT)
    assert len(store.waiting()) == 1
    each_night(store, folder, nowhere, now + NIGHTS * NIGHT)
    assert len(store.waiting()) == 2


def test_a_damaged_record_is_never_copied(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    good = the_copy(there).read_bytes()
    store.close()
    damage(folder, "requests")
    store = Store(folder)
    assert each_night(store, folder, there, START)
    store.close()
    assert the_copy(there).read_bytes() == good


# ---- getting him back ----


def test_a_record_thats_here_is_moved_aside_with_what_belongs_to_it(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    talk(store, "I have a xylophone.")
    store.close()
    now = all_of(folder / "robin.db")
    (folder / "robin.db-journal").write_bytes(b"")
    this, _ = choose(there)
    aside = restore(this, folder, START).aside
    assert aside is not None and aside.parent == folder
    assert {f.name for f in aside.iterdir()} == {"robin.db", "robin.db-journal"}
    # Or SQLite would take it for the new one's.
    assert not (folder / "robin.db-journal").exists()
    (aside / "robin.db-journal").unlink()
    assert all_of(aside / "robin.db") == now
    assert len(all_of(folder / "robin.db")["notes"]) == 1


def test_not_while_he_runs(store: Store, folder: Path, there: Path) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    this, _ = choose(there)
    before = all_of(folder / "robin.db")
    with pytest.raises(CantRestore, match="Stop him first"):
        restore(this, folder, START)
    assert all_of(folder / "robin.db") == before
    store.close()
    assert restore(this, folder, START).aside is not None


def test_the_newest_thats_whole_or_the_day_thats_asked_for(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a tuba.")
    for n in range(3):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    newest = the_copy(there, TODAY + 2 * NIGHT)
    newest.write_bytes(newest.read_bytes()[:9000])
    this, bad = choose(there)
    assert this.named.day == TODAY + NIGHT
    assert [x.day for x in bad] == [TODAY + 2 * NIGHT]
    assert choose(there, TODAY)[0].named.day == TODAY
    with pytest.raises(CantRestore, match="No copy there is whole"):
        choose(there, TODAY + 2 * NIGHT)
    with pytest.raises(CantRestore, match="no copy from that day"):
        choose(there, TODAY - NIGHT)
    with pytest.raises(CantRestore, match="There's no folder"):
        choose(there / "nowhere")


def test_one_that_can_be_opened_and_isnt_whole_is_passed_over(
    store: Store, folder: Path, there: Path
) -> None:
    for n in range(2):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    # And nobody has asked for anything.
    changed(the_copy(there, TODAY + NIGHT), lambda inside: damage(inside, "requests"))
    assert [x.day for x in choose(there)[1]] == [TODAY + NIGHT]


def test_one_from_a_newer_program_changes_nothing(
    store: Store, folder: Path, there: Path
) -> None:
    assert each_night(store, folder, there, START) == ()

    def newer(inside: Path) -> None:
        with closing(sqlite3.connect(inside / "robin.db")) as db:
            db.execute(f"PRAGMA user_version = {store_file.VERSION + 1}")

    changed(the_copy(there), newer)
    with pytest.raises(CantRestore, match="up to date first"):
        choose(there)


def test_an_older_one_is_brought_up_to_date(
    tmp_path: Path, there: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as m:
        since = {v: x for v, x in store_file._SINCE.items() if v <= 18}  # pyright: ignore[reportPrivateUsage]
        m.setattr(store_file, "_SINCE", since)
        m.setattr(store_file, "VERSION", 18)
        old = Store(tmp_path / "old")
        old.conversation(START, False, "claude")
        old.close()
    data = (tmp_path / "old" / "robin.db").read_bytes()
    (there / str(NAMED)).write_bytes(sealed.seal(data, KEY))
    this, _ = choose(there)
    assert this.version == 18
    restore(this, folder, START)
    with closing(sqlite3.connect(folder / "robin.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (store_file.VERSION,)
        assert db.execute("SELECT count(*) FROM conversations").fetchone() == (1,)


def test_what_nobody_waits_for_any_more_isnt_a_copy(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It was all there, and the folder only then stopped answering. He has said that
    there's none, so there is none."""
    talk(store, "I have a tuba.")
    monkeypatch.setattr(elsewhere, "PATIENCE", 0.2)
    answers = Event()

    def hangs(*_: object, **__: object) -> bool:
        return answers.wait(20)

    monkeypatch.setattr(elsewhere.filecmp, "cmp", hangs)
    [why] = each_night(store, folder, there, START)
    assert "didn't answer" in str(why)
    monkeypatch.undo()
    answers.set()
    # This waits until the other has ended.
    assert each_night(store, folder, there, START + NIGHT) == ()
    assert days(there) == [TODAY + NIGHT]


def test_after_the_mac_was_lost_twice_a_deletion_still_reaches_them_all(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    """There was no record on the new Mac, so only the copy knows the earlier names."""
    c, _ = talk(store, "I have a xylophone.")
    assert each_night(store, folder, there, START) == ()
    store.close()
    for n in (1, 2):
        folder = tmp_path / f"mac {n}"
        restore(choose(there)[0], folder, START)
        his = Store(folder)
        assert each_night(his, folder, there, START + n * NIGHT) == ()
        his.close()
    assert len(days(there)) == 3
    his = Store(folder)
    assert his.delete_conversation(START + NIGHT, c)
    assert purge(his, folder, there, START + 2 * NIGHT) == OUT
    his.close()
    assert len([*there.iterdir()]) == 1 and not in_any(there, "xylophon")


def test_put_back_as_he_was_before_he_costs_no_later_copy(
    store: Store, folder: Path, there: Path
) -> None:
    """The copy that's made once something is deleted still says that the others have
    to go, because then they still did. And tonight's would have the name of the one
    that was made here this morning."""
    c, _ = talk(store, "I have a xylophone.")
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, there, START) == OUT
    for n in (1, 2):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    store.close()
    before = {f: f.read_bytes() for f in there.iterdir()}
    this, _ = choose(there, TODAY)
    restore(this, folder, START)
    assert let_go(this) == []
    again = Store(folder)
    assert not again.to_purge
    assert each_night(again, folder, there, START + 2 * NIGHT) == ()
    now = {f: f.read_bytes() for f in there.iterdir()}
    assert len(now) == 4 and before.items() <= now.items()
    # What's deleted from now on goes from those as well.
    c, _ = talk(again, "I have a tuba.")
    assert again.delete_conversation(START + NIGHT, c)
    assert purge(again, folder, there, START + 2 * NIGHT) == OUT
    again.close()
    assert len([*there.iterdir()]) == 1


def test_what_was_still_to_go_goes_when_hes_put_back(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Mac was lost after the new copy was made, and before the older ones went."""
    c, _ = talk(store, "I have a xylophone.")
    for n in range(2):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    assert store.delete_conversation(START + NIGHT, c)

    def lost(*_: object) -> None:
        raise OSError

    monkeypatch.setattr(elsewhere, "_tidy", lost)
    assert purge(store, folder, there, START + 2 * NIGHT) == NOT_OUT
    monkeypatch.undo()
    store.close()
    this, _ = choose(there)
    assert this.owes and in_any(there, "xylophon")
    restore(this, folder, START)
    assert let_go(this) == []
    assert not in_any(there, "xylophon") and len([*there.iterdir()]) == 1


def test_whoever_changes_their_mind_leaves_no_copy_behind(
    store: Store, folder: Path, there: Path
) -> None:
    """Put back, and then put back again as he was in another: the copies that were made
    in between are his as well."""
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    store.close()
    first, _ = choose(there)
    restore(first, folder, START)
    between = Store(folder)
    talk(between, "I have a xylophone.")
    assert each_night(between, folder, there, START + NIGHT) == ()
    between.close()
    # That one came after the first, so nobody has to say which is his.
    assert choose(there)[0].notes == 2
    assert choose(there, record=first.named.record)[0].notes == 1
    restore(first, folder, START + NIGHT)
    again = Store(folder)
    c, _ = talk(again, "I have a drum.")
    assert again.delete_conversation(START + NIGHT, c)
    assert purge(again, folder, there, START + NIGHT) == OUT
    again.close()
    assert len([*there.iterdir()]) == 1 and not in_any(there, "xylophon")


@pytest.mark.parametrize("crashed", [False, True])
def test_whoever_brings_back_what_was_deleted_is_told(
    store: Store, folder: Path, there: Path, tmp_path: Path, crashed: bool
) -> None:
    """And none of the copies goes because of that deletion: it's undone. Deleted again,
    it goes from them all."""
    c, _ = talk(store, "I have a xylophone.")
    for n in range(4):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, tmp_path / "nowhere", START + NIGHT) == NOT_OUT
    store.close()
    if crashed:
        subprocess.run([sys.executable, "-c", CRASH, folder / "robin.db"], check=False)
        assert (folder / "robin.db-journal").stat().st_size
    done = restore(choose(there)[0], folder, START)
    assert done.back and not done.unknown
    again = Store(folder)
    assert not again.to_purge
    assert each_night(again, folder, there, START + 4 * NIGHT) == ()
    assert len(days(there)) == 5
    assert again.delete_conversation(START + NIGHT, c)
    assert purge(again, folder, there, START + 4 * NIGHT) == OUT
    again.close()
    assert not in_any(there, "xylophon")


# The power goes while he's writing: some of it is in the file, and it isn't finished.
CRASH = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1], autocommit=True)
db.execute("PRAGMA cache_size = 1")
db.execute("BEGIN")
for n in range(2000):
    db.execute("INSERT INTO spending VALUES (?, '', 'x', 1, 1)", (1000 + n,))
os._exit(1)
"""


def test_a_record_that_has_nothing_to_do_with_this_one(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    """A person chose the wrong one of two. So the copies of the other are what they
    need, and those go by their own nights, however few or many the others are."""
    old = Store(tmp_path / "old")
    for n in range(60):
        now = START + n * NIGHT
        assert each_night(old, tmp_path / "old", there, now) == ()
    name = old.known_as[0]
    old.close()
    c, _ = talk(store, "I have a tuba.")
    for n in range(10):
        assert each_night(store, folder, there, START + (60 + n) * NIGHT) == ()
    mine = store.known_as[0]
    before = {x for x in elsewhere.copies(there) if x.record == mine}
    assert store.delete_conversation(START + 80 * NIGHT, c)
    store.close()
    done = restore(choose(there, record=name)[0], folder, START)
    assert done.back  # it may be, as far as anybody can tell
    again = Store(folder)
    for n in range(1, 40):
        assert each_night(again, folder, there, START + (70 + n) * NIGHT) == ()
        left = {x for x in elsewhere.copies(there) if x.record == mine}
        assert left <= before and bool(left) == (n < LAST * (WEEKS + 1))
        if n == 1:
            assert len(left) >= LAST
    again.close()


def test_what_was_owed_from_before_he_was_put_back_goes_too(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    for n in range(3):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    store.close()
    restore(choose(there)[0], folder, START)
    again = Store(folder)
    assert again.delete_conversation(START + NIGHT, c)

    def lost(*_: object) -> None:
        raise OSError

    monkeypatch.setattr(elsewhere, "_tidy", lost)
    assert purge(again, folder, there, START + 3 * NIGHT) == NOT_OUT
    monkeypatch.undo()
    again.close()
    this, _ = choose(there)
    assert len(owed(this)) == 3
    restore(this, folder, START + NIGHT)
    assert let_go(this) == []
    assert not in_any(there, "xylophon") and len([*there.iterdir()]) == 1


def test_a_damaged_record_can_be_put_back_over(
    store: Store, folder: Path, there: Path
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    store.close()
    (folder / "robin.db").write_bytes(b"nothing like a record" * 99)
    done = restore(choose(there)[0], folder, START)
    aside = done.aside
    assert done.unknown and aside is not None
    assert (aside / "robin.db").stat().st_size == 21 * 99
    assert len(all_of(folder / "robin.db")["notes"]) == 1


def test_from_a_backup_hes_put_back_the_same_way(
    store: Store, folder: Path, there: Path
) -> None:
    """By hand, he'd go on under the old name with the numbers of long ago, and a copy
    from before would pass for the newest."""
    for n in range(4):
        now = START + n * NIGHT
        talk(store, f"I have {n} tubas.", now)
        nightly(store, folder, now, 6)
        assert each_night(store, folder, there, now) == ()
    store.close()
    this = copies.backup(folder, TODAY + NIGHT)
    assert not restore(this, folder, START).back and let_go(this) == []
    again = Store(folder)
    assert len(again.notes()) == 2
    talk(again, "I have a drum.", START + 4 * NIGHT)
    assert each_night(again, folder, there, START + 4 * NIGHT) == ()
    assert len(days(there)) == 5
    again.close()
    newest, _ = choose(there)
    assert (newest.named.day, newest.notes) == (TODAY + 4 * NIGHT, 3)
    with pytest.raises(CantRestore, match="no backup from that day"):
        copies.backup(folder, TODAY - NIGHT)


@pytest.mark.parametrize("before_19", [False, True])
def test_a_backup_from_before_a_deletion_brings_it_back(
    store: Store, folder: Path, there: Path, before_19: bool
) -> None:
    c, _ = talk(store, "I have a xylophone.")
    nightly(store, folder, START, 6)
    if before_19:
        with closing(sqlite3.connect(folder / "backups" / f"robin-{TODAY}.db")) as db:
            db.executescript(
                "DROP TABLE elsewhere; ALTER TABLE turns DROP COLUMN both;"
                "ALTER TABLE notes DROP COLUMN seemed;"
                "ALTER TABLE turns DROP COLUMN voice;"
                "DROP TABLE visitors; DROP TABLE offered;"
                "PRAGMA user_version = 18;"
            )
    assert store.delete_conversation(START + NIGHT, c)
    assert purge(store, folder, there, START + NIGHT) == OUT
    store.close()
    assert restore(copies.backup(folder, TODAY), folder, START).back


def test_an_empty_backup_isnt_whole(store: Store, folder: Path) -> None:
    (folder / "backups").mkdir()
    for some in (b"", b"SQLite format 3", b"nothing like a record" * 99):
        (folder / "backups" / f"robin-{TODAY}.db").write_bytes(some)
        with pytest.raises(CantRestore, match="isn't whole"):
            copies.backup(folder, TODAY)


def test_what_was_deleted_after_an_older_one_was_put_back_counts_as_later(
    store: Store, folder: Path, there: Path
) -> None:
    """Of two things, each was deleted once: one before the second copy was made, and
    the other after he was put back from the first."""
    one, _ = talk(store, "I have a tuba.")
    two, _ = talk(store, "I have a xylophone.")
    nightly(store, folder, START, 6)
    assert store.delete_conversation(START + NIGHT, one)
    nightly(store, folder, START + NIGHT, 6)
    store.close()
    assert restore(copies.backup(folder, TODAY), folder, START).back
    again = Store(folder)
    assert again.delete_conversation(START + NIGHT, two)
    again.close()
    assert restore(copies.backup(folder, TODAY + NIGHT), folder, START + NIGHT).back


def test_one_that_cant_be_read_now_is_no_reason_to_take_an_older_one(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """iCloud may have taken it off this Mac, and there's no Wi-Fi."""
    for n in range(2):
        assert each_night(store, folder, there, START + n * NIGHT) == ()
    newest = the_copy(there, TODAY + NIGHT)
    newest.chmod(0)
    with pytest.raises(CantRestore, match="wait until it has come"):
        choose(there)
    newest.chmod(0o600)
    assert choose(there)[0].named.day == TODAY + NIGHT


def test_if_the_copy_cant_be_written_here_nothing_is_moved(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    talk(store, "I have a tuba.")
    assert each_night(store, folder, there, START) == ()
    store.close()
    before, here = all_of(folder / "robin.db"), {f.name for f in folder.iterdir()}
    this, _ = choose(there)

    def broken(*_: object) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(Path, "write_bytes", broken)
    with pytest.raises(OSError, match="full"):
        restore(this, folder, START)
    assert all_of(folder / "robin.db") == before
    assert {f.name for f in folder.iterdir()} == here


# ---- the commands ----


@pytest.fixture
def his(monkeypatch: pytest.MonkeyPatch, folder: Path) -> Path:
    monkeypatch.setattr(copies, "HOME", folder)
    return folder


def run(capsys: pytest.CaptureFixture[str], what: Callable[[], None]) -> str:
    try:
        what()
    except SystemExit as e:
        return f"{capsys.readouterr().out}{e.code}"
    return capsys.readouterr().out


def test_a_key_thats_typed_for_a_new_copy_is_typed_twice(
    store: Store,
    his: Path,
    there: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One that was sealed with a slip of the finger would be lost."""
    talk(store, "I have a tuba.")
    store.close()

    def missing() -> Config:
        raise BadConfig("agent.toml is missing")

    typed = [COPIES_KEY, "a-slip-of-the-finger", *2 * ["a-clé-with-an-accent"]]
    typed += 3 * [COPIES_KEY]

    def ask(prompt: str) -> str:
        return typed.pop(0)

    monkeypatch.setattr(copies, "load_config", missing)
    monkeypatch.setattr(copies, "getpass", ask)
    to = ["--to", str(there)]
    said = run(capsys, lambda: copies.copy_now(to))
    assert said == "Those weren't the same. Nothing was done."
    # On another keyboard it may be other bytes.
    assert "without accents" in run(capsys, lambda: copies.copy_now(to))
    assert [*there.iterdir()] == []
    assert run(capsys, lambda: copies.copy_now(to)).startswith("Copied to")
    # On a new Mac there's no agent.toml yet, and no file with the key.
    said = run(capsys, lambda: copies.put_back(["--from", str(there)]))
    assert said.startswith("He'd be put back") and typed == []


def test_the_commands(
    store: Store,
    his: Path,
    there: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    key = tmp_path / "key"
    key.touch(mode=0o600)
    key.write_text(COPIES_KEY)
    where: list[Copies | None] = [None]
    monkeypatch.setattr(copies, "load_config", lambda: Config(key, key, key, where[0]))
    said = run(capsys, lambda: copies.copy_now([]))
    assert said == "Which folder? None has been chosen: --to FOLDER"
    where[0] = Copies(there, key)
    talk(store, "I have a tuba.")
    typed = ["not-the-key-at-all", COPIES_KEY]

    def ask(prompt: str) -> str:
        return typed.pop(0)

    # The first time, somebody has to show that they've kept it.
    monkeypatch.setattr(copies, "getpass", ask)
    said = run(capsys, lambda: copies.copy_now([]))
    assert (
        "Type it as you've kept it" in said and "Nothing was copied. That isn't" in said
    )
    assert [*there.iterdir()] == []
    assert "Copied to" in run(capsys, lambda: copies.copy_now([])) and typed == []
    said = run(capsys, lambda: copies.copy_now([]))
    assert said.startswith(f"Copied to {there}. The copies there are from ")
    talk(store, "I have a xylophone.")
    store.close()
    before = all_of(his / "robin.db")
    said = run(capsys, lambda: copies.put_back([]))
    assert "with 1 conversations and 1 notes" in said and "moved aside" in said
    assert "Nothing was done. To do it, add --yes." in said
    assert all_of(his / "robin.db") == before
    assert copies.BACK not in said
    store = Store(his)
    assert store.delete_note(store.notes()[0].number)[0]
    store.close()
    assert copies.BACK in run(capsys, lambda: copies.put_back([]))
    said = run(capsys, lambda: copies.put_back(["--yes"]))
    assert f"{copies.BACK} Delete it again now" in said
    assert said.startswith("Done.") and "What was here before is in" in said
    assert len(all_of(his / "robin.db")["notes"]) == 1
    said = run(capsys, lambda: copies.put_back(["--from", str(tmp_path / "no")]))
    assert said == f"Nothing was done. There's no folder {tmp_path / 'no'}"
    said = run(capsys, lambda: copies.put_back(["--backup", "2026-05-04"]))
    assert said.startswith("Nothing was done. There's no backup from that day")
    # Another key is only used once it has been typed as well.
    new = "another-key-entirely"
    key.write_text(new)
    said = run(capsys, lambda: copies.copy_now([]))
    assert "isn't the one that was typed" in said and new not in said
    typed[:] = [new]
    assert "Copied to" in run(capsys, lambda: copies.copy_now(["--new-key"]))
    key.write_text(COPIES_KEY)
    typed[:] = [COPIES_KEY]
    assert "Copied to" in run(capsys, lambda: copies.copy_now(["--new-key"]))
    typed[:] = ["not-the-key-at-all", COPIES_KEY]
    said = run(capsys, lambda: copies.put_back(["--type-key"]))
    assert said.startswith("Nothing was done. That key doesn't open robin-")
    said = run(capsys, lambda: copies.put_back(["--type-key"]))
    assert said.startswith("He'd be put back") and typed == []
    said = run(capsys, lambda: copies.put_back(["--stand-in"]))
    assert "None has been chosen" in said
    other = tmp_path / "other"
    other.mkdir()
    said = run(capsys, lambda: copies.copy_now(["--to", str(other)]))
    assert "what's deleted from now on stays in that copy" in said
    said = run(capsys, lambda: copies.copy_now(["--to", str(there)]))
    assert "stays in that copy" not in said

    def broken(*_: object) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(Path, "write_bytes", broken)
    said = run(capsys, lambda: copies.put_back(["--from", str(other), "--yes"]))
    assert "He couldn't be put back. OSError: the disk is full." in said
