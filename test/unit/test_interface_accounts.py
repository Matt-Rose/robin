"""Who may sign in to the adults' pages: invitations, passkeys, and being signed in."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from clockwork import START

from robin.between import Adult
from robin.interface.pages.accounts import (
    ASKED,
    FRESH,
    IDLE,
    INVITED,
    LONGEST_IN,
    Accounts,
    Purpose,
    Refused,
    Session,
    digest,
)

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
    a = Accounts(path, clock)
    a.sync([MARIGOLD, BERTRAM])
    yield a
    a.close()


def enter(some: Accounts, name: str = "marigold") -> str:
    person = some.person(name)
    assert person
    return some.open(person)


def test_only_its_owner_can_read_the_file(some: Accounts, path: Path) -> None:
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700


# ---- a new device ----


def test_an_invitation_is_for_one_adult_until_its_used(some: Accounts) -> None:
    secret = some.invite("marigold")
    assert some.invited(secret)  # their Face ID may fail the first time
    person = some.invited(secret)
    assert person and person.id == "marigold"
    some.accepted(person)
    assert some.invited(secret) is None
    assert some.invited("guessed") is None


def test_an_invitation_ends_soon(some: Accounts, clock: Clock) -> None:
    secret = some.invite("marigold")
    clock.now += INVITED
    assert some.invited(secret)
    clock.now += timedelta(seconds=1)
    assert some.invited(secret) is None


def test_a_new_invitation_ends_the_one_before(some: Accounts) -> None:
    other, old, new = (some.invite(x) for x in ("bertram", "marigold", "marigold"))
    assert some.invited(old) is None
    assert some.invited(new) and some.invited(other)


def test_only_an_adult_can_be_invited(some: Accounts) -> None:
    with pytest.raises(Refused):
        some.invite("tuppence")
    secret = some.invite("marigold")
    some.sync([BERTRAM])
    some.sync([MARIGOLD, BERTRAM])
    assert some.invited(secret) is None


def test_neither_an_invitation_nor_a_cookie_is_in_the_file(
    some: Accounts, path: Path
) -> None:
    secrets = some.invite("marigold"), enter(some)
    data = b"".join(p.read_bytes() for p in path.parent.iterdir())
    for x in secrets:
        assert digest(x).encode() in data and x.encode() not in data


# ---- being signed in ----


def test_a_session_ends_when_it_isnt_used(some: Accounts, clock: Clock) -> None:
    token = enter(some)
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
    token = enter(some)
    for _ in range(LONGEST_IN.days):
        clock.now += timedelta(days=1)
        assert some.session(token)
    clock.now += timedelta(days=1)
    assert some.session(token) is None


def test_its_fresh_for_a_quarter_of_an_hour_or_until_they_prove_it_again(
    some: Accounts, clock: Clock
) -> None:
    token = enter(some)
    clock.now += FRESH
    session = some.session(token)
    assert session and session.fresh
    clock.now += timedelta(seconds=1)
    session = some.session(token)
    assert session and not session.fresh
    some.prove(session)
    session = some.session(token)
    assert session and session.fresh


def test_signing_out_ends_only_that_one(some: Accounts) -> None:
    one, two = enter(some), enter(some)
    session = some.session(one)
    assert session
    some.sign_out(session)
    assert some.session(one) is None and some.session(two)


def test_whoever_isnt_an_adult_any_more_is_out_at_once(some: Accounts) -> None:
    token = enter(some)
    some.add_passkey("marigold", b"theirs", b"key", 0, "iPhone")
    some.sync([BERTRAM])
    assert some.session(token) is None and some.person("marigold") is None
    some.sync([MARIGOLD, BERTRAM])  # somebody new, with the same id
    assert some.session(token) is None and not some.passkeys("marigold")


def test_a_new_name_keeps_the_same_account(some: Accounts) -> None:
    before = some.person("marigold")
    some.sync([Adult("marigold", "Goldie"), BERTRAM])
    after = some.person("marigold")
    assert before and after and before.handle == after.handle
    assert after.name == "Goldie"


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
    session = some.session(some.open(person))
    assert session
    return session


def test_removing_a_passkey_signs_out_all_their_other_devices(
    some: Accounts, path: Path
) -> None:
    some.add_passkey("marigold", b"lost", b"key", 0, "iPhone")
    some.add_passkey("marigold", b"other", b"key", 0, "Mac")
    person, lost = some.person("marigold"), some.passkey(b"lost")
    assert person and lost
    phone, mac = some.open(person), some.session(some.open(person))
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
    some.add_passkey("bertram", b"new", b"key", 0, "iPhone")
    some.remove_passkey(signed_in(some, "bertram"), only.id)


def test_the_same_passkey_cant_be_added_twice(some: Accounts) -> None:
    some.add_passkey("marigold", b"one", b"key", 0, "iPhone")
    with pytest.raises(Refused):
        some.add_passkey("bertram", b"one", b"other", 0, "iPhone")


def test_its_all_still_there_after_a_restart(
    some: Accounts, path: Path, clock: Clock
) -> None:
    token = enter(some)
    again = Accounts(path, clock)
    assert again.session(token)
    again.close()
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
