"""A mind that thinks of nothing, for the body from `pixi run fake-body`. It hears with
the real models and speaks with the real voice, and says back what it heard.

    pixi run fake-mind DIR                  # DIR is for the certificates. It says what
                                            # to type in another terminal
    pixi run fake-mind DIR --measure FOLDER # how much of the delay is his senses' own?
                                            # FOLDER is from `interface-made-up`

It uses this Mac's microphone only through fake-body, and keeps nothing that it hears.
"""

import argparse
import asyncio
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from interface_body import PretendBody
from interface_ears import Ears
from interface_senses import LOOKS, Talker
from interface_sim import NAMES, PretendMind

from robin.between import NoStill, Said, Still
from robin.body.mac import Mac
from robin.body.wire import RATE
from robin.interface.awake import awake
from robin.interface.real import real_parts
from robin.interface.senses import HisSenses
from robin.interface.trials.hear import ends, read, read_list
from robin.interface.voice import HIS

BODY = "robin-1"


def show(text: str) -> None:
    print(text, flush=True)


def senses[T: Talker](folder: Path, kind: type[T]) -> tuple[HisSenses, T]:
    parts = real_parts(NAMES, HIS, lambda e: show(f"  crashed: {e!r}"))
    mind = PretendMind()
    his = HisSenses(parts, folder, [BODY], LOOKS, {}, mind.post)
    return his, kind(his, mind)


class Chatty(Talker):
    """Prints all that crosses, and takes a picture if somebody asks for one."""

    THINKS = 0.0

    async def look(self) -> None:
        got = await self.senses.still()
        match got:
            case Still():
                self.say(f"I took a picture of {len(got.jpeg) // 1000} kilobytes.")
            case NoStill():
                self.say(f"I couldn't take a picture, because {got.why}.")


async def live(keys: Path, port: int) -> None:
    from fake_body import keys as certificates

    me, body = certificates(keys)
    with tempfile.TemporaryDirectory() as folder:
        his, mind = senses(Path(folder), Chatty)
        async with (
            Mac(me, {BODY: body.certificate}, port, "127.0.0.1") as mac,
            asyncio.TaskGroup() as g,
        ):
            g.create_task(his.run(mac.next))
            g.create_task(mind.run())
            await his.ready()
            show(
                f"Ready. In another terminal:\n  pixi run fake-body --port {mac.port}"
                f' --keys {keys}\nSay "picture" for a still. Ctrl-C here ends it.'
            )
            seen = 0
            while True:
                await asyncio.sleep(0.05)
                for _, x in mind.news[seen:]:
                    show(f"  {x}" + (f": {x.words}" if isinstance(x, Said) else ""))
                    if isinstance(x, Said) and "picture" in x.words.lower():
                        g.create_task(mind.look())
                seen = len(mind.news)


def _of(name: str, times: list[float]) -> str:
    cuts = statistics.quantiles(times, n=20, method="inclusive")
    return (
        f"{name}: {statistics.median(times):.2f} s for half, {cuts[-1]:.2f} s or less "
        f"19 times in 20, {max(times):.2f} s at worst, of {len(times)}"
    )


async def measure(folder: Path, most: int) -> None:
    """In real time, with the pretend body: the network's part isn't in it."""
    listed, _ = read_list(folder)
    todo = listed[:: max(1, len(listed) // most)][:most]
    with tempfile.TemporaryDirectory() as scratch:
        his, mind = senses(Path(scratch), Talker)
        mind.THINKS = 0.0
        mind.answer = lambda s: ["That sounds like a very good idea to me."]
        body = PretendBody(Ears(), BODY)
        calls: asyncio.Queue[Any] = asyncio.Queue()
        running = [
            asyncio.create_task(his.run(calls.get)),
            asyncio.create_task(mind.run()),
        ]
        await his.ready()
        calls.put_nowait(body.connected)
        await asyncio.sleep(0.5)
        loop = asyncio.get_running_loop()
        words: list[float] = []
        sound: list[float] = []
        whole: list[float] = []
        for r in todo:
            if not his.awake:
                body.call()
                await asyncio.sleep(0.5)
            heard, spoke = len(mind.got(Said)), len(body.started)
            clip = read(folder / r.file)
            over = loop.time() + (ends(clip) if r.ends is None else r.ends)
            body.play(clip)
            await asyncio.sleep(len(clip) / RATE + 1.5)
            for _ in range(100):
                if len(mind.got(Said)) > heard and not mind.mouth.busy:
                    break
                await asyncio.sleep(0.1)
            said = [t for t, x in mind.news if isinstance(x, Said)][heard:]
            starts = body.started[spoke:]
            if said and starts:
                words.append(said[-1] - over)
                sound.append(starts[-1] - said[-1])
                whole.append(starts[-1] - over)
            await asyncio.sleep(1.3)  # so that the next one isn't taken for the rest
        for t in running:
            t.cancel()
    if len(whole) < 2:
        for t, x in mind.news:
            show(f"  {t:.2f} {x}")
        raise SystemExit("He answered too few to say anything.")
    show(_of("From the end of their words to Said", words))
    show(_of("From a signed sentence to its first sound", sound))
    show(_of("Together", whole))


def main() -> int:
    p = argparse.ArgumentParser(description="A mind that thinks of nothing.")
    p.add_argument("keys", type=Path, help="a folder for the certificates")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--measure", type=Path, help="recordings from interface-made-up")
    p.add_argument("--most", type=int, default=120, help="how many of those")
    a = p.parse_args()
    began = time.monotonic()
    try:
        with awake():
            if a.measure:
                asyncio.run(measure(a.measure.expanduser(), a.most))
            else:
                asyncio.run(live(a.keys.expanduser(), a.port))
    except KeyboardInterrupt:
        pass
    show(f"{time.monotonic() - began:.0f} s in all")
    return 0


if __name__ == "__main__":
    sys.exit(main())
