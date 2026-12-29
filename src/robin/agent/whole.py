"""All of his mind, put together, and a conversation with it.

    mind, mouth, store, log = build(home, claude, folder, now, mouths)
    await talk(mind, mouth, said, None)     # until somebody says goodbye

It knows nothing of who types or how he speaks: `said` and `mouths` come from outside.
robin.joined gives it the real ones, and the judge gives it a mouth that nobody hears.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from datetime import datetime
from pathlib import Path

from robin.agent.check import Check
from robin.agent.claude import Claude
from robin.agent.meaning import Meaning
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
)
from robin.agent.purse import Purse
from robin.agent.second_look import SecondLook
from robin.agent.store import Store
from robin.between import Mouth, Mouths, Said, Then
from robin.shared.log import Log

NOWHERE = ""  # the body that he's in while he's typed to
SUPERVISED = 30 * 60.0  # s that a child may talk with him at a time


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
    dreamer: Model = DREAM,  # or another for his dreams
    body: str = NOWHERE,  # whose mouth that is, by the name that it calls with
    meaning: Meaning | None = None,  # None: he looks things up by their words alone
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
        prompts.confided,
        prompts.battery,
        prompts.unasked,
    )
    mouth = mouths(check.signed, home.looks)
    mind = Mind(
        home=home,
        system=instructions(prompts, home),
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
    )
    return mind, mouth, store, log
