"""Is the program that's on the disk still the one that was started?

    if on_disk() != STARTED:
        ...  # it was updated meanwhile, and what's loaded here is the old one

The adults' pages run for weeks, and decide by what they have loaded whether his pass is
for him as he is now. What he's told is no part of this: they read that each time.
"""

import hashlib
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def on_disk(package: Path = PACKAGE) -> str:
    """A digest of its own source files: another one if any of them has changed, is new,
    has gone, or can't be read."""
    all_of_them = hashlib.sha256()
    for file in sorted(package.rglob("*.py")):
        try:
            one = hashlib.sha256(file.read_bytes()).hexdigest()
        except OSError:
            one = "can't be read"
        all_of_them.update(f"{file.relative_to(package).as_posix()!a} {one}\n".encode())
    return all_of_them.hexdigest()


STARTED = on_disk()  # as it was when this was loaded, with the rest of it
