"""Messages to the adults' phones, by hand. `interface/README.md` has a part on them.

    pixi run interface-tell                  # send what's still waiting, now
    pixi run interface-tell --test           # one that says it's a test, silently
    pixi run interface-tell --test --insist  # and one that rings until somebody answers

He sends them himself while he's running, so the first is for when he isn't. A test goes
the way that a real one does, but its record is a new one, thrown away afterwards.
"""

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from datetime import datetime

from robin.between import INSISTS, Post
from robin.interface.pushover import AGAIN, GIVES_UP, Phones, load_phones, send_due
from robin.shared.config import BadConfig
from robin.shared.log import Log

SILENT = -2  # Pushover's lowest: it's in the app, and nothing rings or lights up
RINGS = 2 * AGAIN  # s that a test goes on for, if nobody answers it
WORDS = "This is only a test from Robin. Nothing is wrong."

# Opens a record, and the log that goes with it.
type Opener = Callable[[], AbstractContextManager[tuple[Post, Log]]]


async def tell(
    post: Post, phones: Phones, clock: Callable[[], datetime], log: Log
) -> list[str]:
    """Sends what's due. What's still there, and why."""
    post.hurry()
    await send_due(post, phones, clock, log)
    return list(post.waiting(everything=True))


def main(
    his: Opener | None,  # None, if nothing has been said yet
    thrown_away: Opener,  # a new one, for a test
    clock: Callable[[], datetime],
    argv: Sequence[str] | None = None,
) -> None:
    p = argparse.ArgumentParser(
        "interface-tell", description="Sends messages to the adults' phones."
    )
    p.add_argument("--test", action="store_true", help="only one that says it's a test")
    p.add_argument(
        "--insist",
        action="store_true",
        help="with --test: it rings every 5 minutes, for 10, until it's acknowledged",
    )
    a = p.parse_args(argv)
    if a.insist and not a.test:
        p.error("--insist goes with --test")
    record = thrown_away if a.test else his
    if record is None:
        sys.exit("Nothing has been said yet.")

    async def run() -> list[str]:
        phones = load_phones(gives_up=RINGS if a.test else GIVES_UP)
        try:
            with record() as (post, log):
                if a.test:
                    stops = " It stops when you acknowledge it." * a.insist
                    how = INSISTS if a.insist else SILENT
                    post.news(clock(), "test", WORDS + stops, how)
                return await tell(post, phones, clock, log)
        finally:
            await phones.close()

    try:
        left = asyncio.run(run())
    except BadConfig as e:
        sys.exit(f"Nothing can be sent: {e}")
    if left:
        sys.exit("\n".join(["Not sent:", *(f"  {x}" for x in left)]))
    print("Pushover has the test." if a.test else "Nothing is waiting.")
