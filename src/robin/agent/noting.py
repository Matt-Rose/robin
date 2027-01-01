"""Notes of each conversation once it's over, and what he finds them by: other words for
each, and what it means. Nobody waits for any of it.

    noting = Noting(store, memory, claude, purse, log, now, prompt, ways, free)
    new = await noting.writes(over)     # of these conversations, and of any that's left
    await noting.learns()               # what the new ones are found by

What to ask for and what an answer is worth is in memory.py and other_words.py. This is
when, how often, and what's kept of it if the program stops half way. Design:
agent/README.md, "Memory".
"""

import asyncio
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from robin.agent import aside, other_words
from robin.agent.aside import Taken
from robin.agent.claude import Claude, Request
from robin.agent.memory import WRITING, Memory, answered, asked, is_nobodys, parts
from robin.agent.purse import Purse
from robin.agent.store import Note, Store
from robin.shared.log import Event, Log

NOTE_TRIES = 3  # at the notes of one conversation, each time that it's paid for
WAY_TRIES = 3  # at other words for one of them


class Noting:
    def __init__(
        self,
        store: Store,
        memory: Memory,
        claude: Claude,
        purse: Purse,
        log: Log,
        now: Callable[[], datetime],
        notes: str,  # the instructions for whoever takes them
        ways: str,  # and for whoever writes the other words
        free: Callable[[], bool],  # is nobody talking to him?
    ) -> None:
        self._store, self._memory = store, memory
        self._claude, self._purse, self._log, self._now = claude, purse, log, now
        self._notes, self._ways, self._free = notes, ways, free

    async def writes(self, over: Sequence[int]) -> bool:
        """Of each conversation that's over, his own or one that an earlier run left.
        The store gives none that could still be carried on. Is there any new one?"""
        due = [*over, *self._store.to_note(self._now(), NOTE_TRIES)]
        sorted_one = False
        for conversation in dict.fromkeys(due):
            try:
                how, notes, dollars = await self._notes_of(conversation)
            except Exception as e:
                self._log.crash(e)
                continue
            self._log.note(
                Event.NOTES, number=conversation, how=how, notes=notes, cost=dollars
            )
            if how in (Taken.NO_ROOM, Taken.UNREACHABLE):
                break  # so would the others be
            sorted_one = sorted_one or how is Taken.DONE
        return sorted_one

    async def _notes_of(self, conversation: int) -> tuple[Taken, int, float]:
        """A part at a time, and each is kept as soon as it has come. So whatever stops
        this, the next one goes on from there, and nothing is paid for twice."""
        store, dollars = self._store, 0.0
        while True:
            # A try, whatever comes of it, or it might be paid for again and again.
            store.noting(self._now(), conversation)
            # Read again each time: an adult may have deleted it by now.
            c = None if store.is_noted(conversation) else store.read(conversation)
            if c is None:
                return Taken.LATE, 0, dollars
            done = store.kept_parts(conversation)
            found = answered(done, c, store.private_until(conversation))
            assert found is not None  # each was a real answer, or it wouldn't be kept
            notes, turns = found
            left = parts(c, {i for part, _ in done for i in part})
            if not left:
                break
            # One that's kept from him, maybe only because of what else was said there,
            # is left out, so that it's written again from its own turns, if they're
            # harmless. So is one that's nobody's: those may say whose it is.
            already = [
                n.words
                for n in store.notes(conversation)
                if not (n.held or is_nobodys(n))
            ]
            already += [n.words for n in notes]
            how, text, cost_it = await self._sorted(
                asked(c, left[0], self._notes, already)
            )
            dollars += cost_it
            if how is Taken.DONE and answered([(left[0], text)], c) is None:
                how = Taken.USELESS
            if how is not Taken.DONE:
                if how is not Taken.USELESS and not cost_it:
                    store.not_tried(conversation)
                return how, 0, dollars
            if not store.keep_part(conversation, left[0], text):
                return Taken.LATE, 0, dollars
        if not store.noted(self._now(), conversation, notes, turns):
            return Taken.LATE, 0, dollars
        return (Taken.DONE if done else Taken.NOTHING), len(notes), dollars

    async def _sorted(self, request: Request) -> tuple[Taken, str, float]:
        """One part of a conversation, or other words for some notes, and what that
        cost."""
        return await aside.ask(self._claude, self._purse, request, WRITING)

    # ---- what he finds them by ----

    async def learns(self) -> None:
        """Has other words written for the notes that have none yet, and then what they
        mean. Until then he finds them by what they say. Nothing is asked of Claude
        while somebody is talking to him: they come first, and so does their money."""
        while True:
            while self._memory.learn():
                await asyncio.sleep(0)  # somebody may be talking to him
            if not self._free():
                break
            some = self._store.without_ways(other_words.AT_ONCE, WAY_TRIES)
            if not some or not await self._write_ways(some):
                break

    async def _write_ways(self, some: Sequence[Note]) -> bool:
        """Can there be more?"""
        numbers = [n.number for n in some]
        self._store.trying_ways(numbers)
        request = other_words.asked(some, self._ways)
        how, text, dollars = await self._sorted(request)
        nothing: Mapping[int, Sequence[str]] = {}
        found = other_words.answered(some, text) if how is Taken.DONE else nothing
        if found is None:
            how, found = Taken.USELESS, nothing
        if how is Taken.DONE and not self._store.give_ways(numbers, found):
            how, found = Taken.LATE, nothing
        if how in (Taken.NO_ROOM, Taken.UNREACHABLE) and not dollars:
            self._store.trying_ways(numbers, back=True)
        self._log.note(Event.WAYS, how=how, notes=len(found), cost=dollars)
        return how not in (Taken.NO_ROOM, Taken.UNREACHABLE)
