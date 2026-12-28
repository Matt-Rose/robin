"""The connection between the Mac and the Pi, in figures. For an adult.

    pixi run interface-link             # what has been measured so far, day by day
    pixi run interface-link --measure   # measures, until Ctrl-C

Measuring takes the Mac's place, so he does nothing else meanwhile. It's for the days
before his own program runs, which will do it by itself. What's kept: link.py.
"""

import argparse
import asyncio
import time
import tomllib
from collections.abc import Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from robin.body.gate import Identity
from robin.body.mac import Mac
from robin.body.wire import Pong
from robin.interface.link import EVERY, FOLDER, Hour, Link, by_day, read

CARD = Path("~/.config/robin/card")


async def measure(mac: Mac, link: Link, tell: Callable[[str], None]) -> None:
    """Until it's cancelled. He may go and come back as often as he likes."""

    async def tick() -> None:
        while True:
            link.tick()
            await asyncio.sleep(EVERY / 5)

    ticking = asyncio.create_task(tick())
    try:
        while True:
            tell("Waiting for him to call.")
            body = await mac.next()
            tell("He's here. Measuring.")
            link.here(body.say)
            async for event in body:
                if isinstance(event, Pong):
                    link.hear(event)
            link.gone()
            tell(f"The connection ended: {body.gone}")
    finally:
        ticking.cancel()
        link.close()


def _ms(seconds: float | None) -> str:
    return "none" if seconds is None else f"{seconds * 1000:.0f} ms"


def _clock(at: str) -> str:
    return f"{datetime.fromisoformat(at).astimezone():%H:%M}"


def told(hours: Sequence[Hour]) -> str:
    """A day of one body's."""
    sent, lost = sum(h.sent for h in hours), sum(h.lost for h in hours)
    late = sum(h.late for h in hours)
    lines = [f"  {sent} sent, {lost} lost, {late} late"]
    if some := [h for h in hours if h.p99 is not None]:
        bad = max(some, key=lambda h: h.p99 or 0)
        worst = max(h.worst or 0 for h in some)
        middles = [h.middle for h in some if h.middle is not None]
        lines.append(
            f"  usually {_ms(min(middles))} to {_ms(max(middles))} there and back,"
            f" {_ms(worst)} at worst"
        )
        lines.append(
            f"  worst hour, from {_clock(bad.hour)}: 1 in 100 took over {_ms(bad.p99)}"
        )
    if quiet := [h.silence for h in hours if h.silence]:
        x = max(quiet, key=lambda w: w.seconds)
        lines.append(f"  longest silence {x.seconds:.1f} s, at {_clock(x.began)}")
    if away := [h.away for h in hours if h.away]:
        x = max(away, key=lambda w: w.seconds)
        broke = sum(h.breaks for h in hours)
        times = "once" if broke == 1 else f"{broke} times"
        lines.append(
            f"  the connection ended {times}, and he was gone for"
            f" {x.seconds:.0f} s at most, from {_clock(x.began)}"
        )
    if signals := [h.weakest for h in hours if h.weakest is not None]:
        lines.append(f"  weakest signal {min(signals)} dBm")
    if (stalled := max(h.stalled for h in hours)) > 0.1:
        lines.append(f"  this Mac itself was held up for {stalled:.1f} s at worst")
    return "\n".join(lines)


def report(folder: Path) -> str:
    hours, bad = read(folder)
    if not hours:
        return "Nothing has been measured yet."
    text = "\n".join(
        f"{day:%-d %B %Y}, {body}\n{told(some)}"
        for (day, body), some in sorted(by_day(hours).items())
    )
    return text + (f"\n{bad} lines couldn't be read." if bad else "")


async def run(keys: Path, port: int | None, folder: Path) -> None:
    settings = {"name": "robin-1", "port": 4747}
    with suppress(FileNotFoundError):
        settings |= tomllib.loads((keys / "robin.toml").read_text())
    name = str(settings["name"])
    me = Identity(keys / "mac.pem", keys / "mac.key")
    link = Link(name, folder, time.monotonic, lambda: datetime.now(UTC))
    async with Mac(
        me, {name: keys / f"{name}.pem"}, port or int(settings["port"])
    ) as mac:
        await measure(mac, link, print)


if __name__ == "__main__":
    p = argparse.ArgumentParser("interface-link", description=__doc__)
    p.add_argument("--measure", action="store_true", help="until Ctrl-C")
    p.add_argument("--folder", type=Path, default=FOLDER, help="where they're kept")
    p.add_argument("--keys", type=Path, default=CARD, help="certificates")
    p.add_argument("--port", type=int)
    a = p.parse_args()
    folder = a.folder.expanduser()
    if a.measure:
        with suppress(KeyboardInterrupt):
            asyncio.run(run(a.keys.expanduser(), a.port, folder))
    print(report(folder))
