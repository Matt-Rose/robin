"""The same random messages and faults as in `check`, ten times as many, and others."""

import pytest
from body_sim import random_runs


@pytest.mark.parametrize("part", range(3))
def test_nothing_ever_leaves_when_it_should_not(part: int) -> None:
    wrong, _ = random_runs(range(1000 * (part + 1), 1000 * (part + 2)))
    assert wrong == []
