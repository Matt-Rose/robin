"""Lets him know somebody's face, or forget it. For an adult, at the Mac.

    pixi run interface-faces                            # who is known
    pixi run interface-faces --add marigold FOLDER      # 10 photos of them or more
    pixi run interface-faces --remove marigold

**Ask the person first,** and tell them what it's for, a child too. They can say no.
Tell them as well that a sealed copy of the numbers leaves this Mac each night, if you
keep copies of what he remembers.

The last 30 that are good enough are used, going by the files' names. They stay where
they are, and nothing is copied: only 512 numbers are kept for
each, for their owner's account only. A picture can't be made from them that anybody
would call a photo, but they do say who somebody is, so they only leave this Mac sealed.
Adding somebody again replaces what was there. With children, do it once a year.
"""

import argparse
import os
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from robin.interface import faces_models
from robin.interface.faces import FOLDER, ID, SMALLEST, Numbers, average, place
from robin.interface.faces_models import Face
from robin.interface.fetch import FACES
from robin.interface.unlearn import unlearn

FEWEST, MOST = 10, 30
CLEAR = 1.5 * SMALLEST  # pixels across, for one to learn from
ODD = 0.2  # less like the rest than this: it's probably somebody else

type Look = Callable[[Image.Image], list[Face]]


class Refused(Exception):
    """Its text is for the adult."""


def _file(folder: Path, person: str) -> Path:
    if not ID.fullmatch(person):
        raise Refused("An id has only small letters, figures and hyphens.")
    return place(folder) / f"{person}.npy"


def learn(photos: Iterable[Path], look: Look) -> tuple[Numbers, Counter[str]]:
    """The numbers of the first that are good enough, and why others weren't."""
    good: list[Numbers] = []
    why: Counter[str] = Counter()
    for path in photos:
        if len(good) == MOST:
            break
        try:
            with Image.open(path) as im:
                found = look(ImageOps.exif_transpose(im))
        except OSError, Image.DecompressionBombError:
            why["not a picture that can be read. Export them as JPEG"] += 1
            continue
        if len(found) != 1:
            why["not just one face"] += 1
        elif min(found[0].box.width, found[0].box.height) < CLEAR:
            why["the face is too small"] += 1
        else:
            good.append(found[0].numbers)
    if len(good) < FEWEST:
        raise Refused(_said(why) + f"Only {len(good)} were good: he needs {FEWEST}.")
    each = np.stack(good)
    alike = np.array(
        [average(np.delete(each, i, axis=0)) @ x for i, x in enumerate(each)]
    )
    if odd := int((alike < ODD).sum()):
        why["it looks like somebody else"] += odd
        each = each[alike >= ODD]
    if len(each) < FEWEST:
        raise Refused(_said(why) + "Too many of them don't look like one person.")
    return each, why


def _said(why: Counter[str]) -> str:
    return "".join(f"{n} left out: {x}.\n" for x, n in why.items())


def add(folder: Path, person: str, numbers: Numbers) -> None:
    file = _file(folder, person)
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = file.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(
        os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as f:
        np.save(f, numbers.astype(np.float32), allow_pickle=False)
    new.replace(file)


def remove(folder: Path, person: str) -> None:
    if not unlearn(_file(folder, person).parent.parent, person):
        raise Refused("Nobody with that id is known by their face.")


def main(
    argv: Sequence[str] | None = None,
    folder: Path = FOLDER,
    models: Callable[[], Look] = lambda: faces_models.load(FACES.expanduser()),
) -> None:
    p = argparse.ArgumentParser("interface-faces", description="Whose face he knows.")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--add", nargs=2, metavar=("ID", "FOLDER"))
    which.add_argument("--remove", metavar="ID")
    a = p.parse_args(argv)
    try:
        if a.add:
            person, photos = a.add
            _file(folder, person)
            # The newest first, if their names have a date or a number that goes up.
            here = Path(photos).expanduser().iterdir()
            some = sorted((x for x in here if x.is_file()), reverse=True)
            numbers, why = learn(some, models())
            add(folder, person, numbers)
            print(f"{_said(why)}He knows them from {len(numbers)} photos.")
        elif a.remove:
            remove(folder, a.remove)
            print("He doesn't know their face any more. The photos were never copied.")
            print(
                "His sealed copies have the numbers until the next one is made, at"
                " night, or now with pixi run agent-copy. Backups of this Mac, such as"
                " Time Machine, may still have them."
            )
        else:
            print("\n".join(sorted(x.stem for x in place(folder).glob("*.npy"))))
    except (Refused, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
