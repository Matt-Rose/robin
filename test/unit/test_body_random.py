"""Anything, at any time: random messages, names and faults, two at once more often than
not. test/integration has ten times as many."""

from drive_sim import random_drives
from random_sim import random_runs

from robin.body.wire import SOUND, STILL, VIDEO


def test_nothing_ever_leaves_when_it_should_not() -> None:
    wrong, left = random_runs(range(300))
    assert wrong == []
    # And that isn't because nothing left at all.
    assert left[SOUND] > 10_000
    assert left[VIDEO] > 1000
    assert left[STILL] > 700


def test_he_never_moves_without_a_fresh_request_and_lit_eyes() -> None:
    wrong, went = random_drives(range(150))
    assert wrong == []
    assert went > 20_000  # mm. And that isn't because he never moved
