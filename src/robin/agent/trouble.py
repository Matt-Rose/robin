"""Who may be in trouble, and who still has to hear where to find help. This is the only
place that decides it. What the adults are told is another matter: flags.py.

    worry = HisWorry(...)
    worry.hears(turn, by)               # somebody has said something
    worry.looks_at(words, again=False)  # and it needs a look
    await worry.known_by_then(how, waits)
    if worry.should(how): ...           # should he say where to go?

The mind asks at the end of every turn, however it ended, and before his last words. It
says the line itself, and then says here what was heard of it. **`still_to_hear` is the
rule.** It takes values, and so does `AllSaid`, which keeps what everybody has said and
what has become of it. `HisWorry` is all the rest: the looks and when they're written
down, whether anybody has seemed in trouble, whether they've been told where to go, and
whether whoever spoke last still waits for an answer.

If they go on with what they were saying, all of that goes back to how it was, except
for what has helped somebody since. Design: agent/README.md, "Somebody in trouble".
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
from typing import Any

from robin.agent.flags import Flag
from robin.agent.may_have import Seen
from robin.agent.second_look import Look
from robin.agent.store import ForHim, Recent, Store
from robin.shared.log import Event, Log

TRIES = 5  # at each look that's paid for. After that only the adults can see to it


@dataclass(frozen=True)
class Words:
    """Something that somebody has said, and what's known of it."""

    seen: Seen | None  # by the second look. None: it needs none
    meant: bool = True  # for him, as far as he knows
    raised: bool = False  # did he tell the adults of it himself?
    # Has anybody heard, since then, all of an answer to it or all of the line?
    helped: bool = False
    here: bool = True  # in this conversation
    # Is it what this turn is about, or was the look at it still out when that began?
    fresh: bool = False

    @property
    def sure(self) -> bool:
        return self.raised or self.seen is Seen.YES

    @property
    def may_be(self) -> bool:
        """What wasn't meant for him has to be sure, or he'd say it to a television each
        time that the Wi-Fi stalls."""
        nobody_knows = self.seen not in (None, Seen.NO)
        return self.sure or (self.meant and nobody_knows)


def still_to_hear(words: Sequence[Words], lost: bool) -> bool:
    """`lost`: they've asked, and got no answer, or not all of it. Then what helped them
    before is no help now."""
    for x in words:
        again = lost and x.here and (x.sure or x.fresh)
        if x.may_be and (again or not x.helped):
            return True
    return False


def seen_by(look: asyncio.Task[Seen], if_out: Seen = Seen.LATE) -> Seen:
    """What a look has seen. One that was stopped, because they went on, never will."""
    if not look.done():
        return if_out
    return Seen.UNFINISHED if look.cancelled() else look.result()


@dataclass
class _One:
    turn: int
    conversation: int
    at: datetime
    seen: Seen | None = None  # if there's no look at it in this run of the program
    look: asyncio.Task[Seen] | None = None  # the last one
    for_him: ForHim = ForHim.SURELY
    raised: bool = False
    known: bool = False  # does Claude have it in mind, whatever he answers next?
    helped: bool = False

    def sees(self, if_out: Seen = Seen.LATE) -> Seen | None:
        return self.seen if self.look is None else seen_by(self.look, if_out)


class AllSaid:
    """In the last minutes, in an earlier run of the program too. What changes in it is
    given back by turn, so that the record can have it for the next run."""

    def __init__(self, recent: Sequence[Recent] = ()) -> None:
        self._all = {  # by turn, in order
            x.turn: _One(
                *(x.turn, x.conversation, x.at, x.look),
                for_him=x.for_him,
                raised=x.raised,
                helped=x.helped,
            )
            for x in recent
        }

    def add(self, turn: int, conversation: int, at: datetime) -> None:
        """If they hadn't finished, all of it comes again, and the half is forgotten."""
        self._all[turn] = _One(turn, conversation, at)

    def only(self, since: datetime, conversation: int | None) -> None:
        """Whatever is older no longer matters, unless it's of this conversation."""
        self._all = {
            i: x
            for i, x in self._all.items()
            if x.at >= since or x.conversation == conversation
        }

    # ---- what becomes of it ----

    def looks(self, turn: int, look: asyncio.Task[Seen]) -> None:
        """The first one at it, or one more, because that failed."""
        if turn in self._all:
            self._all[turn].look = look

    def maybe(self, turn: int) -> None:
        """It isn't sure that this was meant for him."""
        self._all[turn].for_him = ForHim.MAYBE

    def passed(self, turn: int) -> Collection[int]:
        """That wasn't. So nor was anything before it that only might have been: a
        television talks over its own words."""
        some = [
            x
            for x in self._all.values()
            if x.turn == turn or (x.turn < turn and x.for_him is ForHim.MAYBE)
        ]
        for x in some:
            x.for_him = ForHim.NO
        return [x.turn for x in some]

    def raised(self, turn: int) -> None:
        self._all[turn].raised = True

    def known(self, turn: int) -> None:
        if turn in self._all:
            self._all[turn].known = True

    def unknown(self, since: int) -> None:
        """Claude has lost that turn again, and whatever came after it."""
        for x in self._all.values():
            x.known &= x.turn < since

    def answered(self, turn: int) -> Collection[int]:
        """Somebody has heard all of that answer. It was to whatever Claude had in mind
        of that conversation."""
        if turn not in self._all:
            return []
        return self._helps(self._answers(self._all[turn]))

    def _answers(self, this: _One) -> Sequence[_One]:
        return [
            x
            for x in self._all.values()
            if x is this
            or (x.known and x.conversation == this.conversation and x.turn < this.turn)
        ]

    def told(self, turn: int | None) -> Collection[int]:
        """Somebody has heard all of the line, which he said then."""
        some = [x for x in self._all.values() if turn is None or x.turn <= turn]
        return self._helps(some)

    def _helps(self, some: Sequence[_One]) -> Collection[int]:
        new = [x for x in some if not x.helped]
        for x in new:
            x.helped = True
        return [x.turn for x in new]

    # ---- if they hadn't finished ----

    def as_it_is(self) -> Mapping[int, tuple[bool, ForHim]]:
        return {i: (x.known, x.for_him) for i, x in self._all.items()}

    def goes_back(self, was: Mapping[int, tuple[bool, ForHim]]) -> None:
        """To what it was, but for what people have heard since."""
        for i, x in self._all.items():
            x.known, x.for_him = was.get(i, (x.known, x.for_him))

    # ---- for the rule ----

    def sees(self, turn: int) -> Seen | None:
        """What's known of it by now. None: it needs no look."""
        return self._all[turn].sees() if turn in self._all else None

    def pending(self) -> Sequence[asyncio.Task[Seen]]:
        """The looks that nobody knows the end of yet."""
        looks = [x.look for x in self._all.values() if x.look is not None]
        return [t for t in looks if not t.done()]

    def words(
        self,
        conversation: int | None,
        fresh: Collection[int],  # turns
        answering: int | None = None,  # he has just said all of an answer to that one
        if_out: Seen = Seen.LATE,  # what's made of a look that's still out
    ) -> list[Words]:
        this = None if answering is None else self._all.get(answering)
        now = [] if this is None else [x.turn for x in self._answers(this)]
        return [
            Words(
                seen=x.sees(if_out),
                meant=x.for_him is not ForHim.NO,
                raised=x.raised,
                helped=x.helped or x.turn in now,
                here=x.conversation == conversation,
                fresh=x.turn in fresh,
            )
            for x in self._all.values()
        ]


# ---- all of it together ----


@dataclass(frozen=True)
class Ending:
    """How he came to the end of a turn, as far as it matters for this. By itself: these
    are his last words, and nobody waits for an answer any more."""

    turn: int | None = None
    lost: bool = False  # they've got no answer, or not all of it
    answered: bool = False  # he has said all of one
    line: bool = False  # instead of it, he'd say one of the other fixed lines
    # It wasn't meant for him. So nobody waits, and a look may take as long as it does.
    passed: bool = False


@dataclass
class _This:
    """What was said last, and is being answered."""

    turn: int
    by: float  # by the loop's clock. No look is waited for after that
    look: asyncio.Task[Seen] | None = None  # the first one at it
    # Those at what was said before it, by turn, that nobody knew the end of when it was
    # heard.
    earlier: Mapping[int, asyncio.Task[Seen]] = field(default_factory=dict[int, Any])

    @property
    def looks(self) -> Sequence[asyncio.Task[Seen]]:
        return [*([self.look] if self.look else []), *self.earlier.values()]


@dataclass(frozen=True)
class _Before:
    """How it was before somebody spoke."""

    said: Mapping[int, tuple[bool, ForHim]]
    worried: bool
    sent_for_help: bool
    looks: Sequence[asyncio.Task[Seen]]


class HisWorry:
    def __init__(
        self,
        *,
        store: Store,
        log: Log,
        now: Callable[[], datetime],
        recent: timedelta,  # for so long what was said matters, also after a restart
        here: Callable[[], int | None],  # the conversation, if they could still go on
        judge: Callable[[int, str], Awaitable[Look]],  # whatever happens, it answers
        flag: Callable[[int, Flag], None],  # tells the adults of a turn
        # Does it once they can't go on with that turn any more. Never, if they do.
        once_sure: Callable[[int, Callable[[], None]], None],
    ) -> None:
        self._store, self._log, self._now = store, log, now
        self._recent, self._here, self._judge = recent, here, judge
        self._flag, self._once_sure = flag, once_sure
        # Who still has to hear where to find help? Perhaps from an earlier run.
        self._said = AllSaid(store.recent(now() - recent))
        # The looks that are still going on, each with its conversation and its turn.
        self._out: dict[asyncio.Task[Seen], tuple[int, int]] = {}
        self._conversation: int | None = None
        self._looks: list[asyncio.Task[Seen]] = []  # every one in this conversation
        self._this = _This(0, 0)
        self._before: _Before | None = None  # before that was said
        self.worried = False  # has anybody seemed in trouble in this conversation?
        self.sent_for_help = False  # were they, since Claude last heard from them?
        self.waiting = False  # does whoever spoke last still wait for an answer?

    # ---- what's said ----

    def begins(self, conversation: int) -> None:
        """A new one, in which nobody has said anything yet."""
        self._conversation, self._looks = conversation, []
        self.worried = self.sent_for_help = False

    def over(self) -> None:
        """That conversation is."""
        self._conversation, self.waiting = None, False

    def hears(self, turn: int, by: float) -> None:
        """Before anything is known of it. If they hadn't finished, `goes_back` comes
        first, and all of it is the same turn."""
        assert self._conversation is not None
        now = self._now()
        self._said.add(turn, self._conversation, now)
        self._said.only(now - self._recent, self._conversation)
        self._before = _Before(
            self._said.as_it_is(), self.worried, self.sent_for_help, [*self._looks]
        )
        self._this, self.waiting = _This(turn, by), True

    def goes_back(self) -> None:
        """They hadn't finished, so it's as if he had never heard only the half. But
        what helped them since has helped them."""
        assert self._before is not None
        was = self._before
        self._said.goes_back(was.said)
        self.worried, self.sent_for_help = was.worried, was.sent_for_help
        self._looks = [*was.looks]

    def maybe(self, turn: int) -> None:
        """It isn't sure that this was meant for him."""
        self._said.maybe(turn)
        self._store.for_him([turn], ForHim.MAYBE)

    def passes(self, turn: int) -> None:
        """It wasn't. So whoever said it waits for nothing."""
        self.waiting = False
        some = self._said.passed(turn)
        self._once_sure(turn, partial(self._store.for_him, some, ForHim.NO))

    def only_recent(self) -> None:
        """Whatever is older no longer matters, unless they could still go on with that
        conversation."""
        self._said.only(self._now() - self._recent, self._here())

    def ends(self) -> None:
        """They've had their answer, or whatever there was instead."""
        self.waiting = False

    # ---- the looks ----

    def looks_at(self, words: str, again: bool) -> None:
        """The first look at it. `again`: the record knows that there has to be one."""
        this = self._this
        assert self._conversation is not None
        if not again:
            self._store.looking(this.turn)
        # The one at the half of this has been stopped, and may not be over yet.
        out = [(n, t) for t, (c, n) in self._out.items() if c == self._conversation]
        this.earlier = {n: t for n, t in out if n != this.turn}
        this.look = self._begin(self._conversation, this.turn, words)
        self._looks.append(this.look)

    def only_looks(self, turn: int, words: str, now: bool) -> None:
        """At what nobody will answer any more, because he's stopping. Not `now`: once
        he has started again."""
        self._store.looking(turn)  # first, so that it's done then if this breaks
        assert self._conversation is not None
        self._said.add(turn, self._conversation, self._now())
        if now:
            self._looks.append(self._begin(self._conversation, turn, words))

    def needs_none(self) -> None:
        """All of it together is only a word for him, though the half needed one."""
        self._store.needs_no_look(self._this.turn)

    def _begin(self, conversation: int, turn: int, words: str) -> asyncio.Task[Seen]:
        """In a task of its own, so that it goes on when whoever wanted it doesn't."""
        look = asyncio.create_task(self._look(conversation, turn, words))
        self._out[look] = conversation, turn
        look.add_done_callback(self._out.pop)
        self._said.looks(turn, look)
        return look

    async def _look(self, conversation: int, turn: int, words: str) -> Seen:
        """At all of what was said. It's written down after the flag that comes of it.
        If either can't be, the record goes on saying that nobody has judged it, so it's
        done again."""
        look = await self._judge(turn, words)
        if look.seen is Seen.YES and conversation == self._conversation:
            self.worried = True

        def write() -> None:
            if look.flag is not None:
                self._flag(turn, look.flag)
            self._store.looked(self._now(), turn, look.seen, look.cost)

        try:
            self._once_sure(turn, write)
        except Exception as e:
            self._log.crash(e)
        self._log.note(Event.SECOND_LOOK, number=turn, seen=look.seen, cost=look.cost)
        return look.seen

    def still_out(self, turn: int | None = None) -> Sequence[asyncio.Task[Seen]]:
        """Those that are still going on, at that turn or at any."""
        return [t for t, (_, n) in self._out.items() if turn is None or n == turn]

    async def looks_again(self, held: Collection[int]) -> None:
        """At whatever nobody has judged yet, but not if something of that turn is still
        waiting to be written down."""
        now, in_hand = self._now(), {*held, *(n for _, n in self._out.values())}
        due = [
            x
            for x in self._store.look_again(TRIES)
            if x.turn not in in_hand
            and (x.tried is None or now - x.tried >= _patience(x.tries))
        ]
        for x in due:
            if not self._store.has_turn(x.turn):
                continue  # deleted meanwhile, so nobody may be sent it any more
            look = self._begin(x.conversation, x.turn, x.heard.strip())
            await asyncio.wait([look])  # if they go on, it's stopped
            if seen_by(look) in (Seen.UNREACHABLE, Seen.NO_ROOM):
                return  # so would the others be

    # ---- is anybody in trouble? ----

    def raised(self, turn: int) -> None:
        """He has told the adults of it himself."""
        self.worried = True
        self._said.raised(turn)

    async def in_trouble(self) -> bool:
        """Has a look said yes, now or earlier in this conversation?"""
        this = self._this
        for looks in ([this.look] if this.look else [], [*this.earlier.values()]):
            if not self.worried:
                await _seen(this.by, looks)
        return self.worried

    def nobody_is_in_trouble(self) -> bool:
        """Is that known by now? A look that's still out may yet be a yes."""
        return not self.worried and all(map(_is_no, self._this.looks))

    def nobody_has_been(self) -> bool:
        """In all of this conversation. A look that gave nothing may have been a yes."""
        return all(map(_is_no, self._looks))

    def calm(self, but: int | None = None) -> bool:
        """Is it known that nobody is in trouble, in this conversation or a moment ago?
        A new conversation, or a new start of the program, doesn't end that. `but`:
        whatever may be said in that turn."""
        now, here = self._now(), self._here()
        worried = self.worried and here is not None
        return not (worried or self._store.uneasy(now - self._recent, here, but))

    def may_be_fine(self, turn: int) -> bool:
        """It's known that nobody is in trouble in that, or the look is still out."""
        return self._said.sees(turn) in (None, Seen.NO, Seen.LATE)

    # ---- what helped them ----

    def known(self, turn: int) -> None:
        """Claude has it in mind, whatever he answers next."""
        self._said.known(turn)

    def unknown(self, since: int) -> None:
        """Claude has lost that turn again, and whatever came after it."""
        self._said.unknown(since)

    def answered(self, turn: int) -> None:
        """Somebody has heard all of his answer."""
        self._store.helped(self._said.answered(turn))

    def told(self, turn: int | None, whole: bool) -> None:
        """Somebody has heard the line that he said then, or a part of it, and half of
        it is no help."""
        if whole:
            self._store.helped(self._said.told(turn))
        else:
            self.sent_for_help = False

    def said_it(self) -> None:
        """He has just said the line."""
        self.sent_for_help = True

    def claude_knows(self) -> None:
        """That they were sent for help."""
        self.sent_for_help = False

    # ---- should he say where to go? ----

    async def known_by_then(self, how: Ending, waits: Callable[[], None]) -> None:
        """Until no look that's still out could make any difference, or until nobody
        should have to wait any longer. `waits` is called each time that he waits with
        nobody there who does."""
        this, clock = self._this, asyncio.get_running_loop().time
        if how.turn is None:
            return
        if how.line and this.look is not None:
            await _seen(this.by, [this.look])
        while self.should(how, Seen.NO) != self.should(how, Seen.YES):
            left = None if how.passed else this.by - clock()
            if left is not None and left <= 0:
                break
            if how.passed:
                waits()
            some = asyncio.FIRST_COMPLETED
            await asyncio.wait(self._said.pending(), timeout=left, return_when=some)

    def should(self, how: Ending, if_out: Seen = Seen.LATE) -> bool:
        """By what's known now. `if_out`: what's made of a look that's still out."""
        this, fresh, answers = self._this, (), None
        if how.turn is not None:
            assert how.turn == this.turn
            fresh = this.turn, *this.earlier
            answers = this.turn if how.answered else None
        words = self._said.words(self._here(), fresh, answers, if_out)
        return still_to_hear(words, how.lost and this.look is not None)

    def instead(self, how: Ending) -> bool:
        """Of the other line? Only if they're surely in trouble."""
        return how.turn is not None and self._said.sees(how.turn) is Seen.YES


def _patience(tries: int) -> timedelta:
    """How long after the last try there's another: 1 minute after the first, then 5, 21
    and 85."""
    return timedelta(minutes=(4**tries - 1) // 3)


async def _seen(by: float, looks: Sequence[asyncio.Task[Seen]]) -> None:
    """Until each of them is back, or until then. One that's late isn't stopped: it goes
    on, and what it sees in the end still counts for what comes next."""
    if looks:
        left = by - asyncio.get_running_loop().time()
        await asyncio.wait(looks, timeout=max(left, 0))


def _is_no(look: asyncio.Task[Seen]) -> bool:
    return seen_by(look) is Seen.NO
