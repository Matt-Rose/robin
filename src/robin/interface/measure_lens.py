"""Measures the lens of one of his eyes, with a printed chart. For an adult, at the Mac.

    pixi run interface-lens --chart chart.pdf   # print it, and glue it to stiff card
    pixi run interface-lens right               # measure that eye. Once for each camera
    pixi run interface-lens left --compare      # measure again, and say how they differ
    pixi run interface-lens right --head        # is his head as it was drawn?

He says how to hold it, out loud, and it's printed too. --silent only prints.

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
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from PIL import Image

from robin.body.gate import Picture
from robin.body.mac import Event, Mac
from robin.body.tls import Identity
from robin.body.wire import (
    Asleep,
    Eye,
    Eyes,
    Pose,
    Sleep,
    Speaking,
    Stay,
    Three,
    Wish,
    Woken,
)
from robin.interface import chart, lens, where
from robin.interface.coaching import Coach, Line, Mouth
from robin.interface.lens import Array, BadLens, Lens
from robin.interface.lines import Made, ready
from robin.interface.voice import HIS

KEYS = Path("~/.config/robin/card")
STAY = 30.0  # s
GOOD = 1.0  # degrees that a lens may be out at the edges
MORE = 5  # pictures, when it may be further out than that
LINES = Path("~/.cache/robin/coaching")  # what he says here, made beforehand
PLACES = 8  # ways that his head is turned, for --head
TURNED = 8.0  # degrees between one of them and the next

type Tell = Callable[[str], None]


class Refused(Exception):
    """Its text is for the adult."""


class Body(Protocol):
    def say(self, m: Wish, /) -> None: ...
    def __aiter__(self) -> AsyncIterator[Event]: ...


async def seen(
    body: Body, eye: Eye, mouth: Mouth, tell: Tell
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
            case Speaking():
                mouth.hear(e)
            case Picture() if e.eye is eye and not e.still:
                body.say(Stay(STAY))
                yield e, pose
            case _:
                pass
    raise Refused("He has gone, so nothing was changed.")


def _map(taking: chart.Taking) -> str:
    """As it is for the one who holds the chart and faces him: their left is on the
    left, which is his right."""
    lines = [f"{len(taking.kept)} pictures."]
    if missing := taking.missing:
        lines[0] += " Still missing, as you face him:"
        for y in range(chart.CELLS[1]):
            row = ((x, y) in missing for x in reversed(range(chart.CELLS[0])))
            lines.append("    " + " ".join("." if m else "#" for m in row))
    return "\n".join(lines)


async def measure(
    body: Body, eye: Eye, mouth: Mouth, tell: Tell, anywhere: bool = False
) -> Lens:
    """Until there's enough for a good one."""
    taking, enough = chart.Taking(eye), 0
    coach = Coach(eye, taking, anywhere)
    tell(
        "Hold the chart still for a moment in each part of his view, and tilt it "
        "another way each time. He'll say how."
    )
    async for picture, _ in seen(body, eye, mouth, tell):
        now, at = chart.find(chart.read(picture.jpeg)), picture.taken
        kept = taking.offer(now)
        mouth.guide(coach.look(now, kept, at), at)
        if not kept:
            continue
        tell(_map(taking))
        full = len(taking.kept) == chart.MOST
        if not full and (not taking.done or len(taking.kept) < enough):
            continue
        # In a thread, because it can take seconds, and he hangs up after 1.5 s without
        # a word from here.
        mouth.say(Line.THINK, at)
        found = await asyncio.to_thread(chart.fit, taking.kept, eye)
        if found.error <= GOOD:
            mouth.say(Line.DONE, at)
            return found
        if full:
            mouth.say(Line.BAD, at)
            break
        mouth.say(Line.MORE, at)
        enough = len(taking.kept) + MORE
        tell(f"It may be {found.error:.1f} degrees out, so {MORE} more. Tilt it more.")
    raise Refused(
        "The pictures don't agree well enough. Is the chart flat, and glued to "
        "something stiff? Then start again. Nothing was changed."
    )


async def spread(
    body: Body, eye: Eye, one: Lens, mouth: Mouth, tell: Tell
) -> tuple[float, int]:
    """The chart stays where it is, and somebody turns his head by hand. The chart
    should seem to stay too. The most that one look is out from the rest, in degrees,
    and how many looks there were."""
    looks: list[tuple[Three, Array]] = []
    last: chart.Seen | None = None
    began = False
    tell(
        "Stand the chart up where he can see it, about a metre away, and leave it. "
        "Turn his head a little by hand, let go for 3 seconds, and again, every way "
        "that it goes."
    )
    async for picture, pose in seen(body, eye, mouth, tell):
        now, at = chart.find(chart.read(picture.jpeg)), picture.taken
        before, last = last, now
        if not began:
            began = True
            mouth.say(Line.STAND, at)
        elif pose is None or not pose.moved:  # or there's a hand on it already
            mouth.guide(Line.TURN if now or before else Line.LOST, at)
        if pose is None or pose.moved or now is None or before is None:
            continue
        if now.size != one.size:
            raise Refused("His pictures have another size now. Measure that eye again.")
        if chart.moved(now, before) or any(
            np.abs(np.subtract(pose.angle, a)).max() < TURNED for a, _ in looks
        ):
            continue
        stood, _ = chart.stands(now, one)
        far = float(np.linalg.norm(stood))
        looks.append((pose.angle, where.place(eye, stood / far, pose.angle, far)))
        mouth.say(Line.GOT, at)
        tell(f"{len(looks)} of {PLACES}")
        if len(looks) == PLACES:
            mouth.say(Line.DONE, at)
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
    body: Body,
    name: str,
    eye: Eye,
    how: str,
    folder: Path,
    tell: Tell,
    made: Mapping[Line, Made],
) -> None:
    mouth = Mouth(body, made, tell)
    path = lens.file(folder, name, eye)
    have = lens.load(folder, name).get(eye) if how else None
    if how and have is None:
        raise Refused(f"His {eye} eye hasn't been measured yet.")
    try:
        if how == "head":
            assert have
            out, looks = await spread(body, eye, have, mouth, tell)
            tell(f"Over {looks} looks, the chart seemed to move by {out:.1f} degrees.")
            return
        found = await measure(body, eye, mouth, tell, bool(have))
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
        await mouth.finish(body)
        body.say(Sleep())


async def call(
    keys: Path,
    eye: Eye,
    how: str,
    folder: Path,
    port: int | None,
    tell: Tell,
    made: Mapping[Line, Made],
) -> None:
    settings: dict[str, Any] = {"name": "robin-1", "port": 4747}
    with suppress(FileNotFoundError):
        settings |= tomllib.loads((keys / "robin.toml").read_text())
    name = settings["name"]
    me = Identity(keys / "mac.pem", keys / "mac.key")
    async with Mac(me, {name: keys / f"{name}.pem"}, port or settings["port"]) as mac:
        tell("Waiting for him to call.")
        await work(await mac.next(), name, eye, how, folder, tell, made)
        await asyncio.sleep(0.2)  # for the last of it to leave


def his_voice(tell: Tell) -> Mapping[Line, Made]:
    """All that he may say here. Nothing, if his voice isn't on this Mac."""
    from robin.interface.voice_models import load_sounds, load_voice

    tell("Getting his voice ready.")
    try:
        return ready(
            {x: x.value for x in Line},
            {},
            HIS,
            LINES,
            lambda: load_voice(HIS, load_sounds({})),
        )
    except FileNotFoundError:
        tell("His voice isn't here, so it's only printed. pixi run interface-fetch")
        return {}


def main(argv: Sequence[str] | None = None, folder: Path = lens.FOLDER) -> None:
    p = argparse.ArgumentParser("interface-lens", description="Where his eyes look.")
    p.add_argument("eye", nargs="?", type=Eye, choices=[*Eye])
    p.add_argument("--chart", type=Path, metavar="FILE.pdf")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--compare", dest="how", action="store_const", const="compare")
    how.add_argument("--head", dest="how", action="store_const", const="head")
    p.add_argument("--keys", type=Path, default=KEYS, help="certificates")
    p.add_argument("--port", type=int)
    p.add_argument("--silent", action="store_true", help="only print what to do")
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
        made: Mapping[Line, Made] = {} if a.silent else his_voice(print)
        asyncio.run(call(keys, a.eye, a.how or "", folder, a.port, print, made))
    except (Refused, BadLens, OSError) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("Stopped. Nothing was changed.")


if __name__ == "__main__":
    main()
