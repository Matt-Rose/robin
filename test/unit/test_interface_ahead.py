"""What a voice sounds like, worked out before anybody asks."""

import threading

import numpy as np
import pytest

from robin.interface.ahead import Ahead
from robin.interface.learnt import Numbers


def test_nothing_is_worked_out_twice() -> None:
    made: list[int] = []

    def make(x: int) -> Numbers:
        made.append(x)
        return np.full(1, x, np.float32)

    ahead = Ahead[str, int](make)
    ahead.begin({"a": 1})
    ahead.begin({"a": 1, "b": 2})
    assert [float(ahead.numbers(x)[0]) for x in "ab"] == [1, 2] and made == [1, 2]


def test_what_isnt_wanted_any_more_is_dropped() -> None:
    """They went on, and the end of it is another one now."""
    may, made = threading.Event(), list[int]()

    def make(x: int) -> Numbers:
        may.wait(5)
        made.append(x)
        return np.zeros(1, np.float32)

    ahead = Ahead[int, int](make)
    for i in range(5):  # the first is being made, and the others wait
        ahead.begin({i: i})
    may.set()
    ahead.numbers(4)
    assert made in ([0, 4], [4])


def test_if_it_fails_whoever_asks_is_told() -> None:
    def make(_: int) -> Numbers:
        raise ValueError("no such voice")

    ahead = Ahead[int, int](make)
    ahead.begin({1: 1})
    with pytest.raises(ValueError, match="no such voice"):
        ahead.numbers(1)
