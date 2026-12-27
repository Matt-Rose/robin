"""Messages to the adults' phones, by hand. `agent/README.md`, "Telling the adults".

    pixi run agent-tell                    # send what's still waiting, now
    pixi run agent-tell --test             # one that says it's a test, silently
    pixi run agent-tell --test --insist    # and one that rings until somebody answers

He sends them himself while he's running, so the first is for when he isn't. A test goes
the way that a real one does, but its record is a new one, thrown away afterwards.
"""

import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

from robin.agent.flags import INSISTS
from robin.agent.main import now
from robin.agent.pushover import AGAIN, GIVES_UP, Phones, load_phones, send_due
from robin.agent.store import HOME, Store
from robin.shared.config import BadConfig
from robin.shared.log import Log

SILENT = -2  # Pushover's lowest: it's in the app, and nothing rings or lights up
RINGS = 2 * AGAIN  # s that a test goes on for, if nobody answers it
WORDS = "This is only a test from Robin. Nothing is wrong."


async def tell(folder: Path, phones: Phones) -> list[str]:
    """Sends what's due in that record. What's still there, and why."""
    store = Store(folder)
    log = Log(folder / "agent.log", now)
    try:
        store.hurry()
        await send_due(store, phones, now, log)
        return list(store.waiting(everything=True))
    finally:
        log.close()
        store.close()


async def try_it(phones: Phones, insist: bool) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder))
        words = f"{WORDS} It stops when you acknowledge it." if insist else WORDS
        store.news(now(), "test", words, INSISTS if insist else SILENT)
        store.close()
        return await tell(Path(folder), phones)


def main() -> None:
    p = argparse.ArgumentParser(description="Sends messages to the adults' phones.")
    p.add_argument("--test", action="store_true", help="only one that says it's a test")
    p.add_argument(
        "--insist",
        action="store_true",
        help="with --test: it rings every 5 minutes, for 10, until it's acknowledged",
    )
    a = p.parse_args()
    if a.insist and not a.test:
        p.error("--insist goes with --test")
    folder = HOME.expanduser()
    if not a.test and not (folder / "robin.db").exists():
        sys.exit("Nothing has been said yet.")

    async def run() -> list[str]:
        phones = load_phones(gives_up=RINGS if a.test else GIVES_UP)
        try:
            return await (try_it(phones, a.insist) if a.test else tell(folder, phones))
        finally:
            await phones.close()

    try:
        left = asyncio.run(run())
    except BadConfig as e:
        sys.exit(f"Nothing can be sent: {e}")
    if left:
        sys.exit("\n".join(["Not sent:", *(f"  {x}" for x in left)]))
    print("Pushover has the test." if a.test else "Nothing is waiting.")


if __name__ == "__main__":
    main()
