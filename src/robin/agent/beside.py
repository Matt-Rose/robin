"""The numbers that he knows voices and faces by. They're files beside his record, and
they go into the copies outside this Mac with it: elsewhere.py and copies.py.

    found = beside.found(folder)     # all that there are now
    found.files, found.unreadable

What's in them, and whom they're of, is nothing to the mind. The folder that each is in
says which model made it, because to another one they'd mean something else. Sounds and
photos are never among them: only files of numbers are looked at, and only in FOLDERS.
"""

import os
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

import numpy as np

# As the interface has them: test_joined.py holds the two to each other.
FOLDERS = ("voices", "faces/known", "visitors")
_NAME = re.compile(
    rf"(?:{'|'.join(FOLDERS)})/[A-Za-z0-9][\w.-]*/[a-z0-9][a-z0-9-]*\.npy", re.ASCII
)


@dataclass(frozen=True)
class Found:
    files: Mapping[str, bytes] = field(default_factory=dict[str, bytes], repr=False)
    unreadable: Collection[str] = ()  # or damaged. It may be a whole folder

    def gone(self, copied: Collection[str]) -> set[str]:
        """Which of those somebody has taken away. What only can't be read isn't."""
        here = {*self.files, *self.unreadable}
        return {
            x
            for x in copied
            if x not in here and not any(x.startswith(f"{y}/") for y in self.unreadable)
        }


def found(folder: Path) -> Found:
    """A file that's still being written has another sort of name."""
    files: dict[str, bytes] = {}
    unreadable: list[str] = []
    for place in FOLDERS:
        for model in _in(folder / place, unreadable, place):
            for file in _in(model, unreadable, f"{place}/{model.name}"):
                name = f"{place}/{model.name}/{file.name}"
                if not is_one(name):
                    continue
                try:
                    data = file.read_bytes()
                except FileNotFoundError:  # somebody has just been forgotten
                    continue
                except OSError:
                    unreadable.append(name)
                    continue
                if _whole(data):
                    files[name] = data
                else:
                    unreadable.append(name)
    return Found(files, unreadable)


def _in(folder: Path, unreadable: list[str], name: str) -> Sequence[Path]:
    try:
        return sorted(folder.iterdir())
    except FileNotFoundError, NotADirectoryError:
        return []
    except OSError:
        unreadable.append(name)
        return []


def _whole(data: bytes) -> bool:
    try:
        return bool(np.isfinite(np.load(BytesIO(data), allow_pickle=False)).all())
    except Exception:  # one wrong byte can make it raise nearly anything
        return False


def is_one(name: str) -> bool:
    """One from a copy may only be written where such a file belongs."""
    return _NAME.fullmatch(name) is not None


def put(folder: Path, files: Mapping[str, bytes]) -> None:
    """For their owner only, before anything is in them."""
    for name, data in files.items():
        if not is_one(name):
            continue
        file = folder / name
        for above in reversed(file.relative_to(folder).parents[:-1]):
            (folder / above).mkdir(mode=0o700, exist_ok=True)
        file.touch(mode=0o600)
        file.write_bytes(data)


def move(folder: Path, to: Path) -> None:
    """All of it, in one step for each of the folders."""
    for place in FOLDERS:
        if (folder / place).exists():
            (to / place).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            (folder / place).replace(to / place)


def any_in(folder: Path) -> bool:
    return any((folder / place).exists() for place in FOLDERS)


def stuck(folder: Path) -> str | None:
    """One of them that couldn't be moved. Better to know it before anything is."""
    for place in FOLDERS:
        if (folder / place).exists() and not os.access(folder / place, os.W_OK):
            return place
    return None
