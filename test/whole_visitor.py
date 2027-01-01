"""A visitor says who she is on two days, has her voice learnt, and is known by it on
the third (orders 98 and 101): all of him, on pretend hardware. whole_tries.py runs it.

Both halves are real: what the mind keeps and asks for, and the interface's lesson. Her
face isn't tried here, because the pretend eyes see nobody: test_interface_visitors.py.
"""

import asyncio
import time

from agent_offers import HEARD, asks_for
from agent_sim import fact, plainly
from interface_ears import voice_of
from whole_him import Whole

from robin import joined
from robin.agent.desk import RealDesk
from robin.agent.prompts import STAND_IN
from robin.between import Standing, Visitor
from robin.interface.repeating import LINES

LONG_ENOUGH = "what do you know about the snails in our garden wall"  # for a voice
LEARNT = "I've learnt you"
LESSON = 180.0  # s that it may take


class Unlike(Exception):
    """Something wasn't as it has to be."""


async def _repeats(w: Whole) -> None:
    """She says each of his sentences after him, until he says that he has learnt
    her."""
    done, ends = 0, time.monotonic() + LESSON
    while not w.begins_with(LEARNT):
        if time.monotonic() > ends:
            raise TimeoutError(f"the lesson wasn't over. She had said {done} sentences")
        said = [x for x in w.judge.ended if x[0] in LINES]
        if len(said) > done and not w.judge.talking:
            done = len(said)
            w.ears.vocabulary.clear()  # it has room for 48 words
            await w.says(said[-1][0])
        await asyncio.sleep(0.05)


def _listed(w: Whole) -> Visitor:
    [x] = RealDesk(w.folder, STAND_IN, w.now).visitors()
    return x.visitor


async def _who(w: Whole, answer: str) -> object:
    """Whom Claude is told that it's talking to."""
    w.ears.vocabulary.clear()
    await w.asks(LONG_ENOUGH, answer)
    return w.told().get("who")


async def a_visitor(w: Whole) -> None:
    w.ears.voice = lambda _: voice_of(1)
    w.claude.notes = [[fact("Gran keeps bees.", said_by="Gran")]]
    w.claude.dreams = plainly
    w.clock_to(10)
    await w.calls()
    await w.asks("hello im gran and i keep bees", "Hello Gran!")
    if "may_offer_to_know" in w.told():
        raise Unlike("he may offer it the first time that they meet")
    w.clock_to(23)
    await w.until(lambda: w.claude.noted, 120, "he took no notes")
    w.clock_to(4, 30)
    await w.until(w.has_dreamt, 200, "he didn't dream")

    w.clock_to(9)
    await w.calls()
    w.ears.vocabulary.clear()
    await w.asks("hello robin its gran again and ive brought you some honey", *HEARD)
    if w.told().get("may_offer_to_know") != ["Gran"]:
        raise Unlike(f"he was told: {w.told()}")
    w.claude.to_say.clear()
    w.claude.answers(0.3, asks_for("Gran"))
    w.claude.answers(0.3, "Lovely, let's start. ")
    await w.says("yes please")
    await _repeats(w)
    if _listed(w).standing is not Standing.TODAY:
        raise Unlike(f"on the page she's {_listed(w)}")
    if (who := await _who(w, "Snails like it there.")) != "Gran":
        raise Unlike(f"on the same day it was said to be {who}")
    if said := [x for x in w.heard() if x in LINES]:
        raise Unlike(f"what she only repeated is in his record: {said}")

    RealDesk(w.folder, STAND_IN, w.now).say_yes("marigold", _listed(w).number, False)
    w.clock_to(9)
    await asyncio.sleep(35)  # he looks at the list every half minute
    await w.calls()
    if (who := await _who(w, "It's cool and damp in there.")) != "Gran":
        raise Unlike(f"on the third day it was said to be {who}")


def switched_on() -> None:
    """Until joined.py has it on by itself."""
    joined.VISITORS = True  # pyright: ignore[reportConstantRedefinition]
