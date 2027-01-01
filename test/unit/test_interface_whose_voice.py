"""Whose voice is it like? robin.interface.whose_voice, and learnt.py under it."""

import os
from pathlib import Path

import numpy as np
import pytest

from robin.interface.learnt import Learnt, Numbers
from robin.interface.together import judge
from robin.interface.whose_voice import (
    ENOUGH,
    Shelf,
    Voice,
    file,
    forget,
    learnt,
    place,
)


def one(at: int) -> Numbers:
    """A voice that's like no other."""
    return np.eye(192, dtype=np.float32)[at]


def like(voice: Numbers, much: float) -> Numbers:
    """Somebody whose voice is that much like it."""
    return (much * voice + np.sqrt(1 - much**2) * one(191)).astype(np.float32)


MARIGOLD, BRAMBLE = one(0), one(1)


@pytest.fixture
def both(tmp_path: Path) -> Shelf:
    learn(tmp_path, "marigold", MARIGOLD)
    learn(tmp_path, "bramble", BRAMBLE)
    return Shelf(tmp_path, ADULTS)


def test_it_says_how_much_its_like_each(both: Shelf) -> None:
    found = both.likes([Voice(like(MARIGOLD, 0.6), 3)])
    assert found == {"Marigold": pytest.approx(0.6), "Bramble": pytest.approx(0)}


def test_a_word_or_two_isnt_enough(both: Shelf) -> None:
    assert both.likes([Voice(MARIGOLD, ENOUGH - 0.1)]) is None
    assert both.likes([]) is None
    assert both.likes([Voice(MARIGOLD, ENOUGH)])


def test_numbers_that_arent_are_nobodys(both: Shelf) -> None:
    junk = np.full(192, np.nan, np.float32)
    assert both.likes([Voice(junk, 3)]) is None
    assert both.likes([Voice(MARIGOLD, 3), Voice(junk, 3)]) is None


def test_its_their_average_that_counts(tmp_path: Path) -> None:
    each = np.stack([like(MARIGOLD, 0.8), 2 * like(MARIGOLD, 0.8)])
    np.save(tmp_path / "marigold.npy", each)
    found = Learnt(tmp_path, ADULTS).likes(like(MARIGOLD, 0.8))
    assert found == {"Marigold": pytest.approx(1)}


def test_if_two_people_said_it_its_nobodys(both: Shelf) -> None:
    """The part that's least like somebody counts."""
    mine, theirs, a_childs = Voice(MARIGOLD, 3), Voice(BRAMBLE, 3), Voice(one(5), 3)
    assert judge(both.likes([mine, mine]), None).person == "Marigold"
    for other in (theirs, a_childs):
        assert judge(both.likes([mine, other]), None).person is None
        assert judge(both.likes([other, mine]), None).person is None
    half = judge(both.likes([mine, Voice(like(MARIGOLD, 0.5), 3)]), None)
    assert half.person == "Marigold" and half.sure < 0.95


# ---- those that he has learnt, on the disk ----

ADULTS = {"marigold": "Marigold", "bramble": "Bramble"}


def learn(record: Path, person: str, voice: Numbers) -> None:
    place(record).mkdir(parents=True, exist_ok=True)
    np.save(file(record, person), voice[None])


def whose(shelf: Shelf, voice: Numbers) -> str | None:
    return judge(shelf.likes([Voice(voice, 3)]), None).person


def test_he_knows_them_by_name_as_soon_as_he_has_learnt_them(tmp_path: Path) -> None:
    shelf = Shelf(tmp_path, ADULTS)
    assert shelf.empty and whose(shelf, MARIGOLD) is None
    learn(tmp_path, "marigold", MARIGOLD)
    assert not shelf.empty and whose(shelf, MARIGOLD) == "Marigold"
    learn(tmp_path, "marigold", BRAMBLE)  # again, with a cold
    os.utime(file(tmp_path, "marigold"), (1, 1))
    assert whose(shelf, BRAMBLE) == "Marigold" and whose(shelf, MARIGOLD) is None


def test_what_the_pages_delete_he_has_forgotten(tmp_path: Path) -> None:
    learn(tmp_path, "marigold", MARIGOLD)
    shelf = Shelf(tmp_path, ADULTS)
    assert whose(shelf, MARIGOLD) == "Marigold"
    assert learnt(tmp_path, "marigold") and not learnt(tmp_path, "bramble")
    forget(tmp_path, "marigold")
    forget(tmp_path, "bramble")  # it was never there
    assert shelf.empty and whose(shelf, MARIGOLD) is None
    assert learnt(tmp_path, "marigold") is None


def test_it_goes_from_an_older_models_folder_too(tmp_path: Path) -> None:
    """Otherwise it would go into his copies for ever, and nobody would know."""
    learn(tmp_path, "marigold", MARIGOLD)
    learn(tmp_path, "marigold-b", BRAMBLE)
    old = place(tmp_path).parent / "another"
    old.mkdir()
    for x in place(tmp_path).iterdir():
        (old / x.name).write_bytes(x.read_bytes())
    forget(tmp_path, "marigold")
    left = [x for x in tmp_path.rglob("*") if x.is_file()]
    assert len(left) == 2 and {x.stem for x in left} == {"marigold-b"}


def test_only_the_adults_of_the_household_count(tmp_path: Path) -> None:
    learn(tmp_path, "somebody", MARIGOLD)
    assert whose(Shelf(tmp_path, ADULTS), MARIGOLD) is None


def test_those_of_another_model_dont_count(tmp_path: Path) -> None:
    other = place(tmp_path).parent / "another-model"
    other.mkdir(parents=True)
    np.save(other / "marigold.npy", MARIGOLD[None])
    assert Shelf(tmp_path, ADULTS).empty


@pytest.mark.parametrize("person", ["", "../bramble", "a/b", "Marigold", "x.npy"])
def test_an_id_is_never_a_path(tmp_path: Path, person: str) -> None:
    with pytest.raises(ValueError):
        forget(tmp_path, person)
