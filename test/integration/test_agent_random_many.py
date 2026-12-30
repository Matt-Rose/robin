"""The random runs of his mind in `check`, twenty times as many, and others."""

import pytest
from agent_random import random_runs


@pytest.mark.parametrize("part", range(3))
def test_nothing_that_never_should_happen_does(part: int) -> None:
    assert random_runs(range(2000 * part + 1000, 2000 * part + 3000)) == []
