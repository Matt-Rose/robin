"""Whatever may happen to him, in any order, with his voice and hearing crashing now and
then. test/integration has thirty times as many."""

from interface_senses import random_runs


def test_nothing_that_never_should_happen_does() -> None:
    assert random_runs(range(100)) == []
