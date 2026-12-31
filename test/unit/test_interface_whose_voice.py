"""Whose voice is it, and how likely is that? robin.interface.whose_voice."""

import os
from pathlib import Path

import numpy as np
import pytest

from robin.interface.whose_voice import (
    ENOUGH,
    MOST,
    NOBODY,
    Known,
    Numbers,
    Shelf,
    Voice,
    Whose,
    file,
    forget,
    learnt,
    likely,
    place,
)


def one(at: int) -> Numbers:
    """A voice that's like no other."""
    return np.eye(192, dtype=np.float32)[at]


def like(voice: Numbers, much: float) -> Numbers:
    """Somebody whose voice is that much like it."""
    return (much * voice + np.sqrt(1 - much**2) * one(191)).astype(np.float32)


MARIGOLD, BRAMBLE = one(0), one(1)
KNOWN = Known({"marigold": MARIGOLD[None], "bramble": BRAMBLE[None]})


def test_the_more_its_like_theirs_the_surer_he_is() -> None:
    each = [KNOWN.whose(like(MARIGOLD, x), 3) for x in (0.45, 0.5, 0.55, 0.6)]
    assert {x.person for x in each} == {"marigold"}
    sure = [x.sure for x in each]
    assert sure == sorted(sure) and sure[0] < 0.8 < sure[1] < 0.95 < sure[-1]


@pytest.mark.parametrize("much", [0.0, 0.2, 0.3, 0.35])
def test_a_child_whom_he_never_learnt_isnt_an_adult(much: float) -> None:
    """Half of the children were less than 0.2 like one of two adults, and 97 in 100
    less than 0.35. It isn't enough that they're less like the other adult."""
    assert KNOWN.whose(like(MARIGOLD, much), 3).sure < 0.25


def test_hes_never_certain() -> None:
    assert KNOWN.whose(MARIGOLD, 30).sure == MOST < 1
    assert likely(1.0) == MOST


def test_a_word_or_two_isnt_enough() -> None:
    assert KNOWN.whose(MARIGOLD, ENOUGH - 0.1) == NOBODY
    assert KNOWN.whose(MARIGOLD, ENOUGH).person == "marigold"


def test_as_much_like_one_as_like_the_other_he_cant_say() -> None:
    both = ((MARIGOLD + BRAMBLE) / np.sqrt(2)).astype(np.float32)
    assert KNOWN.whose(both, 3) == NOBODY


def test_numbers_that_arent_are_nobodys() -> None:
    assert KNOWN.whose(np.full(192, np.nan, np.float32), 3) == NOBODY


def test_with_nobody_learnt_he_knows_nobody() -> None:
    assert Known({}).whose(MARIGOLD, 3) == NOBODY


def test_its_their_average_that_counts() -> None:
    each = np.stack([like(MARIGOLD, 0.8), 2 * like(MARIGOLD, 0.8)])
    [found] = {Known({"marigold": each}).whose(like(MARIGOLD, 0.8), 3)}
    assert found.sure == MOST


def test_if_two_people_said_it_its_nobodys() -> None:
    mine, theirs, a_childs = Voice(MARIGOLD, 3), Voice(BRAMBLE, 3), Voice(one(5), 3)
    assert KNOWN.all_of([mine, mine]).person == "marigold"
    assert KNOWN.all_of([mine, theirs]) == NOBODY
    assert KNOWN.all_of([mine, a_childs]).sure < 0.01
    assert KNOWN.all_of([mine, Voice(like(MARIGOLD, 0.5), 3)]).sure < 0.95
    assert KNOWN.all_of([]) == NOBODY


# ---- those that he has learnt, on the disk ----

ADULTS = {"marigold": "Marigold", "bramble": "Bramble"}


def learn(record: Path, person: str, voice: Numbers) -> None:
    place(record).mkdir(parents=True, exist_ok=True)
    np.save(file(record, person), voice[None])


def whose(shelf: Shelf, voice: Numbers) -> str | None:
    found = shelf.whose([Voice(voice, 3)])
    return found.person if found.sure > 0.5 else None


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


def test_who_it_is_isnt_shown_by_mistake() -> None:
    assert "marigold" not in repr(Whose("marigold", 0.9))
