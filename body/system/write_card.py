"""Writes an image to a card and reads it back. `card.py` runs this as the Mac's
administrator, so it does nothing else, and asks nothing.

    python -I write_card.py IMAGE DEVICE

It holds the card open from the first byte written to the last one compared. As soon as
a card is let go, macOS mounts it and may write files of its own to it.
"""

import os
import sys
from pathlib import Path
from typing import BinaryIO

BLOCK = 4 << 20
DIFFERENT = 3  # what it ends with when the card doesn't hold what was written


def put(image: BinaryIO, card: int) -> None:
    os.lseek(card, 0, os.SEEK_SET)
    while data := memoryview(image.read(BLOCK)):
        while data:
            data = data[os.write(card, data) :]
    os.fsync(card)


def same(image: BinaryIO, card: int) -> bool:
    image.seek(0)
    os.lseek(card, 0, os.SEEK_SET)
    while data := image.read(BLOCK):
        there = b""
        while len(there) < len(data):
            more = os.read(card, len(data) - len(there))
            if not more:
                return False
            there += more
        if there != data:
            return False
    return True


def main(image: Path, device: str) -> int:
    card = os.open(device, os.O_RDWR)
    try:
        with image.open("rb") as f:
            print("Writing.", flush=True)
            put(f, card)
            print("Reading it back.", flush=True)
            return 0 if same(f, card) else DIFFERENT
    finally:
        os.close(card)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
