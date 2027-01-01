"""The numbers that he knows voices and faces by, in the copies of him outside the Mac.
No number here was made from anybody."""

import shutil
import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from agent_sim import COPIES_KEY, START, sealed_in
from desk_sim import RealLife

from robin.agent import beside, sealed
from robin.agent.copies import (
    CantRestore,
    Copy,
    backup,
    choose,
    comes_back,
    known_here,
    restore,
)
from robin.agent.desk import RealDesk
from robin.agent.elsewhere import (
    NOT_OUT,
    OUT,
    UNREADABLE,
    LeftOut,
    copies,
    copy,
    each_night,
    purge,
)
from robin.agent.nightly import nightly
from robin.agent.store import Store
from robin.shared.config import Key

KEY = Key(COPIES_KEY)
NIGHT = timedelta(days=1)
VOICE = "voices/some-model/marigold.npy"
OTHER = "voices/some-model/bertram.npy"
FACE = "faces/known/another-model/marigold.npy"
VISITOR = "visitors/some-model/7.npy"
ALL = {VOICE, OTHER, FACE, VISITOR}


@pytest.fixture(autouse=True)
def soon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sealed, "SLOW", 1)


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
    return place


def numbers(seed: int) -> bytes:
    """As the interface writes them."""
    file = BytesIO()
    np.save(file, np.random.default_rng(seed).random((8, 192), np.float32))
    return file.getvalue()


def learns(folder: Path, *names: str) -> dict[str, bytes]:
    each = {name: numbers(i) for i, name in enumerate(sorted(names))}
    for name, data in each.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return each


def night(store: Store, folder: Path, there: Path, nights: int = 0) -> None:
    assert each_night(store, folder, sealed_in(there), START + nights * NIGHT) == ()


def newest(there: Path) -> Copy:
    this, bad = choose(there, KEY)
    assert not bad
    return this


def in_each(there: Path) -> list[set[str]]:
    """Whose are in the copies, the oldest first. Nobody can tell from outside."""
    found: list[set[str]] = []
    for _, file in sorted(copies(there).items()):
        assert b"marigold" not in file.read_bytes()
        db = sqlite3.connect(":memory:")
        db.deserialize(sealed.unseal(file.read_bytes(), KEY))
        found.append({x for (x,) in db.execute("SELECT name FROM numbers")})
        db.close()
    return found


def test_lost_and_put_back_he_has_the_same_numbers(
    store: Store, folder: Path, there: Path
) -> None:
    each = learns(folder, *ALL)
    night(store, folder, there)
    store.close()
    shutil.rmtree(folder)
    restore(newest(there), folder, START)
    assert beside.found(folder).files == each
    for name in each:
        assert (folder / name).stat().st_mode & 0o777 == 0o600
        for above in list(Path(name).parents)[:-1]:
            assert (folder / above).stat().st_mode & 0o777 == 0o700
    again = Store(folder)
    night(again, folder, there, 1)  # they're files again, and no table in his record
    again.close()
    assert in_each(there) == [ALL, ALL]


def test_the_numbers_are_never_in_his_record(
    store: Store, folder: Path, there: Path
) -> None:
    """Its backups on this Mac are kept for days after somebody is forgotten."""
    learns(folder, VOICE)
    night(store, folder, there)
    nightly(store, folder, START, 6)
    store.close()
    for file in (folder / "robin.db", *folder.glob("*/robin-*.db")):
        db = sqlite3.connect(file)
        sql = "SELECT name FROM sqlite_schema WHERE name = 'numbers'"
        assert not db.execute(sql).fetchall()
        db.close()


def test_nothing_else_beside_his_record_goes_along(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, VOICE)
    others = (
        "voices/some-model/marigold.wav",
        "voices/some-model/marigold.new",
        "voices/stray.npy",
        "faces/photos/marigold/one.jpg",
        "faces/known/another-model/.hidden.npy",
        "maps/home/one.npy",
    )
    for name in others:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(numbers(1))
    night(store, folder, there)
    assert in_each(there) == [{VOICE}]


@pytest.mark.parametrize("name", [VOICE, FACE, VISITOR])
def test_whoever_is_forgotten_is_in_no_copy(
    store: Store, folder: Path, there: Path, name: str
) -> None:
    learns(folder, *ALL)
    for n in range(3):
        night(store, folder, there, n)
    (folder / name).unlink()
    now = START + 2 * NIGHT
    assert purge(store, folder, sealed_in(there), now) == OUT
    assert in_each(there) == [ALL - {name}]


def test_without_a_word_from_a_page_its_done_that_night(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    for n in range(3):
        night(store, folder, there, n)
    (folder / VOICE).unlink()
    night(store, folder, there, 3)
    assert in_each(there) == [ALL - {VOICE}]


@pytest.mark.parametrize("gone", ["folder", "key"])
def test_if_it_cant_be_now_its_done_later_also_if_theyre_learnt_again_before(
    store: Store, folder: Path, there: Path, gone: str
) -> None:
    learns(folder, *ALL)
    for n in range(3):
        night(store, folder, there, n)
    place = sealed_in(there)
    lost = there if gone == "folder" else place.key
    away = lost.rename(lost.with_name("away"))
    (folder / FACE).unlink()
    assert purge(store, folder, place, START + 2 * NIGHT) == NOT_OUT
    learns(folder, FACE)
    away.rename(lost)
    night(store, folder, there, 3)
    assert in_each(there) == [ALL]


def test_learnt_again_or_somebody_new_costs_no_copy(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, VOICE)
    night(store, folder, there)
    (folder / VOICE).write_bytes(numbers(99))
    night(store, folder, there, 1)
    learns(folder, FACE)
    night(store, folder, there, 2)
    assert in_each(there) == [{VOICE}, {VOICE}, {VOICE, FACE}]


@pytest.mark.parametrize(
    "how", ["cut short", "one byte", "a zip", "empty", "not numbers", "shut"]
)
def test_one_that_cant_be_read_costs_no_copy_and_the_adults_hear_of_it(
    store: Store, folder: Path, there: Path, how: str
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    file = folder / VOICE
    data = file.read_bytes()
    if how == "cut short":
        file.write_bytes(data[:-9])
    elif how == "one byte":  # which numpy takes for something to parse, and can't
        file.write_bytes(data[:8] + b"\x01" + data[9:])
    elif how == "a zip":
        file.write_bytes(b"PK\x03\x04" + data[4:])
    elif how == "empty":
        file.write_bytes(b"")
    elif how == "not numbers":
        np.save(file, np.full((8, 192), np.nan, np.float32))
    else:
        file.chmod(0)
    for n in (1, 2):
        [why] = each_night(store, folder, sealed_in(there), START + n * NIGHT)
        assert isinstance(why, LeftOut) and "marigold" not in str(why)
    # The good one from the first night is still there.
    assert in_each(there) == [ALL, ALL - {VOICE}, ALL - {VOICE}]
    assert store.waiting() == [f"{UNREADABLE} (not tried yet)"]
    # Nor does it stop whoever deletes something, or say for ever whose it was.
    (folder / VISITOR).unlink()
    assert purge(store, folder, sealed_in(there), START + 2 * NIGHT) == OUT
    db = sqlite3.connect(folder / "robin.db")
    assert "marigold" not in str(db.execute("SELECT * FROM messages").fetchall())
    db.close()


def test_a_folder_that_cant_be_read_isnt_everybody_forgotten(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    (folder / "voices").chmod(0)
    try:
        [why] = each_night(store, folder, sealed_in(there), START + NIGHT)
    finally:
        (folder / "voices").chmod(0o700)
    assert isinstance(why, LeftOut)
    assert in_each(there) == [ALL, {FACE, VISITOR}]


def test_whats_here_is_moved_aside_with_the_record(
    store: Store, folder: Path, there: Path
) -> None:
    old = learns(folder, VOICE)
    night(store, folder, there)
    new = learns(folder, VOICE, VISITOR)
    (folder / VOICE).write_bytes(numbers(99))
    new[VOICE] = numbers(99)
    store.close()
    done = restore(newest(there), folder, START)
    assert beside.found(folder).files == old
    assert done.aside and beside.found(done.aside).files == new


def test_a_backup_says_nothing_of_them_so_they_stay(store: Store, folder: Path) -> None:
    each = learns(folder, *ALL)
    nightly(store, folder, START, 6)
    store.close()
    done = restore(backup(folder, START.date()), folder, START)
    assert beside.found(folder).files == each
    assert done.aside and not beside.found(done.aside).files


def test_nor_does_a_copy_from_before_they_were_in_it(
    store: Store, folder: Path, there: Path
) -> None:
    each = learns(folder, *ALL)
    night(store, folder, there)
    [file] = copies(there).values()
    db = sqlite3.connect(":memory:", autocommit=True)
    db.deserialize(sealed.unseal(file.read_bytes(), KEY))
    for table in ("numbers", "visitors", "offered"):
        db.execute(f"DROP TABLE {table}")
    db.execute("ALTER TABLE elsewhere DROP COLUMN numbers")
    db.execute("PRAGMA user_version = 22")
    file.write_bytes(sealed.seal(db.serialize(), KEY))
    db.close()
    store.close()
    restore(newest(there), folder, START)
    assert beside.found(folder).files == each


def test_whoever_was_forgotten_since_is_back_and_thats_said(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    this = newest(there)
    (folder / VOICE).unlink()
    purge(store, folder, sealed_in(there), START)
    store.close()
    assert restore(this, folder, START).back


@pytest.mark.parametrize(
    "name", ["../outside.npy", "robin.db", "voices/m/../../../x.npy", "/tmp/x.npy"]
)
def test_a_copy_writes_nowhere_else(tmp_path: Path, name: str) -> None:
    folder = tmp_path / "his"
    folder.mkdir()
    beside.put(folder, {name: b"", VOICE: numbers(1)})
    files = {str(x.relative_to(tmp_path)) for x in tmp_path.rglob("*") if x.is_file()}
    assert files == {f"his/{VOICE}"}


def test_the_page_says_what_became_of_the_copies(tmp_path: Path, there: Path) -> None:
    life = RealLife(tmp_path)
    learns(life.record, *ALL)
    night(life.store, life.record, there)
    desk = RealDesk(life.record, life.private, life.now, copies=sealed_in(there))
    (life.record / VOICE).unlink()
    assert desk.forgotten("marigold") == OUT
    assert in_each(there) == [ALL - {VOICE}]
    there.rename(there.with_name("away"))
    (life.record / OTHER).unlink()
    assert desk.forgotten("marigold") == NOT_OUT
    assert life.desk.forgotten("marigold") == ""  # nobody has chosen a folder


def test_one_that_was_left_out_of_his_copy_isnt_forgotten_when_hes_put_back(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    (folder / VOICE).write_bytes(b"spoilt")
    each_night(store, folder, sealed_in(there), START + NIGHT)
    store.close()
    shutil.rmtree(folder)
    restore(newest(there), folder, START + NIGHT)
    again = Store(folder)
    night(again, folder, there, 2)
    again.close()
    assert in_each(there) == [ALL, ALL - {VOICE}, ALL - {VOICE}]


def test_from_an_old_backup_he_still_knows_what_the_copies_have(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, FACE)
    night(store, folder, there)
    nightly(store, folder, START, 6)
    (folder / FACE).unlink()
    night(store, folder, there, 1)  # and that one is out of them already
    learns(folder, VOICE, OTHER)
    night(store, folder, there, 2)
    store.close()
    restore(backup(folder, START.date()), folder, START + 2 * NIGHT)
    again = Store(folder)
    night(again, folder, there, 3)
    # Nobody has been forgotten, so none of them goes.
    assert in_each(there) == [set(), {VOICE, OTHER}, {VOICE, OTHER}]
    again.close()
    restore(backup(folder, START.date()), folder, START + 3 * NIGHT)
    (folder / VOICE).unlink()
    again = Store(folder)
    assert purge(again, folder, sealed_in(there), START + 3 * NIGHT) == OUT
    again.close()
    assert in_each(there) == [{OTHER}]


def test_whoever_was_forgotten_by_hand_is_back_and_thats_said(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    this = newest(there)
    store.close()
    assert not comes_back(this, known_here(folder))
    (folder / FACE).unlink()
    assert comes_back(this, known_here(folder))
    assert restore(this, folder, START).back


def test_whoever_was_forgotten_and_isnt_back_still_goes_from_later_copies(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, VOICE)
    night(store, folder, there)
    first = newest(there)
    learns(folder, VOICE, FACE)
    night(store, folder, there, 1)
    (folder / FACE).unlink()
    store.close()
    restore(first, folder, START + NIGHT)
    again = Store(folder)
    night(again, folder, there, 2)
    again.close()
    assert in_each(there) == [{VOICE}]


def test_forgotten_while_a_copy_is_made_they_go_with_the_next(
    store: Store, folder: Path, there: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another program did it, just after this one had read the files."""
    learns(folder, *ALL)
    real = store.copy_to_send

    def meanwhile(to: Path, numbers: dict[str, bytes], followed: bool) -> int:
        (folder / VOICE).unlink()
        other = Store(folder)
        other.numbers_gone(beside.found(folder).gone(other.copied_numbers))
        other.close()
        return real(to, numbers, followed)

    with monkeypatch.context() as m:
        m.setattr(store, "copy_to_send", meanwhile)
        night(store, folder, there)
    assert in_each(there) == [ALL]
    night(store, folder, there, 1)
    assert in_each(there) == [ALL - {VOICE}]


def test_if_they_cant_be_moved_aside_nothing_is_moved(
    store: Store, folder: Path, there: Path
) -> None:
    learns(folder, *ALL)
    night(store, folder, there)
    this = newest(there)
    store.close()
    (folder / "voices").chmod(0)
    try:
        with pytest.raises(CantRestore, match="voices"):
            restore(this, folder, START)
        assert (folder / "robin.db").exists() and (folder / FACE).exists()
    finally:
        (folder / "voices").chmod(0o700)


def test_a_copy_that_nobody_follows_settles_nothing(
    store: Store, folder: Path, there: Path, tmp_path: Path
) -> None:
    learns(folder, VOICE)
    (tmp_path / "stick").mkdir()
    copy(store, folder, tmp_path / "stick", KEY, START.date(), usual=False)
    assert in_each(tmp_path / "stick") == [{VOICE}] and store.copied_numbers == set()


def test_from_a_backup_over_a_damaged_record_he_knows_it_by_whats_here(
    store: Store, folder: Path, there: Path
) -> None:
    """Nobody can read any more which files the copies have."""
    nightly(store, folder, START, 6)
    learns(folder, VOICE, FACE)
    night(store, folder, there)
    store.close()
    (folder / "robin.db").write_bytes(b"spoilt" * 1000)
    assert restore(backup(folder, START.date()), folder, START).unknown
    (folder / VOICE).unlink()
    again = Store(folder)
    assert purge(again, folder, sealed_in(there), START) == OUT
    again.close()
    assert in_each(there) == [{FACE}]
