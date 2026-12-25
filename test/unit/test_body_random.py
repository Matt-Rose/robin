"""Anything, at any time: random messages, names and faults, two at once more often than
not. test/integration has ten times as many."""

from body_sim import random_runs

from robin.body.wire import SOUND, STILL, VIDEO


def test_nothing_ever_leaves_when_it_should_not() -> None:
    wrong, left = random_runs(range(300))
    assert wrong == []
    # And that isn't because nothing left at all.
    assert left[SOUND] > 10_000
    assert left[VIDEO] > 1000
    assert left[STILL] > 700
