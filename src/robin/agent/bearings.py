"""Which way, in words: where a voice came from, where he looks, and where the places on
his map are. Claude never gets a number for any of it but metres.

    voice(70)        # "your left", and which look shows that, for whoever has spoken
    way(150)         # "behind you to the left", for what the map knows
    LOOKS["left"]    # how far he turns his head for that

Left and right are his own, and degrees count from straight ahead, left positive.
Design: order 83.
"""

import math
from collections.abc import Mapping, Sequence

from robin.between import Bearing

# What he may ask of his head, by name. His picture is about 100 degrees across (a
# guess, until he has his camera), so the three in front overlap, and with the two
# behind only a strip at his back is missing.
LOOKS: Mapping[str, float] = {
    "ahead": 0,
    "left": 80,
    "right": -80,
    "behind_left": 120,
    "behind_right": -120,
}
SEES = 42  # degrees to each side of where he looks, that are surely in the picture
AHEAD, BESIDE = 25, 65  # degrees: up to here it's ahead, and from here it's beside him
NEAREST = 3  # places that he's told of


def _side(left: float) -> str:
    return "left" if left > 0 else "right"


def voice(left: float) -> str:
    """His microphones can't tell ahead from behind, so nor does this. It says which of
    his looks would show whoever spoke, because he can't work that out from words."""
    ahead = left if abs(left) <= 90 else math.copysign(180, left) - left
    if abs(ahead) >= BESIDE:
        return f"your {_side(ahead)}, {_shown(ahead)}"
    behind = math.copysign(180, ahead) - ahead
    if abs(ahead) <= AHEAD:
        return f"ahead of you, {_shown(ahead)}, or right behind you, {_shown(behind)}"
    side = _side(ahead)
    return (
        f"ahead of you to the {side}, {_shown(ahead)}, "
        f"or behind you to the {side}, {_shown(behind)}"
    )


def _shown(left: float) -> str:
    look = min(LOOKS, key=lambda x: abs(LOOKS[x] - left))
    if abs(LOOKS[look] - left) > SEES:
        return "where you can't look"
    return f"which you see if you look {look}"


def way(left: float) -> str:
    left = (left + 180) % 360 - 180
    if abs(left) <= AHEAD:
        return "ahead of you"
    if abs(left) >= 180 - AHEAD:
        return "behind you"
    if abs(left) < BESIDE:
        return f"ahead of you to the {_side(left)}"
    if abs(left) > 180 - BESIDE:
        return f"behind you to the {_side(left)}"
    return f"to your {_side(left)}"


def where(places: Sequence[Bearing]) -> Sequence[str]:
    """Nearest first, as they come. Nothing, if he doesn't know where he is."""
    return [
        f"you're at {b.place}"
        if b.metres < 1
        else f"{b.place}: about {round(b.metres)} m away, {way(b.left)}"
        for b in places[:NEAREST]
    ]
