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
Design: agent/README.md, "While he sees no way".
"""

import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from robin.agent import aside, night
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

    async def of(
        self,
        when: datetime,
        wheels: Mapping[str, str],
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
        how, text, dollars = await aside.ask(
            self._claude, self._purse, request, PATIENCE, night.SPARE
        )
        remark = Remark(settled=how not in (Taken.NO_ROOM, Taken.UNREACHABLE))
        if how is Taken.USELESS:  # he used a tool
            how = Taken.NOTHING
        if how is Taken.DONE:
            # A mark in it is left out: he may be asleep, and the adults hear only of
            # what somebody has said.
            cutter = Sentences(())
            whole = [*cutter.add(text), *cutter.end()]
            words = [s.words for s in whole if s.words][:MOST]
            him = Himself(wheels=wheels)
            each = [self._judged(x, words[:n], him) for n, x in enumerate(words)]
            verdicts = await asyncio.gather(*each)
            remark = self._up_to_a_stop(verdicts)
            dollars += sum(v.cost for v in verdicts)
        self._log.note(
            Event.REMARK, how=how, sentences=len(remark.sentences), cost=dollars
        )
        return remark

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
