"""A still, made as small as Claude looks at it anyway. Nothing of it is kept.

Claude is charged a token for every 28 x 28 pixels, and shrinks a picture that has too
many of them or a side that's too long. So it's done here, where it costs less to send:
https://platform.claude.com/docs/en/build-with-claude/vision (read on 29 Dec 2026)
"""

import math
from io import BytesIO

from PIL import Image

BLOCK = 28  # pixels
USUAL = 1568, 1568  # the longest side, in pixels, and tokens. Every model takes this
TO_READ = 2576, 4784  # and this only the newer ones. An older one shrinks it itself
QUALITY = 85


def tokens(width: int, height: int) -> int:
    return math.ceil(width / BLOCK) * math.ceil(height / BLOCK)


def fitting(width: int, height: int, most: tuple[int, int]) -> tuple[int, int]:
    """The largest of that shape. Never larger than it was."""
    side, cost = most
    area = math.sqrt(cost * BLOCK**2 / (width * height))
    scale = min(1, side / max(width, height), area)
    while True:
        size = max(1, round(width * scale)), max(1, round(height * scale))
        if tokens(*size) <= cost:
            return size
        scale *= 0.995


def size(jpeg: bytes) -> tuple[int, int] | None:
    """Across and down. None: it can't be read."""
    try:
        with Image.open(BytesIO(jpeg), formats=["JPEG"]) as picture:
            return picture.size
    except OSError:
        return None


def shrink(jpeg: bytes, to_read: bool) -> bytes:
    """Also without whatever the camera wrote beside the picture. An error, if it isn't
    whole."""
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as picture:
        size = fitting(*picture.size, TO_READ if to_read else USUAL)
        small = picture.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    out = BytesIO()
    small.save(out, "JPEG", quality=QUALITY)
    return out.getvalue()
