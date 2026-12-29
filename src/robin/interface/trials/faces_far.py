"""From how far away does he know a face? The same faces, made smaller and smaller.

    pixi run interface-face-far FOLDER --child ID --child ID          # good light
    pixi run interface-face-far FOLDER --child ID --child ID --dim    # like lamplight

FOLDER is as trials/faces.py wants it, private, and only read. Each photo is shrunk
until the face is as wide as his video would show it, put in a picture of the video's
size, and made a JPEG. He learns from 25 whole photos of each person. What's printed has
no names in it. Takes one to a few minutes: `--each` says how many faces of each.

`--dim` is a guess at a small camera in lamplight: soft, moved by a pixel or so, and
grainy. Only his own cameras can say what it's really like.
"""

import argparse
import io
import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from robin.interface import faces_models
from robin.interface.faces import Known, Numbers
from robin.interface.faces_models import Box, Faces, shared
from robin.interface.fetch import FACES
from robin.interface.trials.faces import LEARN, YEAR

WIDTHS = 112, 85, 60, 50, 40, 30, 25, 20  # pixels across the face
VIDEO = 1920, 1080
QUALITY = 80  # of the JPEG. A guess at his cameras' own
AT_ONCE = 3
SOFT, GRAIN, DARK = 0.8, 7.0, 0.5  # pixels, levels of 255, and a share of the light


@dataclass(frozen=True)
class One:
    file: Path
    who: str  # "": a stranger
    day: date
    box: Box  # in the file's own pixels


def ones(folder: Path) -> list[One]:
    out: list[One] = []
    for p in json.loads((folder / "faces.json").read_text()):
        with Image.open(folder / p["file"]) as im:
            k = im.width / p["width"]
        named = any(f.get("name") for f in p["faces"])
        for f in p["faces"]:
            who = f.get("name") or ""
            box = Box(*(f[x] * k for x in ("left", "top", "width", "height")))
            if f["kind"] != "person" or box.width < WIDTHS[0] or (named and not who):
                continue
            day = date.fromisoformat(p["taken"][:10])
            out.append(One(folder / p["file"], who, day, box))
    return out


def dimmed(frame: Image.Image, seed: int) -> Image.Image:
    x = np.asarray(frame.filter(ImageFilter.GaussianBlur(SOFT)), np.float32)
    x = (x + np.roll(x, 1, 1) + np.roll(x, -1, 1)) / 3 * DARK
    x = x + np.random.default_rng(seed).normal(0, GRAIN, x.shape)
    # The camera makes up for most of the dark, and for the grain with it.
    return Image.fromarray(np.clip(x * 0.8 / DARK, 0, 255).astype(np.uint8))


def shrunk(
    picture: Image.Image, box: Box, wide: int, dim: bool
) -> tuple[Image.Image, Box]:
    """In a picture of the video's size, the face `wide` across. And where it is."""
    k = wide / box.width
    size = max(1, round(picture.width * k)), max(1, round(picture.height * k))
    small = picture.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    corner = [
        round(min(max(middle * k - v / 2, 0), max(s - v, 0)))
        for middle, v, s in zip(
            (box.left + box.width / 2, box.top + box.height / 2),
            VIDEO,
            size,
            strict=True,
        )
    ]
    frame = Image.new("RGB", VIDEO, (110, 110, 110))
    frame.paste(small, (-corner[0], -corner[1]))
    if dim:
        frame = dimmed(frame, wide)
    kept = io.BytesIO()
    frame.save(kept, "JPEG", quality=QUALITY)
    kept.seek(0)
    left, top = box.left * k - corner[0], box.top * k - corner[1]
    return Image.open(kept), Box(left, top, box.width * k, box.height * k)


def numbers(find: Faces, picture: Image.Image, box: Box) -> Numbers | None:
    best = max(find(picture), key=lambda f: shared(f.box, box), default=None)
    if best is None or shared(best.box, box) < faces_models.SAME:
        return None
    return best.numbers


def main(argv: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser("interface-face-far", description="How far away?")
    p.add_argument("folder", type=Path)
    p.add_argument("--child", action="append", default=[], metavar="ID")
    p.add_argument("--each", type=int, default=40)
    p.add_argument("--dim", action="store_true")
    a = p.parse_args(argv)
    children: list[str] = a.child
    dim: bool = a.dim
    find = faces_models.load(FACES.expanduser())
    every = ones(a.folder.expanduser())
    last, pick = max(o.day for o in every), np.random.default_rng(1)

    def whole(o: One) -> Numbers | None:
        with Image.open(o.file) as im:
            return numbers(find, im, o.box)

    def each(o: One) -> list[Numbers | None]:
        with Image.open(o.file) as im:
            sizes = [numbers(find, *shrunk(im, o.box, w, dim)) for w in WIDTHS]
            return [numbers(find, im, o.box), *sizes]

    known: dict[str, Numbers] = {}
    asked: list[One] = []
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for who in sorted({o.who for o in every} - {""}):
            years = 2 if who in children else 6
            begin = last - years * YEAR
            # One of each day.
            by_day = {o.day: o for o in every if o.who == who and o.day > begin}
            days = sorted(by_day)
            pick.shuffle(days)
            learn = min(LEARN, len(days) // 2)
            got = pool.map(whole, [by_day[d] for d in days[:learn]])
            known[who] = np.stack([x for x in got if x is not None])
            asked += [by_day[d] for d in days[learn : learn + a.each]]
        strangers = [o for o in every if not o.who]
        order = pick.permutation(len(strangers))[: 4 * a.each]
        asked += [strangers[i] for i in order]
        said = list(pool.map(each, asked))
    knows = Known(known)
    print("  wide   found   named, of all   right   worst known   strangers named")
    for i, wide in enumerate(["whole", *WIDTHS]):
        ours = [(o.who, s[i]) for o, s in zip(asked, said, strict=True) if o.who]
        others = [s[i] for o, s in zip(asked, said, strict=True) if not o.who]
        told = [(w, x is not None and knows.whose(x).person) for w, x in ours]
        named = [(w, x) for w, x in told if x]
        right = sum(w == x for w, x in named)
        worst = min(
            sum(w == x == who for w, x in told) / max(sum(w == who for w, _ in told), 1)
            for who in known
        )
        wrong = sum(x is not None and knows.whose(x).person is not None for x in others)
        found = sum(x is not None for _, x in ours)
        print(
            f"{wide:>6}  {found / len(ours):6.0%}  {len(named) / len(ours):14.0%}"
            f"  {right / max(len(named), 1):6.1%}  {worst:12.0%}"
            f"  {wrong:10} of {len(others)}"
        )
    ours = sum(bool(o.who) for o in asked)
    print(f"Asked about {ours} faces, and {len(asked) - ours} strangers.")


if __name__ == "__main__":
    main()
