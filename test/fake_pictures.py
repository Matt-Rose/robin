"""What his pretend cameras see, as real JPEGs that whatever shrinks them can open.

A grey ground. In the middle a red square for the right eye, and a blue disc for the
left. Along the bottom 16 blocks, light or dark, which count the pictures in binary, the
first block the highest. So a test can tell the eyes apart, a covered one from an open
one, and one picture from the next: `look(jpeg)`, also after it was made smaller.

Only the strip with the count is made anew each time. 30 whole pictures a second of his
left eye's largest size would take more than a processor's core.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import cv2
import numpy as np

from robin.body.v4l2 import Size

BLOCKS = 16
GREY, DARK, LIGHT = 128, 20, 235
COLOURS = {"red": (40, 40, 210), "blue": (200, 60, 20)}  # blue, green, red
_BLOCK = 16  # pixels: JPEG's own, with its colours at half the detail


@dataclass(frozen=True)
class Look:
    middle: str  # "red", "blue", "grey" or "black"
    count: int  # 0 if it's black


def picture(size: Size, middle: str, count: int) -> bytes:
    """`middle`: one of COLOURS, or anything else for a plain ground."""
    wide, high = size
    top = _top(size, middle)
    strip = np.empty((high - _cut(high), wide, 3), np.uint8)
    for i in range(BLOCKS):
        lit = count >> (BLOCKS - 1 - i) & 1
        strip[:, i * wide // BLOCKS : (i + 1) * wide // BLOCKS] = LIGHT if lit else DARK
    # The top has a multiple of 8 rows, so the next marker is the last of the 8.
    return top + b"\xff\xd7" + _scan(_jpeg(strip))


@lru_cache(maxsize=4)
def black(size: Size) -> bytes:
    return _jpeg(np.zeros((size[1], size[0], 3), np.uint8))


def look(jpeg: bytes) -> Look:
    """What's in it, by its colours and nothing else. An error if it can't be opened."""
    seen: Any = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if seen is None:
        raise ValueError("no picture")
    high, wide = seen.shape[:2]

    def about(x: float, y: float) -> Any:
        r, column, row = max(1, high // 100), int(x * wide), int(y * high)
        return seen[row - r : row + r, column - r : column + r].mean(axis=(0, 1))

    blue, green, red = about(0.5, 0.5)
    if max(blue, green, red) < 40:
        return Look("black", 0)
    colour = "red" if red > blue + 60 else "blue" if blue > red + 60 else "grey"
    count = 0
    for i in range(BLOCKS):
        count = count << 1 | int(about((i + 0.5) / BLOCKS, 0.98).mean() > 128)
    return Look(colour, count)


def _cut(high: int) -> int:
    """Where the strip begins: 64 to 191 pixels from the bottom."""
    whole = 8 * _BLOCK
    return (high - 64) // whole * whole


@lru_cache(maxsize=8)
def _top(size: Size, middle: str) -> bytes:
    """All above the strip, without its end, and with the whole picture's height."""
    wide, high = size
    ground = np.full((_cut(high), wide, 3), GREY, np.uint8)
    at, r = (wide // 2, high // 2), high // 5
    if middle == "blue":
        cv2.circle(ground, at, r, COLOURS[middle], -1)
    elif middle == "red":
        corners = (at[0] - r, at[1] - r), (at[0] + r, at[1] + r)
        cv2.rectangle(ground, *corners, COLOURS[middle], -1)
    made = bytearray(_jpeg(ground))
    frame = made.index(b"\xff\xc0")
    made[frame + 5 : frame + 7] = high.to_bytes(2)
    return bytes(made[:-2])


def _jpeg(pixels: Any) -> bytes:
    rows = -(-pixels.shape[1] // _BLOCK)  # a marker after each row of blocks
    how = [cv2.IMWRITE_JPEG_QUALITY, 80, cv2.IMWRITE_JPEG_RST_INTERVAL, rows]
    good, made = cv2.imencode(".jpg", pixels, how)
    assert good
    return made.tobytes()


def _scan(jpeg: bytes) -> bytes:
    """The picture itself, with its end, and without what's written before it."""
    start = jpeg.index(b"\xff\xda")
    return jpeg[start + 2 + int.from_bytes(jpeg[start + 2 : start + 4]) :]
