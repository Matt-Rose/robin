"""The real things behind his senses: the models, the clock, and a thread for each.

    parts = real_parts(called, HIS, log.crash)
    senses = HisSenses(parts, ...)

Everything else takes them from outside, so only what runs him for real needs this.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from robin.between import Called
from robin.interface import hearing_models, voice_models
from robin.interface.hearing import Hearing
from robin.interface.say import Apart
from robin.interface.senses import Parts
from robin.interface.stills import shrink
from robin.interface.voice import Choice


def thread(name: str) -> Apart:
    """One of its own, so that what's slow in it holds nothing else up."""
    pool = ThreadPoolExecutor(1, name)

    async def apart(what: Callable[[], Any]) -> Any:
        return await asyncio.get_running_loop().run_in_executor(pool, what)

    def do(what: Callable[[], Any]) -> Awaitable[Any]:
        return apart(what)

    return do


def real_parts(
    people: Sequence[Called],
    choice: Choice,
    crashed: Callable[[BaseException], None],
) -> Parts:
    names = [x.name for x in people]
    said = {x.name: x.sounds for x in people}
    return Parts(
        ears=lambda: Hearing(hearing_models.load(names), people),
        voice=lambda: voice_models.load_voice(choice, voice_models.load_sounds(said)),
        shrink=shrink,
        apart_ears=thread("ears"),
        apart_voice=thread("voice"),
        apart_eyes=thread("eyes"),
        clock=time.monotonic,
        now=lambda: datetime.now().astimezone(),
        crashed=crashed,
    )
