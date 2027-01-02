"""A remark: something that he says in his own words though nobody has spoken to him.
Now it's only about looking for a way: no_way.py says when he's asked for one.

    remark = await remarks.of(facts, wheels, model, system, tools)
    remark.settled      # False: Claude never got to say, so it's still news
    remark.sentences    # what the check has signed. None: he'd rather say nothing

**It's no turn of anybody's.** Claude gets his instructions, his tools and these facts,
and nothing of any conversation or of what he remembers, because nobody knows who's
near him. He can't use a tool here: he uses `let_it_pass` to say nothing, and any other
counts for the same. So what he says can never send him anywhere. If Claude can't be
reached, or there's little money left, nothing is said of that either.

**What Claude has begun goes on to its end,** though somebody speaks and nobody wants it
any more, or it takes too long. It's paid for either way, and nobody learns how much if
it's cut off: then it counts at its worst, some fifteen times what it costs. So
whoever cancels `of` waits for nothing. Those are in `going`.
Design: agent/README.md, "While he sees no way".
"""

import asyncio
import json
from collections.abc import Coroutine, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from robin.agent import aside, night, twice
from robin.agent.aside import Taken
from robin.agent.check import FAILED, Check, Himself, Stop, Verdict
from robin.agent.claude import Claude, Request
from robin.agent.models import Model
from robin.agent.purse import NoRoom, Purse
from robin.agent.words import Sentences
from robin.between import Signed
from robin.shared.log import Event, Log

# s for Claude's answer. After that it'd be about something that's long over. A guess
PATIENCE = 8.0
MOST = 3  # sentences. The rest is left out. He's asked for one or two
NOBODY = (
    "nobody has said anything to you. This is only how it goes with your way. Say "
    "something of it to whoever may be near, or let it pass"
)


@dataclass(frozen=True)
class Remark:
    settled: bool
    sentences: Sequence[Signed] = ()


class Remarks:
    def __init__(self, claude: Claude, check: Check, purse: Purse, log: Log) -> None:
        self._claude, self._check = claude, check
        self._purse, self._log = purse, log
        self.going: set[asyncio.Task[Any]] = set()  # and each settles its own bill

    async def of(
        self,
        when: datetime,
        wheels: Mapping[str, str],
        him: Himself,  # the same, for the check
        model: Model,
        system: str,
        tools: Sequence[Mapping[str, object]],
    ) -> Remark:
        facts = {
            "by_yourself": NOBODY,
            "when": when.strftime("%A %d %B %Y, %H:%M"),
            "wheels": wheels,
        }
        asked = {"role": "user", "content": json.dumps(facts, ensure_ascii=False)}
        request = Request(model, system, (asked,), tools=tools)
        asks = aside.ask(self._claude, self._purse, request, twice.UNUSED, night.SPARE)
        asking = self._goes(asks)
        await asyncio.wait([asking], timeout=PATIENCE)
        if not asking.done():
            self._log.note(Event.REMARK, how=Taken.UNREACHABLE, sentences=0)
            return Remark(settled=False)
        how, text, dollars = asking.result()
        remark = Remark(settled=how not in (Taken.NO_ROOM, Taken.UNREACHABLE))
        if how is Taken.USELESS:  # he used a tool
            how = Taken.NOTHING
        if how is Taken.DONE:
            # A mark in it is left out: he may be asleep, and the adults hear only of
            # what somebody has said.
            cutter = Sentences(())
            whole = [*cutter.add(text), *cutter.end()]
            words = [s.words for s in whole if s.words][:MOST]
            each = [
                self._goes(self._judged(x, words[:n], him)) for n, x in enumerate(words)
            ]
            if each:
                await asyncio.wait(each)
            verdicts = [x.result() for x in each]
            remark = self._up_to_a_stop(verdicts)
            dollars += sum(v.cost for v in verdicts)
        self._log.note(
            Event.REMARK, how=how, sentences=len(remark.sentences), cost=dollars
        )
        return remark

    def _goes[T](self, work: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        """In a task of its own, which goes on when whoever wanted it doesn't."""
        task = asyncio.create_task(work)
        self.going.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self.going.discard(task)
        if not task.cancelled() and (e := task.exception()) is not None:
            self._log.crash(e)

    async def _judged(self, words: str, before: Sequence[str], him: Himself) -> Verdict:
        held = self._check.worst("", him=him)
        try:
            with self._purse.hold(held) as bill:
                bill.begin(held)

                def more(dollars: float) -> bool:
                    nonlocal held
                    if not self._purse.more(bill, dollars):
                        return False
                    bill.begin(dollars)
                    held += dollars
                    return True

                verdict = await self._check.sentence(
                    words, before, "", (), more, him=him
                )
                bill.know(held, verdict.cost)
                return verdict
        except NoRoom:
            return Verdict(None, Stop.NO_ROOM)

    def _up_to_a_stop(self, verdicts: Sequence[Verdict]) -> Remark:
        passed: list[Signed] = []
        for n, v in enumerate(verdicts, 1):
            if v.signed is None:
                self._log.note(Event.STOPPED, rule=v.stop, sentence=n)
                return Remark(bool(passed) or v.stop not in FAILED, passed)
            passed.append(v.signed)
        return Remark(True, passed)
