"""His two rules against furniture that his lidar can't see, with somebody reckless at
the wheel. See interface_reckless.py. A unit test says more about one kind of thing."""

import pytest
from interface_reckless import tried


@pytest.mark.parametrize("seed", range(1, 9))
def test_he_touches_nothing_whoever_steers_him(seed: int) -> None:
    found = tried(seed, 6)
    assert not found.touches
    assert found.metres > 3  # or he only stood there
