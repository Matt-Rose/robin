"""Somebody to type to. `agent/README.md`, "Typing to him".

    pixi run agent-type                 # as he is, from the private folder
    pixi run agent-type --stand-in      # a bland robot with an invented household
    pixi run agent-type --supervised    # for a child, with an adult there. 30 minutes

Everything typed is something that he hears. There are no commands, so nobody can change
a setting from here. To stop him, say goodbye or press Ctrl-C.
"""

import argparse
import asyncio
import os
import sys
import threading
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from datetime import datetime
from pathlib import Path
from typing import Any

from robin.agent.check import Check
from robin.agent.claude import Anthropic, Claude
from robin.agent.config import BadConfig, load_config, load_key
from robin.agent.log import Event, Log
from robin.agent.mind import Mind, Then
from robin.agent.private import Home, Refused, load
from robin.agent.prompts import STAND_IN, check_rules, instructions, load_prompts
from robin.agent.purse import Purse
from robin.agent.say import Mouth, Say
from robin.agent.store import HOME, Store

SUPERVISED = 30 * 60.0  # s
STDIN = 0


def now() -> datetime:
    return datetime.now().astimezone()


async def talk(
    mind: Mind, say: Say, lines: AsyncGenerator[str], limit: float | None
) -> None:
    """Until somebody says goodbye, the money or the time runs out, or there's nobody
    typing any more."""
    clock = asyncio.timeout(limit)
    try:
        async with clock, aclosing(lines):
            await mind.wake()
            say.ask()
            async for words in lines:
                if await mind.hear(words) is Then.OVER:
                    return
                say.ask()
    except TimeoutError:
        if not clock.expired():
            raise
        mind.time_is_up()
    finally:
        await mind.close()


def build(
    home: Home,
    claude: Claude,
    folder: Path,
    clock: Callable[[], datetime],
    *,
    supervised: bool = False,
    cap: float | None = None,
    mouth: Mouth | None = None,
) -> tuple[Mind, Say, Store, Log]:
    """All of him. `folder` is where the record and the log go."""
    prompts = load_prompts()
    store = Store(folder)
    log = Log(folder / "agent.log", clock)
    check = Check(claude, check_rules(prompts, home), prompts.never, home.lines)
    say = Say(check.signed, home.looks, mouth)
    mind = Mind(
        home=home,
        system=instructions(prompts, home),
        claude=claude,
        check=check,
        say=say,
        store=store,
        purse=Purse(store, clock, home.settings.day, home.settings.month, cap),
        log=log,
        now=clock,
        supervised=supervised,
    )
    return mind, say, store, log


async def typed() -> AsyncGenerator[str]:
    """Each line that's typed. A thread waits for them, so that nothing else has to."""
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[str | None] = asyncio.Queue()

    def wait() -> None:
        rest = b""
        while piece := os.read(STDIN, 4096):
            *whole, rest = (rest + piece).split(b"\n")
            for line in whole:
                give(line.decode(errors="replace"))
        if rest:
            give(rest.decode(errors="replace"))
        give(None)

    def give(line: str | None) -> None:
        loop.call_soon_threadsafe(lines.put_nowait, line)

    threading.Thread(target=wait, daemon=True).start()
    while (line := await lines.get()) is not None:
        yield line


async def _run(a: argparse.Namespace, home: Home, claude: Claude) -> str:
    """Why it broke, or ""."""
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    mind, say, store, log = build(
        home, claude, folder, now, supervised=a.supervised, cap=a.cap
    )

    def lost(_: asyncio.AbstractEventLoop, about: dict[str, Any]) -> None:
        # The library would print all of it, somebody's words perhaps included.
        log.crash(about.get("exception") or RuntimeError())

    asyncio.get_running_loop().set_exception_handler(lost)
    log.note(Event.STARTED, stand_in=a.stand_in, supervised=a.supervised)
    try:
        await talk(mind, say, typed(), SUPERVISED if a.supervised else None)
    except Exception as e:
        return log.crash(e)
    finally:
        log.note(Event.ENDED)
        log.close()
        store.close()
    return ""


def main() -> None:
    p = argparse.ArgumentParser(description="Type to him, and read what he'd say.")
    p.add_argument(
        "--stand-in",
        action="store_true",
        help="a bland robot with an invented household. Uses the testing key",
    )
    p.add_argument(
        "--supervised",
        action="store_true",
        help="for a child, with an adult there throughout. He stops after 30 minutes",
    )
    p.add_argument(
        "--cap", type=float, metavar="DOLLARS", help="spend no more than this, this run"
    )
    a = p.parse_args()
    try:
        config = load_config()
        home = load(STAND_IN if a.stand_in else config.folder)
        claude = Anthropic(load_key(config.testing_key if a.stand_in else config.key))
    except BadConfig as e:
        sys.exit(f"He can't start: {e}")
    except Refused as e:
        problems = "\n".join(f"  {x}" for x in e.problems)
        sys.exit(f"He can't start, because of the folder he's made from:\n{problems}")
    try:
        broke = asyncio.run(_run(a, home, claude))
    except KeyboardInterrupt:
        sys.exit("\nstopped")
    if broke:
        sys.exit(f"\nHe has stopped because of a fault: {broke}")


if __name__ == "__main__":
    main()
