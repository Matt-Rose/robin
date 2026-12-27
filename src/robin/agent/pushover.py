"""Messages to the adults' phones, through Pushover (pushover.net).

    async with sending(store, phones, clock, log): ...    # beside the conversation

What has to be sent waits in the record (store.py), where it's written before anybody
tries to send it. This takes one at a time from there and tries until Pushover has it,
after a restart too. Only here does anything go to a phone. Design: agent/README.md,
"Telling the adults".
"""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Protocol

import httpx2

from robin.agent.flags import INSISTS
from robin.agent.store import Message, Store
from robin.shared.config import CONFIG, Key, load_key
from robin.shared.log import Event, Log

ADDRESS = "https://api.pushover.net/1/messages.json"
TOKEN, USER = "pushover.token", "pushover.user"  # beside agent.toml, one key in each
PATIENCE = 10.0  # s for an answer
LEASE = 60.0  # s that one is somebody's to send. After that it's anybody's again
LOOK = 1.0  # s between looks at what's waiting
FIRST, LONGEST = 30.0, 1800.0  # s until it's tried again: twice as long each time
REFUSED = 3600.0  # s after a no. Pushover blocks whoever goes on asking
AGAIN = 300  # s between rings of one that insists
GIVES_UP = 10800  # s until it stops ringing, if nobody answers. The most they allow
LAST = 10.0  # s to send what's left, when he stops


class Sent(StrEnum):
    SENT = "sent"
    REFUSED = "Pushover refused it: look at the two key files"
    NO_ANSWER = "no answer from Pushover"


class Phones(Protocol):
    async def send(self, m: Message) -> Sent: ...


class Pushover:
    def __init__(
        self,
        token: Key,
        user: Key,
        http: httpx2.AsyncClient | None = None,
        gives_up: int = GIVES_UP,
    ) -> None:
        # Its log would have the address of every request, and one day more than that.
        for name in ("httpx2", "httpcore2"):
            logging.getLogger(name).setLevel(logging.CRITICAL + 1)
        self._token, self._user, self._gives_up = token, user, gives_up
        # Nothing from the environment, which could send it by another way.
        self._http = http or httpx2.AsyncClient(timeout=PATIENCE, trust_env=False)

    async def send(self, m: Message) -> Sent:
        about = {
            "token": self._token.reveal(),
            "user": self._user.reveal(),
            "message": m.words,
            "priority": str(m.priority),
            "timestamp": str(int(m.at.timestamp())),  # when it was, not when it's sent
        }
        if m.priority == INSISTS:
            about |= {"retry": str(AGAIN), "expire": str(self._gives_up)}
        try:
            answer = await self._http.post(ADDRESS, data=about)
            code = answer.status_code
            if code == 200 and json.loads(answer.text)["status"] == 1:
                return Sent.SENT
        except httpx2.HTTPError, ValueError, KeyError, TypeError:
            return Sent.NO_ANSWER
        return Sent.REFUSED if 400 <= code < 500 else Sent.NO_ANSWER

    async def close(self) -> None:
        await self._http.aclose()


def load_phones(folder: Path | None = None, gives_up: int = GIVES_UP) -> Pushover:
    """BadConfig, if either key isn't there or others can read it."""
    folder = folder or CONFIG.expanduser().parent
    return Pushover(
        load_key(folder / TOKEN), load_key(folder / USER), gives_up=gives_up
    )


async def send_due(
    store: Store, phones: Phones, clock: Callable[[], datetime], log: Log
) -> None:
    """Everything that's due, the most serious first."""
    while m := store.take(clock(), LEASE):
        how = await phones.send(m)
        log.note(Event.MESSAGE, number=m.number, how=how, tries=m.tries)
        if how is Sent.SENT:
            store.sent(m.number, clock())
            continue
        wait = min(FIRST * 2 ** min(m.tries - 1, 10), LONGEST)
        store.unsent(m.number, clock(), REFUSED if how is Sent.REFUSED else wait, how)


@asynccontextmanager
async def sending(
    store: Store, phones: Phones, clock: Callable[[], datetime], log: Log
) -> AsyncGenerator[None]:
    """Sends whatever turns up in the record, until the end. A fault in here never
    reaches the conversation."""

    async def go_on() -> None:
        while True:
            try:
                await send_due(store, phones, clock, log)
            except Exception as e:
                log.crash(e)
                await asyncio.sleep(FIRST)
            await asyncio.sleep(LOOK)

    store.hurry()  # whatever was wrong may have been put right
    task = asyncio.create_task(go_on())
    try:
        yield
    finally:
        # One that's on its way isn't cut off, or it might be sent twice.
        try:
            async with asyncio.timeout(LAST):
                while store.busy(clock()):
                    await asyncio.sleep(LOOK / 10)
        except TimeoutError:
            pass
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
