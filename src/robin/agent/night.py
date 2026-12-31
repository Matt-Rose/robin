"""His dream: each night, once nobody is talking to him, he sorts what he has been told,
writes a page of what's going on now, and brings the page about each person up to date.

    dream = Dream(store, claude, purse, log, now, home.about, prompts, near, free)
    await dream.goes_on()       # as far as it can get now. None is left to do: at once

It's the first morning that belongs to a night, so one that the Mac slept through is
dreamt when he's next started. Each step is in the record as soon as it has come. So
whatever stops it, the next one goes on from there, and only the step that was under way
is paid for twice. Until there's a new page he has the last one, without what has been
deleted since.

Somebody who talks to him comes first. No step is begun while anybody does, and none
unless there'd still be room for their answer. Design: agent/README.md, "The dream".
"""

import asyncio
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from robin.agent import dream
from robin.agent.aside import Taken, ask, at_most
from robin.agent.claude import Claude, Request
from robin.agent.life import Life
from robin.agent.memory import morning
from robin.agent.models import DREAM, Model
from robin.agent.purse import Purse
from robin.agent.store import His, Note, Somebody, Store, has_name
from robin.shared.log import Event, Log

NIGHT = 0.40  # $ that one may cost, with all that came to nothing in it
# $ that's left in each cap besides, for whoever begins to talk. On a full day a turn in
# which he looks things up holds 43 cents, and 56 if Claude hasn't read the day yet.
SPARE = 0.60
# $ of a night: nothing is sorted unless that's left for the page. With 130 long notes
# Opus could take 21.6 cents.
FOR_PAGE = 0.22
TRIES = 3  # at the page, or at somebody's, in one night. At sorting: Store.to_sort
AGAIN = timedelta(minutes=30)  # after a try that came to nothing
WAIT = timedelta(minutes=15)  # when Claude can't be reached, or there's no money
NEW, LAST, NEAR = 60, 40, 30  # notes for the page: see Store.matter
PROMISES = 10  # that he has made and not kept yet, the newest: on his page, and for
# whoever sorts what's new, because it may be done by now
ABOUT = 80  # and for somebody's, besides those behind the last one
KNOWN = 150  # people that whoever sorts them is told of, besides those that are named


class Step(StrEnum):
    """For the log."""

    SORT = "sorting what's new"
    PAGE = "the page"
    PERSON = "somebody's page"


@dataclass(frozen=True)
class Prompts:
    sort: str
    page: str
    person: str
    himself: str
    check: str


class Dream:
    def __init__(
        self,
        store: Store,
        claude: Claude,
        purse: Purse,
        log: Log,
        now: Callable[[], datetime],
        adults_wrote: str,
        prompts: Prompts,
        near: Callable[[str, int], Collection[int]],  # numbers of notes near to words
        free: Callable[[], bool],  # is nobody talking to him?
        note_tries: int,  # at the notes of one conversation, before it's given up
        model: Model = DREAM,
    ) -> None:
        self._store, self._claude, self._purse = store, claude, purse
        self._log, self._now, self._adults = log, now, adults_wrote
        self._prompts, self._near, self._free = prompts, near, free
        self._note_tries, self._model = note_tries, model
        self._life = Life(store, now)
        self._not_before: datetime | None = None  # none is begun until then

    async def goes_on(self) -> None:
        """The night that has just been, or what's left of it."""
        now = self._now()
        night = morning(now)
        today = night.date()
        so_far = self._store.night(today)
        if so_far.done or not self._free():
            return
        if self._not_before is not None and now < self._not_before:
            return
        if self._store.still_to_note(now, night, self._note_tries):
            return  # there will be more to sort
        if so_far == type(so_far)():
            self._store.dreaming(today, 0)
            self._store.try_people_again(today)
        if await self._sort(today) and await self._page(today):
            await self._people(today)

    def _stop(self, how: Taken) -> bool:
        """Nothing more is begun for a while, if it's likely to end like this again."""
        if how in (Taken.NO_ROOM, Taken.UNREACHABLE):
            self._not_before = self._now() + WAIT
            return True
        return False

    @staticmethod
    def _is_no_try(how: Taken, dollars: float) -> bool:
        """Something changed meanwhile, or Claude never heard of it. An answer that's no
        use is always a try, though Claude may decline for nothing: it'd be asked for
        ever."""
        never = how in (Taken.NO_ROOM, Taken.UNREACHABLE) and not dollars
        return how is Taken.LATE or never

    def _left(self, today: date) -> float:
        return NIGHT - self._store.night(today).dollars

    async def _ask(self, today: date, r: Request) -> tuple[Taken, str, float]:
        """What it could cost is on the night's bill while it's asked, so that one that
        was stopped half way counts too."""
        most = at_most(r)
        if most > self._left(today):
            return Taken.NO_ROOM, "", 0
        self._store.dreaming(today, most)
        dollars = most
        try:
            how, text, dollars = await ask(
                self._claude, self._purse, r, dream.WRITING, SPARE
            )
        finally:
            self._store.dreaming(today, dollars - most)
        return how, text, dollars

    def _note(self, step: Step, how: Taken, many: int, dollars: float) -> None:
        self._log.note(Event.DREAM, step=step, how=how, notes=many, cost=dollars)

    # ---- sorting ----

    async def _sort(self, today: date) -> bool:
        """May it go on? What couldn't be sorted waits for another night. He still has
        it in mind till then, as something new."""
        since = 0  # none before this one, until those from there on are done
        while True:
            new = self._store.to_sort(today, dream.AT_ONCE, TRIES, since)
            if not new and since:
                since = 0
                continue
            if not new:
                break
            # Fewer, if there isn't room for so many. The oldest of them first, so that
            # a newer one can still take their place.
            while True:
                older = await self._older(today, new)
                people = self._known(today, new)
                asked = dream.to_sort(
                    *(today, new, older, people),
                    *(self._adults, self._prompts.sort, self._model),
                )
                fits = self._left(today) - at_most(asked.request) >= FOR_PAGE
                if fits or len(new) == 1:
                    break
                new, since = new[: len(new) // 2], new[0].number
            if not fits:
                break
            if not self._free():
                return False
            numbers = [n.number for n in new]
            self._store.trying_to_sort(numbers)
            how, text, dollars = await self._ask(today, asked.request)
            if how is Taken.DONE:
                found = dream.as_sorted(asked, text, people)
                if found is None:
                    how = Taken.USELESS
                elif not self._store.sort(today, [*older, *new], found):
                    how = Taken.LATE
            if self._is_no_try(how, dollars):
                self._store.trying_to_sort(numbers, back=True)
            elif how is Taken.USELESS:
                self._store.sort_alone(numbers, TRIES)
            self._note(Step.SORT, how, len(new), dollars)
            if self._stop(how):
                return False
        return True

    def _known(self, today: date, new: Sequence[Note]) -> Sequence[Somebody]:
        """Those that he heard of last, and everybody that these name, however long ago
        that was: whoever isn't in it is taken for somebody new."""

        def named(p: Somebody) -> bool:
            called = p.name, *(x.name for x in p.nicknames)
            return any(has_name(x, n.words, n.said_by) for x in called for n in new)

        people = self._store.people(today)
        return [*people[:KNOWN], *filter(named, people[KNOWN:])]

    async def _older(self, today: date, new: Sequence[Note]) -> Sequence[Note]:
        """What's near to them, of what anybody may hear."""
        each = dream.OLDER // len(new) + 3
        found: dict[int, None] = {}
        for n in new:
            found |= dict.fromkeys(self._near(n.words, each))
            await asyncio.sleep(0)  # somebody may be talking to him
        had = {n.number for n in new}
        near = self._store.anybody(today, [i for i in found if i not in had])
        near = near[: dream.OLDER]
        had |= {n.number for n in near}
        promised = self._store.promised(today, PROMISES)
        return [*near, *(n for n in promised if n.number not in had)]

    # ---- the page ----

    async def _page(self, today: date) -> bool:
        """Is it written, for this night?"""
        so_far = self._store.night(today)
        if so_far.paged:
            return True
        if so_far.tries >= TRIES:
            return True  # he keeps the last one, and the people may still be done
        if so_far.tried is not None and self._now() - so_far.tried < AGAIN:
            return False
        m = self._store.matter(today, NEW, LAST, NEAR)
        if not m.notes:
            self._store.write_page(today, [], [], m.passed)
            self._note(Step.PAGE, Taken.NOTHING, 0, 0)
            return True
        asked = dream.to_page(
            today,
            *(m.notes, m.new, m.last),
            *(self._adults, self._prompts.page),
            self._model,
        )
        how, draft, dollars = await self._drafted(today, asked, dream.WORDS)
        if draft is not None and not self._store.write_page(
            today, m.notes, draft.lines, m.passed
        ):
            how = Taken.LATE
        if how is not Taken.DONE and not self._is_no_try(how, dollars):
            self._store.dream_failed(self._now(), today)
        lines = len(draft.lines) if draft is not None else 0
        self._note(Step.PAGE, how, lines, dollars)
        if how is Taken.NO_ROOM and self._purse.room(NIGHT + SPARE):
            return True  # it's only this night's money that has run out
        return not self._stop(how) and how is Taken.DONE

    async def _drafted(
        self, today: date, asked: dream.Asked, words: int, about: str = ""
    ) -> tuple[Taken, dream.Draft | None, float]:
        """Written, and each line read against what it's from by another Claude."""
        if not self._free():
            return Taken.LATE, None, 0
        how, text, dollars = await self._ask(today, asked.request)
        if how is not Taken.DONE:
            return how, None, dollars
        draft = dream.drafted(asked, text)
        if draft is None:
            return Taken.USELESS, None, dollars
        if not draft.all:
            return how, draft, dollars
        if not self._store.as_they_were(today, [*asked.notes.values()]):
            return Taken.LATE, None, dollars  # and nobody is sent that again
        check = dream.to_check(today, draft.all, self._prompts.check)
        checked = None
        for _ in range(2):  # it's cheap, and what it's about isn't
            how, text, more = await self._ask(today, check)
            dollars += more
            if how is Taken.DONE:
                checked = dream.as_checked(draft.all, text)
            if checked is not None:
                break
        if checked is None:
            return how if how is not Taken.DONE else Taken.USELESS, None, dollars
        names = {p.name for p in self._store.people(today)} - {about}
        return how, dream.mended(draft, checked, names, words), dollars

    # ---- everybody's ----

    async def _people(self, today: date) -> None:
        """Whoever he has heard something new of. Those that there's no money for have
        their turn another night, and their last page until then."""
        while due := self._store.due(today, TRIES):
            how, dollars, lines = await self._person(today, due[0].number)
            self._note(Step.PERSON, how, lines, dollars)
            if how is Taken.LATE:
                return  # somebody's talking to him, or an adult is deleting things
            if how is Taken.NO_ROOM and self._purse.room(NIGHT + SPARE):
                break  # it's only this night's that has run out
            if self._stop(how):
                return
        self._store.dreamt(today)

    async def _person(self, today: date, number: int) -> tuple[Taken, float, int]:
        if number == self._store.himself:
            self._life.talked()
        # Said before anything is read, or what an adult puts right in between would be
        # lost: it makes them due again.
        self._store.trying_about(number)
        if not (found := self._store.people(today, [number])):
            return Taken.LATE, 0, 0
        [who] = found
        notes = self._store.about(today, number, ABOUT)
        last = {
            n.number for x in self._store.page_about(today, number) for n in x.notes
        }
        if not notes:
            self._store.write_about(today, number, [], [], None)
            return Taken.NOTHING, 0, 0
        if number == self._store.himself:
            # If there are more of those, what else he did would have no room.
            still = {n.number for n in self._store.promised(today, PROMISES)}
            notes = [n for n in notes if n.his is not His.PROMISED or n.number in still]
            prompt = self._prompts.himself
            asked = dream.to_himself(
                today, notes, last, self._adults, prompt, self._model
            )
        else:
            prompt = self._prompts.person
            asked = dream.to_person(
                today, who, notes, last, self._adults, prompt, self._model
            )
        how, draft, dollars = await self._drafted(today, asked, dream.ABOUT, who.name)
        if draft is not None and not self._store.write_about(
            today, number, notes, draft.lines, draft.who
        ):
            how = Taken.LATE
        if self._is_no_try(how, dollars):
            self._store.trying_about(number, back=True)
        return how, dollars, len(draft.lines) if draft is not None else 0
