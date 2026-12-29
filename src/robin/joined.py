"""Puts his mind (robin.agent) and the interface (robin.interface) together. Only this
file may import both, and a test sees to it.

    pixi run agent-type                 # as he is, from the private folder
    pixi run agent-type --stand-in      # a bland robot with an invented household
    pixi run agent-type --supervised    # for a child, with an adult there. 30 minutes
    pixi run agent-type --supervised --met    # the same, for one who has met him
    pixi run agent-type --adult         # an adult is typing, so no quiet hours

To stop him, say goodbye or press Ctrl-C. Four of the interface's commands start here as
well, because they need something of the mind's: interface-tell needs the record,
interface-hear needs everybody's name, interface-pages needs both and the settings, and
interface-record needs the words.
"""

import argparse
import asyncio
import sys
import tempfile
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any

from robin.agent.claude import Anthropic, Claude
from robin.agent.desk import RealDesk
from robin.agent.meaning import WrongFile, load as load_meaning
from robin.agent.nightly import nightly
from robin.agent.passes import NotYet
from robin.agent.private import Home, Refused, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import HOME, Damaged, Store
from robin.agent.whole import SUPERVISED, build, now, talk
from robin.between import Called, Post, Step
from robin.interface import tell
from robin.interface.pushover import Pushover, load_phones, sending
from robin.interface.say import Say
from robin.interface.terminal import typed, typist
from robin.shared.config import BadConfig, load_config, load_key
from robin.shared.log import Event, Log

# ---- pixi run agent-type ----


async def _run(
    a: argparse.Namespace, home: Home, claude: Claude, phones: Pushover | None
) -> str:
    """Why it broke, or "". Without `phones`, what's for the adults is only written
    down."""
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    try:
        meaning, wrong = load_meaning(), None
    except WrongFile as e:  # he does without it, as on a Mac that never had it
        meaning, wrong = None, e
    mind, mouth, store, log = build(
        home,
        claude,
        folder,
        now,
        Say,
        supervised=a.supervised,
        new=a.supervised and not a.met,
        cap=a.cap,
        meaning=meaning,
    )

    def lost(_: asyncio.AbstractEventLoop, about: dict[str, Any]) -> None:
        # The library would print all of it, somebody's words perhaps included.
        log.crash(about.get("exception") or RuntimeError())

    asyncio.get_running_loop().set_exception_handler(lost)
    how = {"stand_in": a.stand_in, "supervised": a.supervised, "adult": a.adult}
    log.note(Event.STARTED, **how, meaning=meaning is not None)
    if wrong is not None:
        log.crash(wrong)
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


def type_to_him(argv: Sequence[str]) -> None:
    p = argparse.ArgumentParser(
        "agent-type", description="Type to him, and read what he'd say."
    )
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
    a = p.parse_args(argv)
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


# ---- pixi run interface-tell ----


@contextmanager
def _record(folder: Path) -> Generator[tuple[Post, Log]]:
    store = Store(folder)
    log = Log(folder / "agent.log", now)
    try:
        yield store, log
    finally:
        log.close()
        store.close()


@contextmanager
def _thrown_away() -> Generator[tuple[Post, Log]]:
    with tempfile.TemporaryDirectory() as folder, _record(Path(folder)) as both:
        yield both


def send(argv: Sequence[str]) -> None:
    folder = HOME.expanduser()
    his = partial(_record, folder) if (folder / "robin.db").exists() else None
    tell.main(his, _thrown_away, now, argv)


# ---- pixi run interface-hear ----


def hear(argv: Sequence[str]) -> None:
    from robin.interface.trials import hear  # it takes a while

    def names(stand_in: bool) -> Sequence[Called]:
        try:
            return load(STAND_IN if stand_in else load_config().folder).names
        except BadConfig as e:
            raise hear.Bad(f"{e}. Or use --stand-in") from None
        except Refused:
            text = "the private folder has mistakes in it: agent-folder"
            raise hear.Bad(text) from None

    sys.exit(hear.main(names, argv))


# ---- pixi run interface-pages ----


def pages(argv: Sequence[str]) -> None:
    from robin.interface.pages import starting  # it takes a while

    try:
        private = load_config().folder
    except BadConfig as e:
        sys.exit(f"The pages can't start: {e}")
    starting.main(lambda: RealDesk(HOME.expanduser(), private, now), now, argv)


def record(argv: Sequence[str]) -> None:
    from robin.interface import record  # it takes a while

    words = load_prompts().unasked
    lines = {x.value: words[x] for x in (Step.PARKED, Step.SLEEP)}
    sys.exit(record.main(lines, argv))


COMMANDS: Mapping[str, Callable[[Sequence[str]], None]] = {
    "type": type_to_him,
    "tell": send,
    "hear": hear,
    "pages": pages,
    "record": record,
}


def main() -> None:
    which, *argv = sys.argv[1:] or [""]
    if which not in COMMANDS:
        sys.exit(f"Which? {', '.join(COMMANDS)}")
    COMMANDS[which](argv)


if __name__ == "__main__":
    main()
