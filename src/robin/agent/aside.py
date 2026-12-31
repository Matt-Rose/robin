"""What he asks of Claude while nobody waits: notes of a conversation, other words for
them, a dream, and a remark. Each is an answer in one piece, or nothing.

    taken, text, dollars = await ask(claude, purse, request, patience, spare=SPARE)

What it could cost is held until the real figure is known. With `spare`, it isn't asked
unless that much would be left besides: somebody may begin to talk to him meanwhile, and
has to get an answer. Design: agent/README.md, "What it costs".
"""

import asyncio
import json
from enum import StrEnum

from robin.agent.claude import Claude, Request, Unreachable, Why
from robin.agent.models import cost, worst
from robin.agent.purse import NoRoom, Purse


class Taken(StrEnum):
    """How it went, for the log."""

    DONE = "done"
    NOTHING = "nothing was said"
    NO_ROOM = "no money left for it"
    UNREACHABLE = "Claude couldn't be reached"
    USELESS = "the answer was no use"
    LATE = "it was gone, or somebody else had done it"


def at_most(r: Request) -> float:
    """What it could cost."""
    size = len(json.dumps([r.system, *r.messages, *r.tools]).encode())
    return worst(r.model, size // 2 + 500)


async def ask(
    claude: Claude, purse: Purse, r: Request, patience: float, spare: float = 0
) -> tuple[Taken, str, float]:
    """How it went, the answer, and what that cost."""
    most = at_most(r)
    if spare and not purse.room(most + spare):
        return Taken.NO_ROOM, "", 0
    try:
        with purse.hold(most) as bill:
            bill.begin(most)
            try:
                async with asyncio.timeout(patience):
                    text, end = await claude.ask(r)
            except Unreachable as e:
                bill.know(most, most * e.billed)
                return Taken.UNREACHABLE, "", bill.dollars
            except TimeoutError:
                return Taken.UNREACHABLE, "", bill.dollars
            bill.know(most, cost(r.model, end.usage))
    except NoRoom:
        return Taken.NO_ROOM, "", 0
    how = Taken.DONE if end.why is Why.DONE else Taken.USELESS
    return how, text, bill.dollars
