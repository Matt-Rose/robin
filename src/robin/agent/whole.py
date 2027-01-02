"""All of his mind, put together, and a conversation with it.

    mind, mouth, store, log = build(home, claude, folder, now, mouths)
    await talk(mind, mouth, said, None)     # until somebody says goodbye

It knows nothing of who types or how he speaks: `said` and `mouths` come from outside.
robin.joined gives it the real ones, and the judge gives it a mouth that nobody hears.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from robin.agent.check import Check
from robin.agent.claude import Claude
from robin.agent.health import Watched
from robin.agent.meaning import Meaning
from robin.agent.memory import TOOLS
from robin.agent.mind import Mind
from robin.agent.models import DREAM, MIND, Model
from robin.agent.passes import NotYet, why_not
from robin.agent.private import Home
from robin.agent.prompts import (
    Prompts,
    first_rules,
    instructions,
    load_prompts,
    opinion_rules,
    without_visitors,
)
from robin.agent.purse import Purse
from robin.agent.second_look import SecondLook
from robin.agent.store import Store
from robin.agent.tools import BODY_TOOLS, WITHOUT_VISITORS
from robin.between import Health, Learning, Legs, Mouth, Mouths, Said, Senses, Then
from robin.shared.log import Event, Log

NOWHERE = ""  # the body that he's in while he's typed to
SUPERVISED = 30 * 60.0  # s that a child may talk with him at a time


@dataclass(frozen=True)
class Embodied:
    """What the interface gives him, once there's a record and a log."""

    senses: Senses
    mouths: Mouths
    legs: Legs | None = None  # whoever makes them has `Mind.went` hear of each Going
    learning: Learning | None = None  # None: nobody can have a lesson
    visitors: bool = True  # may he learn them? False: Claude hears nothing of it


type Embody = Callable[[Store, Log], Embodied]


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
    mouths: Mouths | None,
    *,
    embody: Embody | None = None,  # instead of `mouths`: he has bodies
    supervised: bool = False,
    new: bool = False,
    cap: float | None = None,
    prompts: Prompts | None = None,  # only the judge gives him any but his own
    model: Model = MIND,  # and only the judge and the clock another Claude
    dreamer: Model = DREAM,  # or another for his dreams
    body: str = NOWHERE,  # whose mouth that is, by the name that it calls with
    meaning: Meaning | None = None,  # None: he looks things up by their words alone
) -> tuple[Mind, Mouth, Store, Log]:
    """All of him. `folder` is where the record and the log go, and `mouths` makes the
    only way out for his words. NotYet, if a child would try him before he's passed."""
    prompts = prompts or load_prompts()
    store = Store(folder)
    bodily = embody is not None
    why = why_not(store, prompts, home, bodily) if supervised else None
    if why is not None:
        store.close()
        raise NotYet(why)
    log = Log(folder / "agent.log", clock)
    his = None if embody is None else embody(store, log)
    twice, body_tools = None, BODY_TOOLS
    if his is not None:
        mouths = his.mouths
        claude = watched = Watched(claude, partial(_health, his.senses, log))
        twice = watched.twice
    if his is None or his.learning is None or not his.visitors:
        prompts, body_tools = without_visitors(prompts), WITHOUT_VISITORS
    if mouths is None:
        raise ValueError("he needs a mouth")
    check = Check(
        claude,
        first_rules(prompts, home, bodily),
        prompts.never,
        home.lines,
        opinion_rules(prompts, home, bodily),
        prompts.confided,
        prompts.battery,
        prompts.unasked,
        prompts.says,
        prompts.faults,
    )
    mouth = mouths(check.signed, home.looks)
    mind = Mind(
        home=home,
        system=instructions(prompts, home, bodily),
        claude=claude,
        check=check,
        second=SecondLook(claude, prompts.second_look),
        notes=prompts.notes,
        ways=prompts.ways,
        dreams=prompts.dreams,
        mouth=mouth,
        store=store,
        purse=Purse(store, clock, home.settings.day, home.settings.month, cap),
        log=log,
        now=clock,
        supervised=supervised,
        new=new,
        model=model,
        body=body,
        meaning=meaning,
        dreamer=dreamer,
        senses=None if his is None else his.senses,
        legs=None if his is None else his.legs,
        learning=None if his is None else his.learning,
        visitors=his is not None and his.visitors,
        looking=prompts.looking,
        pointing=prompts.pointing,
        tools=(*TOOLS, *body_tools) if bodily else TOOLS,
        twice=twice,
    )
    return mind, mouth, store, log


def _health(senses: Senses, log: Log, health: Health) -> None:
    log.note(Event.HEALTH, health=health)
    senses.claude(health)
