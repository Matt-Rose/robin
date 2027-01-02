"""Which way, in words: robin.agent.bearings."""

import re

import pytest

from robin.agent.bearings import LOOKS, NEAREST, voice, way, where
from robin.between import Bearing

ACROSS = 100  # degrees of his picture. A guess, until he has his camera


AHEAD = "ahead of you, which you see if you look ahead, or right behind you, "


@pytest.mark.parametrize(
    ("left", "says"),
    [
        (0, AHEAD + "where you can't look"),
        (180, AHEAD + "where you can't look"),
        (-20, AHEAD + "which you see if you look behind_right"),
        (
            45,
            "ahead of you to the left, which you see if you look left, "
            "or behind you to the left, which you see if you look behind_left",
        ),
        (
            -150,
            "ahead of you to the right, which you see if you look ahead, "
            "or behind you to the right, which you see if you look behind_right",
        ),
        (90, "your left, which you see if you look left"),
        (-80, "your right, which you see if you look right"),
        (-100, "your right, which you see if you look right"),
    ],
)
def test_a_voice_may_be_ahead_or_behind(left: float, says: str) -> None:
    assert voice(left) == says


def test_he_looks_where_they_are_or_knows_that_he_cant() -> None:
    """Wherever somebody stands, one of the looks that he's told of shows them."""
    for left in range(-180, 181):
        says = voice(left)
        shown = [LOOKS[x] for x in LOOKS if re.search(rf"look {x}\b", says)]
        seen = any(abs(left - x) <= ACROSS / 2 for x in shown)
        assert seen or (abs(left) > 160 and "can't look" in says), left


@pytest.mark.parametrize(
    ("left", "says"),
    [
        (0, "ahead of you"),
        (-25, "ahead of you"),
        (40, "ahead of you to the left"),
        (-90, "to your right"),
        (140, "behind you to the left"),
        (-140, "behind you to the right"),
        (180, "behind you"),
        (-170, "behind you"),
        (350, "ahead of you"),
        (270, "to your right"),
    ],
)
def test_a_place_on_his_map_is_on_one_side_of_him(left: float, says: str) -> None:
    assert way(left) == says


def test_his_looks_leave_nothing_out_but_a_strip_at_his_back() -> None:
    def seen(at: float) -> bool:
        return any(abs(at - x) <= ACROSS / 2 for x in LOOKS.values())

    assert all(seen(at) for at in range(-170, 171))


def test_hes_told_of_the_places_near_him() -> None:
    each = [
        Bearing("the kitchen", 0, 0),
        Bearing("the plant", 90, 2.4),
        Bearing("the door", 180, 5.6),
        Bearing("the far end", 0, 9),
    ]
    assert where(each) == [
        "you're at the kitchen",
        "the plant: about 2 m away, to your left",
        "the door: about 6 m away, behind you",
    ]
    assert len(where(each)) == NEAREST
    assert where([]) == []
