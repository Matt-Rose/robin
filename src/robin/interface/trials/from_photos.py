"""Photos of somebody, from an Apple Photos library where they're already tagged.

    pixi run interface-from-photos LIBRARY OUT --person "Marigold Snail=marigold"
        --alone --since 2026 --most 60  # to learn a face from: `interface-faces --add`
        --strangers 600                 # with everybody's: `interface-face-trial`

It makes OUT, which mustn't be there yet, with `faces.json` as trials/faces.py wants it
and `photos/marigold/2026-05-04-123.jpg`. **It only reads the library,** from a copy of
its database, and never asks the Photos program for anything, so it works over SSH. The
copies have no place, date or camera in them. Delete OUT when nobody needs it: making it
again takes minutes.

What was learnt the hard way:
- Most of the tags are Photos' own guesses. They aren't the truth.
- If a library keeps its originals in iCloud, there's only a small copy of each here.
- Where a face is, is said of the upright picture, from the bottom left.
- What's new is in the database's log (`-wal`), so that has to be copied too.
"""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SWIFT = Path(__file__).parents[4] / "interface/photo.swift"
APPLES = datetime(2001, 1, 1, tzinfo=UTC)  # its dates are seconds since then
LONGEST = 2048  # pixels
SMALLEST = 60  # across a face that somebody was chosen for
AT_ONCE = 3
PICTURES = {".jpeg", ".jpg", ".heic", ".heif", ".png", ".tif", ".tiff", ".dng"}
PHOTOS = """
SELECT a.Z_PK, a.ZUUID, a.ZWIDTH, a.ZHEIGHT, a.ZADJUSTMENTSSTATE, a.ZDATECREATED,
       coalesce(x.ZTIMEZONEOFFSET, 0), coalesce(x.ZORIGINALSTABLEHASH, a.ZUUID)
FROM ZASSET a LEFT JOIN ZADDITIONALASSETATTRIBUTES x ON x.ZASSET = a.Z_PK
WHERE a.ZKIND = 0 AND a.ZHIDDEN = 0 AND a.ZTRASHEDSTATE = 0 AND a.ZVISIBILITYSTATE = 0
  AND NOT coalesce(a.ZISDETECTEDSCREENSHOT, 0) AND a.ZDATECREATED IS NOT NULL
ORDER BY a.ZDATECREATED, a.Z_PK
"""
TAGS = """
SELECT f.ZASSETFORFACE, f.ZCENTERX, f.ZCENTERY, f.ZSIZE, f.ZDETECTIONTYPE,
       p.ZFULLNAME, p.ZDISPLAYNAME
FROM ZDETECTEDFACE f LEFT JOIN ZPERSON p ON p.Z_PK = f.ZPERSONFORFACE
WHERE f.ZASSETFORFACE IS NOT NULL AND f.ZSIZE > 0
"""


class Bad(Exception):
    """Its text is for whoever started it."""


@dataclass(frozen=True)
class Tag:
    who: str | None = field(repr=False)  # an id, or None: nobody that was asked for
    x: float  # of the middle, from 0 to 1
    y: float
    size: float  # beside the picture's longest side
    human: bool


@dataclass(frozen=True)
class Photo:
    number: int
    uuid: str
    shape: float  # width / height
    edited: bool
    taken: datetime
    same: str  # two copies of one picture have the same
    tags: Sequence[Tag]


def read(database: Path, people: Mapping[str, str]) -> list[Photo]:
    """Every photo with a face in it. `people`: a name in Photos, and their id."""
    tags: defaultdict[int, list[Tag]] = defaultdict(list)
    found: set[str] = set()
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as db:
        for photo, x, y, size, kind, full, short in db.execute(TAGS):
            name = next((n for n in (full, short) if n in people), None)
            if name:
                found.add(name)
            who = people[name] if name else None
            tags[photo].append(Tag(who, x, y, size, kind == 1))
        if missing := people.keys() - found:
            raise Bad(f"{len(missing)} of those names have no face in this library.")
        return [
            Photo(
                number,
                uuid,
                wide / high if wide and high else 0,
                bool(edited),
                (APPLES + timedelta(seconds=when + zone)).replace(tzinfo=None),
                same,
                tags[number],
            )
            for number, uuid, wide, high, edited, when, zone, same in db.execute(PHOTOS)
            if number in tags
        ]


def spread(
    photos: Iterable[Photo], most: int, good: Callable[[Photo], float]
) -> list[Photo]:
    """One of each day, the one that's best, and as many from each year as from any."""
    days: dict[Any, Photo] = {}
    for p in photos:
        day = p.taken.date()
        if day not in days or good(p) > good(days[day]):
            days[day] = p
    years: defaultdict[int, list[Photo]] = defaultdict(list)
    for day in sorted(days):
        years[day.year].append(days[day])
    out: list[Photo] = []
    # The years with the fewest first, so that what they leave goes to the others.
    for i, each in enumerate(sorted(years.values(), key=len)):
        n = min(len(each), (most - len(out)) // (len(years) - i))
        out += [each[k * len(each) // n] for k in range(n)]
    return sorted(out, key=lambda p: (p.taken, p.number))


def choose(
    photos: Sequence[Photo], who: str, most: int, alone: bool, since: int
) -> list[Photo]:
    def size(p: Photo) -> float:
        return next(t.size for t in p.tags if t.who == who)

    some: dict[str, Photo] = {}
    for p in photos:
        humans = [t for t in p.tags if t.human]
        fits = [t for t in humans if t.who == who and t.size * LONGEST >= SMALLEST]
        if len(fits) == 1 and p.taken.year >= since and (not alone or len(humans) == 1):
            some.setdefault(p.same, p)
    return spread(some.values(), most, size)


def strangers(photos: Sequence[Photo], most: int) -> list[Photo]:
    """Nobody that was asked for is tagged in these. They may be there all the same,
    and Photos not have noticed."""

    def size(p: Photo) -> float:
        return max(t.size for t in p.tags if t.human)

    some: dict[str, Photo] = {}
    for p in photos:
        big = any(t.human and t.size * LONGEST >= SMALLEST for t in p.tags)
        if big and all(t.who is None for t in p.tags):
            some.setdefault(p.same, p)
    return spread(some.values(), most, size)


def boxes(photo: Photo, wide: int, high: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in photo.tags:
        side = t.size * max(wide, high)
        left, top = t.x * wide - side / 2, (1 - t.y) * high - side / 2
        box = {"left": left, "top": top, "width": side, "height": side}
        what = {"kind": "person" if t.human else "other", "name": t.who}
        out.append({k: round(v) for k, v in box.items()} | what)
    return out


def files(library: Path) -> dict[str, list[tuple[bool, Path]]]:
    """Every picture that's here, by the photo that it's of. True: as it was taken."""
    out: defaultdict[str, list[tuple[bool, Path]]] = defaultdict(list)
    small = library / "resources/derivatives"
    for top in (
        library / "originals",
        small,
        small / "masters",
        library / "resources/renders",
    ):
        for folder in top.glob("?"):
            for file in folder.iterdir():
                if file.suffix.lower() in PICTURES:
                    out[file.name[:36]].append((top.name == "originals", file))
    return out


type Make = Callable[[Sequence[str]], list[str]]  # photo.swift's lines in, and out


def maker(folder: Path) -> Make:
    tool = folder / "photo"
    subprocess.run(["swiftc", "-O", str(SWIFT), "-o", str(tool)], check=True)

    def run(lines: Sequence[str]) -> list[str]:
        said = subprocess.run(
            [str(tool)],
            input="\n".join(lines),
            capture_output=True,
            text=True,
            check=True,
        )
        return said.stdout.splitlines()

    def make(lines: Sequence[str]) -> list[str]:
        with ThreadPoolExecutor(AT_ONCE) as pool:
            parts = pool.map(run, [lines[i::AT_ONCE] for i in range(AT_ONCE)])
            return [x for part in parts for x in part]

    return make


def export(
    chosen: Mapping[str, Sequence[Photo]],
    here: Mapping[str, Sequence[tuple[bool, Path]]],
    out: Path,
    make: Make,
) -> dict[str, int]:
    """How many there are in each folder. A photo is only ever in one."""
    lines: list[str] = []
    of: dict[str, tuple[str, Photo]] = {}
    (out / "photos").mkdir(mode=0o700)
    for folder, photos in chosen.items():
        (out / "photos" / folder).mkdir(mode=0o700)
        for p in photos:
            name = f"photos/{folder}/{p.taken:%Y-%m-%d}-{p.number}.jpg"
            # What was edited may have been cropped, so the first version won't do.
            some = [
                str(f) for first, f in here.get(p.uuid, ()) if not (first and p.edited)
            ]
            if some and p.number not in {x.number for _, x in of.values()}:
                of[str(out / name)] = name, p
                lines.append(
                    "\t".join([str(out / name), str(LONGEST), f"{p.shape}", *some])
                )
    listed: list[dict[str, Any]] = []
    count = dict.fromkeys(chosen, 0)
    for line in make(lines):
        where, wide, high = line.split("\t")
        if not where:
            continue
        name, p = of[where]
        os.chmod(where, 0o600)
        count[Path(name).parent.name] += 1
        size = {"width": int(wide), "height": int(high)}
        faces = boxes(p, int(wide), int(high))
        listed.append(
            {"file": name, "taken": p.taken.isoformat(), **size, "faces": faces}
        )
    listed.sort(key=lambda x: x["file"])
    with os.fdopen(
        os.open(out / "faces.json", os.O_WRONLY | os.O_CREAT, 0o600), "w"
    ) as f:
        json.dump(listed, f, indent=1)
    return count


def main(
    argv: Sequence[str] | None = None, making: Callable[[Path], Make] = maker
) -> None:
    p = argparse.ArgumentParser(
        "interface-from-photos", description="Photos of somebody."
    )
    p.add_argument("library", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--person", action="append", required=True, metavar="NAME=ID")
    p.add_argument("--most", type=int, default=600, help="of each")
    p.add_argument("--alone", action="store_true", help="with nobody else in it")
    p.add_argument("--since", type=int, default=0, metavar="YEAR")
    p.add_argument("--strangers", type=int, default=0, metavar="N")
    a = p.parse_args(argv)
    library, out = a.library.expanduser(), a.out.expanduser()
    people = dict(x.rsplit("=", 1) for x in a.person if "=" in x)
    try:
        if len(people) != len(a.person) or "strangers" in people.values():
            raise Bad('Say who as "their name in Photos=their id".')
        if out.exists():
            raise Bad(f"{out} is there already. Delete it first, or name another.")
        with tempfile.TemporaryDirectory() as folder:
            for end in ("", "-wal", "-shm"):
                file = library / f"database/Photos.sqlite{end}"
                if file.exists() or not end:
                    shutil.copy(file, folder)
            photos = read(Path(folder) / "Photos.sqlite", people)
            chosen = {
                who: choose(photos, who, a.most, a.alone, a.since)
                for who in people.values()
            }
            if a.strangers:
                chosen["strangers"] = strangers(photos, a.strangers)
            out.mkdir(mode=0o700, parents=True)
            count = export(chosen, files(library), out, making(Path(folder)))
    except (Bad, OSError, sqlite3.Error, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
    for who, n in count.items():
        print(f"{who}: {n}")


if __name__ == "__main__":
    main()
