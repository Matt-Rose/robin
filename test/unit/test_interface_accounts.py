"""Who may sign in to the adults' pages: passwords, waiting, and being signed in."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from clockwork import START

from robin.between import Adult
from robin.interface.pages.accounts import (
    ASKED,
    FREE,
    FRESH,
    IDLE,
    LONGEST_IN,
    MOST,
    Accounts,
    Purpose,
    Refused,
    Session,
    Slow,
    Wrong,
    digest,
)

QUICK = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
GOOD, HERE = "a snail in the garden", "192.168.1.20"
MARIGOLD, BERTRAM = Adult("marigold", "Marigold"), Adult("bertram", "Bertie B")


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "pages" / "accounts.db"


@pytest.fixture
def some(path: Path, clock: Clock) -> Iterator[Accounts]:
    a = Accounts(path, clock, QUICK)
    a.sync([MARIGOLD, BERTRAM])
    a.set_password("marigold", GOOD)
    yield a
    a.close()


def wrong(some: Accounts, name: str = "marigold", client: str = HERE) -> None:
    with pytest.raises(Wrong):
        some.check_password(name, "a slug in the garden", client)


def test_only_its_owner_can_read_the_file(some: Accounts, path: Path) -> None:
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700


def test_the_right_password_works_by_name_or_id(some: Accounts) -> None:
    assert some.check_password(" MARIGOLD ", GOOD, HERE).id == "marigold"
    some.set_password("bertram", GOOD)
    assert some.check_password("bertie b", GOOD, HERE).id == "bertram"
    assert some.check_password("bertram", GOOD, HERE).id == "bertram"


def test_a_wrong_password_a_wrong_name_and_no_password_are_all_the_same(
    some: Accounts,
) -> None:
    wrong(some)
    wrong(some, "zebulon")
    with pytest.raises(Wrong):
        some.check_password("bertram", GOOD, HERE)


def test_a_name_that_two_have_is_nobodys(some: Accounts) -> None:
    some.sync([MARIGOLD, Adult("other", "Marigold")])
    with pytest.raises(Wrong):
        some.check_password("other marigold", GOOD, HERE)
    with pytest.raises(Wrong):
        some.check_password("marigold", GOOD, HERE)


def test_neither_the_password_nor_the_cookie_is_in_the_file(
    some: Accounts, path: Path
) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    data = b"".join(p.read_bytes() for p in path.parent.iterdir())
    assert b"$argon2id$" in data
    assert GOOD.encode() not in data and token.encode() not in data


@pytest.mark.parametrize("bad", ["eleven char", "", "x" * 1025])
def test_a_short_password_is_refused(some: Accounts, bad: str) -> None:
    with pytest.raises(Refused):
        some.set_password("marigold", bad)
    assert some.check_password("marigold", GOOD, HERE)


def test_after_a_few_wrong_guesses_even_the_right_one_has_to_wait(
    some: Accounts, clock: Clock
) -> None:
    for _ in range(FREE):
        wrong(some)
    with pytest.raises(Slow) as e:
        some.check_password("marigold", GOOD, "192.168.1.99")
    clock.now += e.value.wait
    assert some.check_password("marigold", GOOD, HERE)
    wrong(some)  # and it starts again from nothing


def test_waiting_doubles_and_never_locks_anybody_out(
    some: Accounts, clock: Clock
) -> None:
    waits: list[float] = []
    for i in range(20):
        wrong(some, client=f"192.168.1.{i}")
        try:
            some.check_password("marigold", "x", f"192.168.2.{i}")
        except Slow as e:
            waits.append(e.wait.total_seconds())
            clock.now += e.wait
        except Wrong:
            pass
    assert waits[:4] == [1, 2, 4, 8]
    assert max(waits) == waits[-1] == MOST["person"].total_seconds()


def test_one_device_that_tries_many_names_is_slowed_too(some: Accounts) -> None:
    for name in ("a", "b", "c"):
        wrong(some, name)
    with pytest.raises(Slow):
        some.check_password("marigold", GOOD, HERE)
    assert some.check_password("marigold", GOOD, "192.168.1.21")


def test_a_name_that_isnt_there_is_slowed_like_one_that_is(some: Accounts) -> None:
    for i in range(FREE):
        wrong(some, "zebulon", f"192.168.1.{i}")
    with pytest.raises(Slow):
        some.check_password("zebulon", GOOD, HERE)


# ---- being signed in ----


def test_a_session_ends_when_it_isnt_used(some: Accounts, clock: Clock) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    clock.now += IDLE
    assert some.session(token)
    clock.now += IDLE
    assert some.session(token)
    clock.now += IDLE + timedelta(seconds=1)
    assert some.session(token) is None
    clock.now -= IDLE
    assert some.session(token) is None


def test_a_session_ends_in_the_end_however_much_its_used(
    some: Accounts, clock: Clock
) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    for _ in range(LONGEST_IN.days):
        clock.now += timedelta(days=1)
        assert some.session(token)
    clock.now += timedelta(days=1)
    assert some.session(token) is None


def test_a_password_typed_as_a_name_isnt_kept(some: Accounts, path: Path) -> None:
    wrong(some, GOOD)
    kept = sqlite3.connect(path).execute("SELECT whose FROM guesses").fetchall()
    assert len(kept) == 2 and digest(GOOD) not in str(kept)


def test_its_fresh_for_a_quarter_of_an_hour_or_until_they_prove_it_again(
    some: Accounts, clock: Clock
) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    clock.now += FRESH
    session = some.session(token)
    assert session and session.fresh
    clock.now += timedelta(seconds=1)
    session = some.session(token)
    assert session and not session.fresh
    some.prove(session)
    session = some.session(token)
    assert session and session.fresh


def test_signing_out_ends_that_one_and_a_new_password_ends_them_all(
    some: Accounts,
) -> None:
    person = some.check_password("marigold", GOOD, HERE)
    one, two = some.open(person, "iPhone"), some.open(person, "Mac")
    session = some.session(one)
    assert session
    some.sign_out(session)
    assert some.session(one) is None and some.session(two)
    some.set_password("marigold", GOOD + "!")
    assert some.session(two) is None


def test_whoever_isnt_an_adult_any_more_is_out_at_once(some: Accounts) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    some.add_passkey("marigold", b"theirs", b"key", 0, "iPhone")
    some.sync([BERTRAM])
    assert some.session(token) is None
    with pytest.raises(Wrong):
        some.check_password("marigold", GOOD, HERE)
    with pytest.raises(Refused):
        some.set_password("marigold", GOOD)
    some.sync([MARIGOLD, BERTRAM])  # somebody new, with the same id
    with pytest.raises(Wrong):
        some.check_password("marigold", GOOD, "192.168.1.21")
    assert not some.has_password("marigold") and not some.passkeys("marigold")


def test_a_new_name_keeps_the_same_account(some: Accounts) -> None:
    before = some.person("marigold")
    some.sync([Adult("marigold", "Goldie"), BERTRAM])
    after = some.person("marigold")
    assert before and after and before.handle == after.handle
    assert some.check_password("goldie", GOOD, HERE).name == "Goldie"


# ---- passkeys ----


def test_a_challenge_is_answered_once_in_time_and_for_what_it_was_asked(
    some: Accounts, clock: Clock
) -> None:
    one = some.ask(Purpose.SIGN_IN, None)
    assert some.answered(one, Purpose.SIGN_IN, None)
    assert not some.answered(one, Purpose.SIGN_IN, None)
    assert not some.answered(b"never asked", Purpose.SIGN_IN, None)
    assert not some.answered(some.ask(Purpose.SIGN_IN, None), Purpose.ADD, None)
    other = some.ask(Purpose.ADD, "marigold")
    assert not some.answered(other, Purpose.ADD, "bertram")
    late = some.ask(Purpose.SIGN_IN, None)
    clock.now += ASKED + timedelta(seconds=1)
    assert not some.answered(late, Purpose.SIGN_IN, None)


def signed_in(some: Accounts, name: str) -> Session:
    person = some.person(name)
    assert person
    session = some.session(some.open(person, "Mac"))
    assert session
    return session


def test_removing_a_passkey_signs_out_all_their_other_devices(
    some: Accounts, path: Path
) -> None:
    some.add_passkey("marigold", b"lost", b"key", 0, "iPhone")
    person, lost = some.person("marigold"), some.passkey(b"lost")
    assert person and lost
    phone, mac = some.open(person, "iPhone"), some.session(some.open(person, "Mac"))
    other = signed_in(some, "bertram")
    assert mac
    with pytest.raises(Refused):
        some.remove_passkey(other, lost.id)
    assert some.session(phone)
    some.remove_passkey(mac, lost.id)
    assert some.session(phone) is None
    assert {s.token for s in (mac, other)} == {
        x for (x,) in sqlite3.connect(path).execute("SELECT token FROM sessions")
    }
    assert some.passkey(b"lost") is None


def test_the_only_way_in_cant_be_removed(some: Accounts) -> None:
    some.add_passkey("bertram", b"only", b"key", 0, "iPhone")
    only = some.passkey(b"only")
    assert only
    with pytest.raises(Refused):
        some.remove_passkey(signed_in(some, "bertram"), only.id)
    some.set_password("bertram", GOOD)
    some.remove_passkey(signed_in(some, "bertram"), only.id)


def test_the_same_passkey_cant_be_added_twice(some: Accounts) -> None:
    some.add_passkey("marigold", b"one", b"key", 0, "iPhone")
    with pytest.raises(Refused):
        some.add_passkey("bertram", b"one", b"other", 0, "iPhone")


def test_its_all_still_there_after_a_restart(
    some: Accounts, path: Path, clock: Clock
) -> None:
    token = some.open(some.check_password("marigold", GOOD, HERE), "iPhone")
    again = Accounts(path, clock, QUICK)
    assert again.session(token)
    again.close()
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
