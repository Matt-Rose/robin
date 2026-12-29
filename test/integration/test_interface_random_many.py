"""The random runs of his senses in `check`, thirty times as many, and others."""

import pytest
from interface_senses import random_runs


@pytest.mark.parametrize("part", range(3))
def test_nothing_that_never_should_happen_does(part: int) -> None:
    assert random_runs(range(1000 * (part + 1), 1000 * (part + 2))) == []
