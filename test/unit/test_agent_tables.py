"""The steps that bring an old record up to date: robin.agent.tables."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from agent_old_record import writes_version
from agent_sim import START

from robin.agent.nightly import DAYS, nightly
from robin.agent.store import BACKUPS, Damaged, Store
from robin.agent.tables import SINCE, TABLES, VERSION

# The fingerprint of each step that has been on GitHub. Somebody's record may have gone
# through it, so none of these ever changes. A new step gets a line of its own.
SHIPPED = {
    1: "f5d8aa7b1ae5865d",
    2: "2b5e607828a6521b",
    3: "c75cb0d3d6c63589",
    4: "f66eca7865fd1255",
    5: "6548a327bf5b0501",
    6: "273db74f7f86c9ee",
    7: "9a88c89a6caae270",
    8: "8ed4d558f5ee0b5f",
    9: "60f271985b9e3aee",
    10: "cabe45857c528410",
    11: "c0219a71f60b67d2",
    12: "b3f8414e3dac3e23",
    13: "6a5d592c5e1fe2ac",
    14: "6dfe88fdd1865f57",
    15: "ede9090a0238fcb8",
    16: "5683174017d0310f",
    17: "30e049db2c7cd2de",
    18: "22ddd62b738d3c79",
    19: "ec7b1dbbc07aea4d",
    20: "366b0ac5d547a8c8",
    21: "a827c8c53c2d151b",
    22: "aa3b86b0bc04a022",
    23: "b83bfb54d648c485",
    24: "199d59bcb10650ef",
}


def test_no_step_that_anybody_may_have_gone_through_ever_changes() -> None:
    """If this fails, put the step back as it was, and add another at the end."""
    steps = {1: TABLES, **SINCE}
    assert {v: sha256(x.encode()).hexdigest()[:16] for v, x in steps.items()} == SHIPPED


def test_the_version_is_that_of_the_last_step() -> None:
    assert [*SINCE] == [*range(2, VERSION + 1)]


# ---- and the record as it was ----


def _old(folder: Path, m: pytest.MonkeyPatch, version: int = 3) -> Path:
    """A record of that version with something in it, and then it's brought up to date.
    Where it's kept as it was."""
    with m.context() as older:
        writes_version(older, version)
        store = Store(folder)
        store.close()
    with sqlite3.connect(folder / "robin.db") as db:
        db.execute("INSERT INTO spending VALUES (1, '2026-01-01', '2026-01-01', 1, 1)")
    db.close()
    Store(folder).close()
    today = date.today().isoformat()
    return folder / BACKUPS / f"robin-{today}-version-{version}.db"


def _read(file: Path) -> tuple[int, int]:
    with closing(sqlite3.connect(file)) as db:
        [version] = db.execute("PRAGMA user_version").fetchone()
        [rows] = db.execute("SELECT count(*) FROM spending").fetchone()
    return version, rows


def test_its_kept_as_it_was_before_its_brought_up_to_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """There's no way back, so if a step is wrong, this is all that there is."""
    kept = _old(tmp_path, monkeypatch)
    assert _read(kept) == (3, 1) and _read(tmp_path / "robin.db") == (VERSION, 1)
    assert kept.stat().st_mode & 0o777 == 0o600
    assert [*kept.parent.iterdir()] == [kept]


def test_a_new_record_and_one_that_is_up_to_date_need_none(tmp_path: Path) -> None:
    for _ in range(2):
        Store(tmp_path).close()
    assert not (tmp_path / BACKUPS).exists()


def test_without_room_for_that_nothing_is_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / BACKUPS).touch()  # so nothing can be put there
    with pytest.raises(FileExistsError):
        _old(tmp_path, monkeypatch)
    assert _read(tmp_path / "robin.db") == (3, 1)


def test_it_goes_when_the_backups_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Or what somebody has deleted since would be in it for ever."""
    kept = _old(tmp_path, monkeypatch)
    half = kept.with_name("new-1.db")  # of one that was stopped
    half.touch()
    now = START.replace(year=date.today().year, month=1, day=1)
    now += date.today() - now.date()
    store = Store(tmp_path)
    for days in (0, DAYS - 1):
        nightly(store, tmp_path, now + timedelta(days=days), 12)
        assert kept.exists() and not half.exists()
    nightly(store, tmp_path, now + timedelta(days=DAYS), 12)
    assert not kept.exists()
    store.close()


def test_it_never_passes_for_a_good_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It's kept of a damaged record too. Then the last good one is still the last, and
    stays, or there'd soon be none."""
    _old(tmp_path, monkeypatch)
    now = datetime.now().astimezone()
    good = tmp_path / BACKUPS / f"robin-{now.date() - timedelta(days=DAYS + 1)}.db"
    good.touch()
    store = Store(tmp_path)

    def damaged(to: Path) -> None:
        raise Damaged

    monkeypatch.setattr(store, "copy", damaged)
    nightly(store, tmp_path, now, 12)
    assert good.exists()
    [(words,)] = sqlite3.connect(tmp_path / "robin.db").execute(
        "SELECT words FROM messages"
    )
    assert f"{now.date() - timedelta(days=DAYS + 1):%-d %B %Y}" in words
    store.close()
