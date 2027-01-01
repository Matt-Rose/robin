"""Saves a small file whole, or not at all. For what the Mac remembers of the bodies."""

from collections.abc import Callable
from pathlib import Path

type Write = Callable[[Path, str], None]


def write_whole(file: Path, text: str) -> None:
    part = file.with_suffix(".part")
    part.write_text(text)
    part.replace(file)
