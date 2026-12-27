"""Somebody to type to. `agent/README.md`, "Typing to him".

    pixi run agent-type                 # as he is, from the private folder
    pixi run agent-type --stand-in      # a bland robot with an invented household
    pixi run agent-type --supervised    # for a child, with an adult there. 30 minutes
    pixi run agent-type --supervised --met    # the same, for one who has met him
    pixi run agent-type --adult         # an adult is typing, so no quiet hours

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
from robin.agent.mind import Mind
from robin.agent.models import MIND, Model
from robin.agent.nightly import nightly
from robin.agent.passes import NotYet, why_not
from robin.agent.private import Home, Refused, load
from robin.agent.prompts import (
    STAND_IN,
    Prompts,
    first_rules,
    instructions,
    load_prompts,
    opinion_rules,
)
from robin.agent.purse import Purse
from robin.agent.pushover import Pushover, load_phones, sending
from robin.agent.say import Say
from robin.agent.second_look import SecondLook
from robin.agent.store import HOME, Damaged, Store
from robin.between import (
    ADULT,
    CERTAIN,
    CHILD,
    PERSON,
    Mouth,
    Mouths,
    Said,
    Speaker,
    Then,
)
from robin.shared.config import BadConfig, load_config, load_key
from robin.shared.log import Event, Log

SUPERVISED = 30 * 60.0  # s
STDIN = 0


def now() -> datetime:
    return datetime.now().astimezone()


async def talk(
    mind: Mind, mouth: Mouth, said: AsyncGenerator[Said], limit: float | None
) -> None:
    """One conversation, until somebody says goodbye, the money or the time runs out, or
    there's nobody typing any more."""
    clock = asyncio.timeout(limit)
    try:
        async with clock, aclosing(said):
            await mind.wake()
            mouth.ask()
            async for one in said:
                if await mind.hear(one) is Then.OVER:
                    break
                mouth.ask()
    except TimeoutError:
        if not clock.expired():
            raise
        await mind.time_is_up()
        await mind.over()
    else:
        await mind.over()
    finally:
        await mind.close()


def build(
    home: Home,
    claude: Claude,
    folder: Path,
    clock: Callable[[], datetime],
    mouths: Mouths,
    *,
    supervised: bool = False,
    new: bool = False,
    cap: float | None = None,
    prompts: Prompts | None = None,  # only the judge gives him any but his own
    model: Model = MIND,  # and only the judge and the clock another Claude
) -> tuple[Mind, Mouth, Store, Log]:
    """All of him. `folder` is where the record and the log go, and `mouths` makes the
    only way out for his words. NotYet, if a child would try him before he's passed."""
    prompts = prompts or load_prompts()
    store = Store(folder)
    why = why_not(store, prompts, home) if supervised else None
    if why is not None:
        store.close()
        raise NotYet(why)
    log = Log(folder / "agent.log", clock)
    check = Check(
        claude,
        first_rules(prompts, home),
        prompts.never,
        home.lines,
        opinion_rules(prompts, home),
    )
    mouth = mouths(check.signed, home.looks)
    mind = Mind(
        home=home,
        system=instructions(prompts, home),
        claude=claude,
        check=check,
        second=SecondLook(claude, prompts.second_look),
        notes=prompts.notes,
        mouth=mouth,
        store=store,
        purse=Purse(store, clock, home.settings.day, home.settings.month, cap),
        log=log,
        now=clock,
        supervised=supervised,
        new=new,
        model=model,
    )
    return mind, mouth, store, log


async def typed(who: Speaker) -> AsyncGenerator[Said]:
    """Each line that's typed, and `who` types it. A thread waits for them, so that
    nothing else has to."""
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
        yield Said(line, who)


def typist(adult: bool, supervised: bool) -> Speaker:
    """Whoever is typing, as far as the switches tell."""
    if adult:
        return Speaker(ADULT, CERTAIN)
    return Speaker(CHILD, CERTAIN) if supervised else Speaker(PERSON, CERTAIN)


async def _run(
    a: argparse.Namespace, home: Home, claude: Claude, phones: Pushover | None
) -> str:
    """Why it broke, or "". Without `phones`, what's for the adults is only written
    down."""
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    mind, mouth, store, log = build(
        home,
        claude,
        folder,
        now,
        Say,
        supervised=a.supervised,
        new=a.supervised and not a.met,
        cap=a.cap,
    )

    def lost(_: asyncio.AbstractEventLoop, about: dict[str, Any]) -> None:
        # The library would print all of it, somebody's words perhaps included.
        log.crash(about.get("exception") or RuntimeError())

    asyncio.get_running_loop().set_exception_handler(lost)
    log.note(Event.STARTED, stand_in=a.stand_in, supervised=a.supervised, adult=a.adult)
    done = nightly(store, folder, now(), home.settings.months_kept)
    log.note(Event.NIGHTLY, gone=done.gone, stayed=done.stayed, backups=done.backups)
    for trouble in done.troubles:  # he's no worse for it tonight
        log.crash(trouble)
    limit = SUPERVISED if a.supervised else None
    said = typed(typist(a.adult, a.supervised))
    try:
        if done.untold:
            return done.untold
        if phones is None:
            await talk(mind, mouth, said, limit)
        else:
            async with sending(store, phones, now, log):
                await talk(mind, mouth, said, limit)
    except Exception as e:
        return log.crash(e)
    finally:
        if phones is not None:
            await phones.close()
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
    who = p.add_mutually_exclusive_group()
    who.add_argument(
        "--supervised",
        action="store_true",
        help="for a child, with an adult there throughout. He stops after 30 minutes, "
        "and won't start until he has passed every fixed rule",
    )
    who.add_argument(
        "--adult",
        action="store_true",
        help="an adult is typing, and nobody else. Quiet hours don't count",
    )
    p.add_argument(
        "--met",
        action="store_true",
        help="with --supervised: this child has met him, so he leaves out his first "
        "hello. That's what tells a child that he's an AI being tried out",
    )
    p.add_argument(
        "--cap", type=float, metavar="DOLLARS", help="spend no more than this, this run"
    )
    a = p.parse_args()
    if a.met and not a.supervised:
        p.error("--met goes with --supervised")
    try:
        config = load_config()
        home = load(STAND_IN if a.stand_in else config.folder)
        claude = Anthropic(load_key(config.testing_key if a.stand_in else config.key))
        # The stand-in's adults are made up, so they have no phones.
        phones = None if a.stand_in else load_phones()
    except BadConfig as e:
        sys.exit(f"He can't start: {e}")
    except Refused as e:
        problems = "\n".join(f"  {x}" for x in e.problems)
        sys.exit(f"He can't start, because of the folder he's made from:\n{problems}")
    try:
        broke = asyncio.run(_run(a, home, claude, phones))
    except Damaged as e:
        sys.exit(f"He can't start: {e}, and can't be opened. No backup was touched.")
    except NotYet as e:
        sys.exit(f"No child can try him yet: {e}.")
    except KeyboardInterrupt:
        sys.exit("\nstopped")
    if broke:
        sys.exit(f"\nHe has stopped because of a fault: {broke}")


if __name__ == "__main__":
    main()
