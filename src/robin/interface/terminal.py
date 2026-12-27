"""Somebody who types to him, instead of a microphone.

    async for said in typed(typist(adult, supervised)): ...

Everything typed is something that he hears. There are no commands, so nobody can change
a setting from here.
"""

import asyncio
import os
import threading
from collections.abc import AsyncGenerator

from robin.between import ADULT, CERTAIN, CHILD, PERSON, Said, Speaker

STDIN = 0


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
