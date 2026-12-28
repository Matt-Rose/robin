"""Is he good enough at knowing a face? Tried on photos that somebody has already named.

    pixi run interface-face-trial FOLDER --child ID --child ID

FOLDER is private, and nothing in it is copied. Its `faces.json` is a list of pictures:

    {"file": "photos/a/1.jpg", "taken": "2026-05-04T15:30:00", "width": 2048,
     "height": 1536, "faces": [{"left": 1, "top": 2, "width": 90, "height": 90,
     "kind": "person", "name": "marigold"}]}

`width` and `height` are of the picture that the boxes were measured on. A face with no
name, in a picture with nobody who has one, is a stranger. What's printed has no
names in it, and only the figures for everybody together may go into this repository.

He learns from 25 photos of each, of different days, and is asked about other days, ten
times over with other photos. Each face's numbers are kept in `numbers.npz` in FOLDER,
so that a second run takes seconds. Delete it with the photos.
"""

import argparse
import json
import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from robin.interface import faces_models
from robin.interface.faces import SMALLEST, Known, Numbers
from robin.interface.faces_models import Box, shared
from robin.interface.fetch import FACES

LEARN, DRAWS = 25, 10
YEAR = timedelta(days=365)
CLEAR = 60  # pixels across, for one to learn from
CACHE = "numbers.npz"
RIGHT, NAMED, TAKEN, STRANGERS = 0.99, 0.7, 0.001, 0.01  # the bar, in order 56


@dataclass(frozen=True)
class Seen:
    who: str  # "": nobody has named them
    day: date
    size: float
    numbers: Numbers
    stranger: bool


@dataclass
class Tally:
    asked: int = 0
    named: int = 0
    right: int = 0
    as_adult: int = 0  # a child who was taken for one

    def line(self) -> str:
        named = self.named / max(self.asked, 1)
        right = self.right / max(self.named, 1)
        return f"asked {self.asked:5}, named {named:6.1%}, right {right:7.2%}"


def _look(folder: Path) -> tuple[list[tuple[int, int]], Numbers, int]:
    """Which face of which picture, its numbers, and how many he didn't find."""
    find = faces_models.load(FACES.expanduser())
    which: list[tuple[int, int]] = []
    numbers: list[Numbers] = []
    missed = 0
    for n, picture in enumerate(json.loads((folder / "faces.json").read_text())):
        with Image.open(folder / picture["file"]) as im:
            found = find(im)
            k = im.width / picture["width"]
        for i, box in _boxes(picture, k):
            best = max(found, key=lambda f: shared(f.box, box), default=None)
            if best is None or shared(best.box, box) < faces_models.SAME:
                missed += 1
                continue
            which.append((n, i))
            numbers.append(best.numbers)
    return which, np.stack(numbers), missed


def _boxes(picture: dict[str, Any], k: float) -> Iterator[tuple[int, Box]]:
    for i, f in enumerate(picture["faces"]):
        box = Box(*(f[x] * k for x in ("left", "top", "width", "height")))
        if f["kind"] == "person" and box.width >= SMALLEST:
            yield i, box


def read(folder: Path) -> tuple[list[Seen], int]:
    cache = folder / CACHE
    if not cache.exists():
        which, numbers, missed = _look(folder)
        with os.fdopen(os.open(cache, os.O_WRONLY | os.O_CREAT, 0o600), "wb") as f:
            np.savez(f, which=np.array(which), numbers=numbers, missed=missed)
    kept = np.load(cache, allow_pickle=False)
    pictures = json.loads((folder / "faces.json").read_text())
    out: list[Seen] = []
    for (n, i), x in zip(kept["which"], kept["numbers"], strict=True):
        p = pictures[n]
        f = p["faces"][i]
        alone = not any(y.get("name") for y in p["faces"])
        day = date.fromisoformat(p["taken"][:10])
        out.append(Seen(f.get("name") or "", day, f["width"], x, alone))
    return out, int(kept["missed"])


def draw(
    seen: Sequence[Seen],
    people: Sequence[str],
    end: date,
    years: dict[str, int],
    seed: int,
) -> tuple[Known, set[str], set[date]]:
    """Learns from photos of different days before `end`. Who that was, and the days."""
    pick = np.random.default_rng(seed)
    known: dict[str, Numbers] = {}
    used: set[date] = set()
    for who in people:
        begin = end - years[who] * YEAR
        good = [s for s in seen if s.who == who and begin < s.day <= end]
        by_day = {s.day: s for s in good if s.size >= CLEAR}
        days = sorted(by_day)
        some = pick.permutation(len(days))[: min(LEARN, len(days) // 2)]
        if not some.size:
            continue  # there are none of them from then
        used |= {days[i] for i in some}
        known[who] = np.stack([by_day[days[i]].numbers for i in some])
    return Known(known), {*known}, used


def ask(known: Known, faces: Sequence[Seen], tally: Tally, adults: set[str]) -> None:
    for s in faces:
        said = known.whose(s.numbers).person
        tally.asked += 1
        tally.named += said is not None
        tally.right += said == s.who
        tally.as_adult += s.who not in adults and said in adults


def main(argv: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser("interface-face-trial", description="Knowing a face.")
    p.add_argument("folder", type=Path)
    p.add_argument("--child", action="append", default=[], metavar="ID")
    a = p.parse_args(argv)
    children: list[str] = a.child
    seen, missed = read(a.folder.expanduser())
    names = [s.who for s in seen]
    people = sorted({x for x in names if x and names.count(x) >= 100})
    adults = {x for x in people if x not in children}
    # Children change, so he learns from their last year, and is asked about two.
    learn = {x: 6 if x in adults else 1 for x in people}
    asked = {x: 6 if x in adults else 2 for x in people}
    last = max(s.day for s in seen)
    each = {x: Tally() for x in people}
    strangers = [s for s in seen if s.stranger]
    wrong = Tally()
    for seed in range(DRAWS):
        known, _, used = draw(seen, people, last, learn, seed)
        for who, t in each.items():
            begin = last - asked[who] * YEAR
            some = [s for s in seen if s.who == who and s.day > begin]
            ask(known, [s for s in some if s.day not in used], t, adults)
        ask(known, strangers, wrong, adults)
    print(f"{len(seen)} faces, and {missed} more that he didn't find.")
    print(f"Somebody of {len(people)}, {DRAWS} draws together:")
    for i, t in enumerate(each.values(), 1):
        print(f"  {i}: {t.line()}")
    small = [t for w, t in each.items() if w in children]
    as_adult, of = sum(t.as_adult for t in small), sum(t.asked for t in small)
    print(f"  a child taken for an adult: {as_adult} of {of}")
    share = wrong.named / max(wrong.asked, 1)
    print(f"  a stranger given a name: {share:.2%} of {len(strangers)}")
    print("Children, learnt from one year's photos, and seen later:")
    for gap in range(4):
        t = Tally()
        for back in range(3):
            end = last - (gap + 1 + back) * YEAR
            for seed in range(3):
                known, learnt, used = draw(seen, people, end, learn, seed)
                after = end + gap * YEAR
                some = [s for s in seen if s.who in learnt - adults]
                some = [s for s in some if s.day not in used]
                ask(
                    known, [s for s in some if after < s.day <= after + YEAR], t, adults
                )
        print(f"  {gap} to {gap + 1} years: {t.line()}, as an adult {t.as_adult}")
    good = (
        all(t.right >= RIGHT * t.named for t in each.values())
        and all(t.named >= NAMED * t.asked for t in each.values())
        and as_adult <= TAKEN * of
        and share < STRANGERS
    )
    print("He's good enough, on photos." if good else "He isn't good enough.")


if __name__ == "__main__":
    main()
