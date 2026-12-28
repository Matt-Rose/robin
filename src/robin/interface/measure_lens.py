"""Measures the lens of one of his eyes, with a printed chart. For an adult, at the Mac.

    pixi run interface-lens --chart chart.pdf   # print it, and glue it to stiff card
    pixi run interface-lens right               # measure that eye. Once for each camera
    pixi run interface-lens left --compare      # measure again, and say how they differ
    pixi run interface-lens right --head        # is his head as it was drawn?

It takes the Mac's place, so nothing else may be answering him meanwhile. He has to be
awake: say "Hello Robin". He falls asleep after a minute in which nobody speaks, so talk
to him, or say his name again. Nothing that he sees is written down but the lens itself.
What to do, in ten minutes: interface/README.md, "Where a camera looks".
"""

import argparse
import asyncio
import json
import os
import sys
import tomllib
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from PIL import Image

from robin.body.gate import Identity, Picture
from robin.body.mac import Event, Mac
from robin.body.wire import Asleep, Eye, Eyes, Pose, Sleep, Stay, Three, Wish, Woken
from robin.interface import chart, lens, where
from robin.interface.lens import Array, BadLens, Lens

KEYS = Path("~/.config/robin/card")
STAY = 30.0  # s
GOOD = 1.0  # degrees that a lens may be out at the edges
MORE = 5  # pictures, when it may be further out than that
PLACES = 8  # ways that his head is turned, for --head
TURNED = 8.0  # degrees between one of them and the next
COLUMNS = "far left", "left", "middle", "right", "far right"
ROWS = "top", "middle", "bottom"

type Tell = Callable[[str], None]


class Refused(Exception):
    """Its text is for the adult."""


class Body(Protocol):
    def say(self, m: Wish, /) -> None: ...
    def __aiter__(self) -> AsyncIterator[Event]: ...


async def seen(
    body: Body, eye: Eye, tell: Tell
) -> AsyncIterator[tuple[Picture, Pose | None]]:
    """What that eye sees, and how his head last said that it was. For as long as he's
    awake and here, and somebody wants more."""
    pose = None
    tell('Say "Hello Robin".')
    async for e in body:
        match e:
            case Woken():
                body.say(Stay(STAY))
                body.say(Eyes(eye))
            case Asleep():
                tell('He has fallen asleep. Say "Hello Robin" again.')
            case Pose():
                pose = e
            case Picture() if e.eye is eye and not e.still:
                body.say(Stay(STAY))
                yield e, pose
            case _:
                pass
    raise Refused("He has gone, so nothing was changed.")


def _map(taking: chart.Taking) -> str:
    """As he sees it. The one who holds the chart faces him, so theirs is mirrored."""
    lines = [f"{len(taking.kept)} pictures."]
    if missing := taking.missing:
        x, y = missing[0]
        lines[0] += f" Next: his {COLUMNS[x]}, {ROWS[y]}. As he sees it:"
        for y in range(chart.CELLS[1]):
            row = ((x, y) in missing for x in range(chart.CELLS[0]))
            lines.append("    " + " ".join("." if m else "#" for m in row))
    return "\n".join(lines)


async def measure(body: Body, eye: Eye, tell: Tell) -> Lens:
    """Until there's enough for a good one."""
    taking, enough = chart.Taking(), 0
    tell(
        "Hold the chart still for a moment in each part of his view, and tilt it "
        "another way each time."
    )
    async for picture, _ in seen(body, eye, tell):
        if not taking.offer(chart.find(chart.read(picture.jpeg))):
            continue
        tell(_map(taking))
        full = len(taking.kept) == chart.MOST
        if not full and (not taking.done or len(taking.kept) < enough):
            continue
        # In a thread, because it can take seconds, and he hangs up after 1.5 s without
        # a word from here.
        found = await asyncio.to_thread(chart.fit, taking.kept, eye)
        if found.error <= GOOD:
            return found
        if full:
            break
        enough = len(taking.kept) + MORE
        tell(f"It may be {found.error:.1f} degrees out, so {MORE} more. Tilt it more.")
    raise Refused(
        "The pictures don't agree well enough. Is the chart flat, and glued to "
        "something stiff? Then start again. Nothing was changed."
    )


async def spread(body: Body, eye: Eye, one: Lens, tell: Tell) -> tuple[float, int]:
    """The chart stays where it is, and somebody turns his head by hand. The chart
    should seem to stay too. The most that one look is out from the rest, in degrees,
    and how many looks there were."""
    looks: list[tuple[Three, Array]] = []
    last: chart.Seen | None = None
    tell(
        "Stand the chart up where he can see it, about a metre away, and leave it. "
        "Turn his head a little by hand, let go for 3 seconds, and again, every way "
        "that it goes."
    )
    async for picture, pose in seen(body, eye, tell):
        now = chart.find(chart.read(picture.jpeg))
        before, last = last, now
        if pose is None or pose.moved or now is None or before is None:
            continue
        if now.size != one.size:
            raise Refused("His pictures have another size now. Measure that eye again.")
        if chart.moved(now, before) or any(
            np.abs(np.subtract(pose.angle, a)).max() < TURNED for a, _ in looks
        ):
            continue
        at = chart.stands(now, one)
        far = float(np.linalg.norm(at))
        looks.append((pose.angle, where.place(eye, at / far, pose.angle, far)))
        tell(f"{len(looks)} of {PLACES}")
        if len(looks) == PLACES:
            break
    each = np.stack([p / np.linalg.norm(p) for _, p in looks])
    middle = each.mean(axis=0) / np.linalg.norm(each.mean(axis=0))
    return float(np.degrees(np.arccos(np.clip(each @ middle, -1, 1))).max()), len(looks)


def save(path: Path, found: Lens) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(asdict(found), f, indent=1)
    new.replace(path)


async def work(
    body: Body, name: str, eye: Eye, how: str, folder: Path, tell: Tell
) -> None:
    path = lens.file(folder, name, eye)
    have = lens.load(folder, name).get(eye) if how else None
    if how and have is None:
        raise Refused(f"His {eye} eye hasn't been measured yet.")
    try:
        if how == "head":
            assert have
            out, looks = await spread(body, eye, have, tell)
            tell(f"Over {looks} looks, the chart seemed to move by {out:.1f} degrees.")
            return
        found = await measure(body, eye, tell)
        if have:
            if have.size != found.size:
                raise Refused("His pictures have another size now. Measure it again.")
            near, edge = chart.apart(have, found)
            tell(
                f"They differ by {near:.1f} degrees in the middle, {edge:.1f} at most."
            )
            return
        save(path, found)
        tell(f"Done. At the edges it may be {found.error:.1f} degrees out. {path}")
    finally:
        body.say(Eyes(None))
        body.say(Sleep())


async def call(
    keys: Path, eye: Eye, how: str, folder: Path, port: int | None, tell: Tell
) -> None:
    settings: dict[str, Any] = {"name": "robin-1", "port": 4747}
    with suppress(FileNotFoundError):
        settings |= tomllib.loads((keys / "robin.toml").read_text())
    name = settings["name"]
    me = Identity(keys / "mac.pem", keys / "mac.key")
    async with Mac(me, {name: keys / f"{name}.pem"}, port or settings["port"]) as mac:
        tell("Waiting for him to call.")
        await work(await mac.next(), name, eye, how, folder, tell)
        await asyncio.sleep(0.2)  # for the last of it to leave


def main(argv: Sequence[str] | None = None, folder: Path = lens.FOLDER) -> None:
    p = argparse.ArgumentParser("interface-lens", description="Where his eyes look.")
    p.add_argument("eye", nargs="?", type=Eye, choices=[*Eye])
    p.add_argument("--chart", type=Path, metavar="FILE.pdf")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--compare", dest="how", action="store_const", const="compare")
    how.add_argument("--head", dest="how", action="store_const", const="head")
    p.add_argument("--keys", type=Path, default=KEYS, help="certificates")
    p.add_argument("--port", type=int)
    a = p.parse_args(argv)
    if bool(a.chart) == bool(a.eye):
        p.error("say which eye, or --chart and a file")
    if a.chart:
        page = Image.fromarray(chart.draw())
        page.save(a.chart, "PDF", resolution=chart.DPI)
        print(
            "Print it on A4 at its real size, and glue it to something flat and stiff."
        )
        return
    keys = a.keys.expanduser()
    try:
        asyncio.run(call(keys, a.eye, a.how or "", folder, a.port, print))
    except (Refused, BadLens, OSError) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("Stopped. Nothing was changed.")


if __name__ == "__main__":
    main()
