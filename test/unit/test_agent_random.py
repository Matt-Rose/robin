"""Whatever people say, and whatever goes wrong meanwhile: whoever may be in trouble
hears where to find help, and nobody else does. test/integration has far more."""

from agent_random import random_runs


def test_nothing_that_never_should_happen_does() -> None:
    assert random_runs(range(300)) == []
