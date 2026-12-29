"""Puts his mind (robin.agent) and the interface (robin.interface) together. Only this
file may import both, and a test sees to it.

    pixi run agent-type                 # as he is, from the private folder
    pixi run agent-type --stand-in      # a bland robot with an invented household
    pixi run agent-type --supervised    # for a child, with an adult there. 30 minutes
    pixi run agent-type --supervised --met    # the same, for one who has met him
    pixi run agent-type --adult         # an adult is typing, so no quiet hours

    pixi run agent-live                 # all of him, in his body: `run_him`, below
    pixi run agent-live --stand-in --port 4848 --keys FOLDER --here    # a fake body

To stop him, say goodbye or press Ctrl-C. Four of the interface's commands start here as
well, because they need something of the mind's: interface-tell needs the record,
interface-hear needs everybody's name, interface-pages needs both and the settings, and
interface-record needs the words.
"""

import argparse
import asyncio
import sys
import tempfile
import time
import tomllib
from collections.abc import (
    Awaitable,
    Callable,
    Collection,
    Coroutine,
    Generator,
    Mapping,
    Sequence,
)
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from robin.agent.claude import Anthropic, Claude
from robin.agent.desk import RealDesk
from robin.agent.living import live
from robin.agent.meaning import Meaning, load as load_meaning
from robin.agent.memory import morning
from robin.agent.nightly import nightly
from robin.agent.passes import NotYet
from robin.agent.private import Home, Refused, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import HOME, Damaged, Store
from robin.agent.whole import SUPERVISED, Embodied, build, now, talk
from robin.between import Called, Cant, Post, Step
from robin.body.gate import Identity
from robin.body.mac import Connected, Mac
from robin.interface import tell
from robin.interface.awake import awake
from robin.interface.legs import HisLegs
from robin.interface.lines import Made, ready as lines_ready
from robin.interface.maps import Maps, NoMap, Stands
from robin.interface.navigator import navigate
from robin.interface.pushover import Phones, Pushover, load_phones, sending
from robin.interface.say import Say
from robin.interface.senses import HisSenses, Parts
from robin.interface.terminal import typed, typist
from robin.shared.config import BadConfig, load_config, load_key
from robin.shared.log import Event, Log

# ---- what both ways of starting him do ----


def _quietly(log: Log) -> None:
    """The library would print all of a fault, somebody's words perhaps included."""

    def lost(_: asyncio.AbstractEventLoop, about: dict[str, Any]) -> None:
        log.crash(about.get("exception") or RuntimeError())

    asyncio.get_running_loop().set_exception_handler(lost)


def _by_night(
    store: Store, folder: Path, now: Callable[[], datetime], home: Home, log: Log
) -> str:
    """nightly.py. What the adults have to hear, if the record can't even hold that."""
    done = nightly(store, folder, now(), home.settings.months_kept)
    log.note(Event.NIGHTLY, gone=done.gone, stayed=done.stayed, backups=done.backups)
    for trouble in done.troubles:  # he's no worse for it tonight
        log.crash(trouble)
    return done.untold


def _parsed(p: argparse.ArgumentParser, argv: Sequence[str]) -> argparse.Namespace:
    """With what both of them take. `new`: whoever it is has never talked with him."""
    p.add_argument(
        "--stand-in",
        action="store_true",
        help="a bland robot with an invented household. Uses the testing key",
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
    a.new = a.supervised and not a.met
    return a


def _meaning() -> tuple[Meaning | None, Exception | None]:
    try:
        return load_meaning(), None
    except Exception as e:  # he does without it, as on a Mac that never had it
        return None, e


# ---- pixi run agent-type ----


async def _run(
    a: argparse.Namespace, home: Home, claude: Claude, phones: Pushover | None
) -> str:
    """Why it broke, or "". Without `phones`, what's for the adults is only written
    down."""
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    meaning, wrong = _meaning()
    mind, mouth, store, log = build(
        home,
        claude,
        folder,
        now,
        Say,
        supervised=a.supervised,
        new=a.new,
        cap=a.cap,
        meaning=meaning,
    )
    _quietly(log)
    how = {"stand_in": a.stand_in, "supervised": a.supervised, "adult": a.adult}
    log.note(Event.STARTED, **how, meaning=meaning is not None)
    if wrong is not None:
        log.crash(wrong)
    untold = _by_night(store, folder, now, home, log)
    limit = SUPERVISED if a.supervised else None
    said = typed(typist(a.adult, a.supervised))
    try:
        if untold:
            return untold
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
    a = _parsed(p, argv)
    home, claude, phones = _made_from(a.stand_in)
    _start(lambda: _run(a, home, claude, phones))


def _made_from(stand_in: bool) -> tuple[Home, Claude, Pushover | None]:
    try:
        config = load_config()
        home = load(STAND_IN if stand_in else config.folder)
        claude = Anthropic(load_key(config.testing_key if stand_in else config.key))
        # The stand-in's adults are made up, so they have no phones.
        return home, claude, None if stand_in else load_phones()
    except BadConfig as e:
        sys.exit(f"He can't start: {e}")
    except Refused as e:
        problems = "\n".join(f"  {x}" for x in e.problems)
        sys.exit(f"He can't start, because of the folder he's made from:\n{problems}")


def _start(run: Callable[[], Coroutine[Any, Any, str]]) -> None:
    try:
        broke = asyncio.run(run())
    except Damaged as e:
        sys.exit(f"He can't start: {e}, and can't be opened. No backup was touched.")
    except NotYet as e:
        sys.exit(f"No child can try him yet: {e}.")
    except KeyboardInterrupt:
        sys.exit("\nstopped")
    if broke:
        sys.exit(f"\nHe has stopped because of a fault: {broke}")


# ---- all of him: pixi run agent-live ----

NIGHTLY = 600.0  # s between two looks at whether it's another night


@dataclass(frozen=True)
class Him:
    """All that he's made from. So another program can start him too, with a clock, a
    Claude, a folder and devices of its own."""

    home: Home
    claude: Claude
    folder: Path  # where his record is
    now: Callable[[], datetime]
    call: Callable[[], Awaitable[Connected]]  # waits for the next body to call
    bodies: Collection[str]  # the names of all that may
    parts: Callable[[Callable[[BaseException], None]], Parts]  # his ears and his voice
    made: Mapping[str, Made] = field(default_factory=dict[str, Made])  # by their words
    phones: Phones | None = None  # None: what's for the adults is only written down
    meaning: Meaning | None = None  # None: he looks things up by their words alone
    legs: Callable[[Callable[[BaseException], None]], HisLegs] | None = None


class _Untold(Exception):
    """The record can't hold any more. Its text is for the adults, and says nothing of
    anybody."""


async def run_him(
    him: Him,
    *,
    supervised: bool = False,
    new: bool = False,
    cap: float | None = None,
    leave: Callable[[], bool] | None = None,  # has an adult turned him off?
    ready: Callable[[], None] = lambda: None,  # called once he can hear and speak
) -> str:
    """All of him, until his time is up, an adult turns him off, or this is cancelled.
    Why he broke, or ""."""
    held: list[tuple[HisSenses, HisLegs | None]] = []

    def embody(store: Store, log: Log) -> Embodied:
        def crashed(e: BaseException) -> None:
            log.crash(e)

        looks = him.home.looks
        parts = him.parts(crashed)
        legs = him.legs(crashed) if him.legs else None
        senses = HisSenses(parts, him.folder, him.bodies, looks, him.made, store, legs)
        held.append((senses, legs))
        return Embodied(senses, senses.mouth, legs)

    mind, mouth, store, log = build(
        him.home,
        him.claude,
        him.folder,
        him.now,
        None,
        embody=embody,
        supervised=supervised,
        new=new,
        cap=cap,
        meaning=him.meaning,
    )
    [(senses, legs)] = held
    if legs is not None:
        legs.tells(mind.went)
    _quietly(log)
    how = {"supervised": supervised, "meaning": him.meaning is not None}
    log.note(Event.STARTED, **how)
    by_night = partial(_by_night, store, him.folder, him.now, him.home, log)

    async def each_night() -> None:
        last = morning(him.now()).date()
        while True:
            await asyncio.sleep(NIGHTLY)
            today = morning(him.now()).date()
            if today != last and not senses.awake:
                last = today
                if untold := by_night():
                    raise _Untold(untold)

    async def says_ready() -> None:
        await senses.ready()
        ready()

    async def life() -> None:
        limit = SUPERVISED if supervised else None
        async with asyncio.TaskGroup() as g:
            running = g.create_task(senses.run(him.call))
            beside = [g.create_task(each_night()), g.create_task(says_ready())]
            await live(mind, mouth, senses, limit, leave)
            await senses.stop()
            await running
            for task in beside:
                task.cancel()

    try:
        if untold := by_night():
            return untold
        phones = him.phones
        some = sending(store, phones, him.now, log) if phones else nullcontext()
        async with some:
            await life()
    except Exception as e:
        first = _first(e)
        return str(first) if isinstance(first, _Untold) else log.crash(first)
    finally:
        log.note(Event.ENDED)
        log.close()
        store.close()
    return ""


def _first(e: Exception) -> Exception:
    """What broke, out of a group of tasks that ended with it."""
    while isinstance(e, ExceptionGroup):
        some: Sequence[Exception] = e.exceptions
        e = some[0]
    return e


def his_legs(folder: Path, crashed: Callable[[BaseException], None]) -> HisLegs:
    """With the maps beside his record, and ROS 2, which starts with his first trip."""
    maps = Maps(folder / MAPS)

    def keep(stands: Stands) -> None:
        if (here := maps.here) is not None:
            maps.change(here, stands=stands)

    return HisLegs(maps.floor, navigate, time.monotonic, keep, crashed)


KEYS = Path("~/.config/robin/card")  # his bodies' certificates, and this Mac's
PORT = 4747
MAPS = "maps"  # in the folder where his record is


def live_with_him(argv: Sequence[str]) -> None:
    p = argparse.ArgumentParser(
        "agent-live", description="All of him, for whichever of his bodies calls."
    )
    p.add_argument(
        "--supervised",
        action="store_true",
        help="for a child, with an adult there throughout. He stops after 30 minutes, "
        "and won't start until he has passed every fixed rule in his body",
    )
    p.add_argument("--port", type=int, help="where his bodies call")
    p.add_argument("--keys", type=Path, default=KEYS, help="certificates")
    p.add_argument(
        "--here",
        action="store_true",
        help="only a body on this Mac, such as fake-body",
    )
    a = _parsed(p, argv)
    home, claude, phones = _made_from(a.stand_in)
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    with awake():
        _start(lambda: _live(a, home, claude, phones, folder))


async def _live(
    a: argparse.Namespace,
    home: Home,
    claude: Claude,
    phones: Pushover | None,
    folder: Path,
) -> str:
    from robin.interface.real import real_parts  # it takes a while
    from robin.interface.voice import HIS
    from robin.interface.voice_models import load_sounds, load_voice

    keys: Path = a.keys.expanduser()
    settings: dict[str, Any] = {"name": "robin-1", "port": PORT}
    with suppress(FileNotFoundError):
        settings |= tomllib.loads((keys / "robin.toml").read_text(encoding="utf-8"))
    name = str(settings["name"])
    names = {x.name: x.sounds for x in home.names}
    prompts = load_prompts()
    fixed = {**home.lines, **prompts.unasked, **prompts.wheels}
    made = lines_ready(
        fixed, names, HIS, folder / "lines", lambda: load_voice(HIS, load_sounds(names))
    )
    meaning, wrong = _meaning()

    def parts(crashed: Callable[[BaseException], None]) -> Parts:
        if wrong is not None:
            crashed(wrong)
        return real_parts(home.names, HIS, crashed)

    me = Identity(keys / "mac.pem", keys / "mac.key")
    port = a.port or int(settings["port"])
    try:
        async with Mac(
            me, {name: keys / f"{name}.pem"}, port, "127.0.0.1" if a.here else None
        ) as mac:
            him = Him(
                home,
                claude,
                folder,
                now,
                mac.next,
                [name],
                parts,
                {x.words: x for x in made.values()},
                phones,
                meaning,
                partial(his_legs, folder),
            )
            return await run_him(him, supervised=a.supervised, new=a.new, cap=a.cap)
    finally:
        if phones is not None:
            await phones.close()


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
    folder = HOME.expanduser()

    def places() -> Collection[str]:
        try:
            floor = Maps(folder / MAPS).floor()
        except NoMap as e:
            raise Cant(str(e)) from None
        return floor.places if floor else ()

    starting.main(lambda: RealDesk(folder, private, now, places=places), now, argv)


def record(argv: Sequence[str]) -> None:
    from robin.interface import record  # it takes a while

    words = load_prompts().unasked
    lines = {x.value: words[x] for x in (Step.PARKED, Step.SLEEP)}
    sys.exit(record.main(lines, argv))


COMMANDS: Mapping[str, Callable[[Sequence[str]], None]] = {
    "type": type_to_him,
    "live": live_with_him,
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
