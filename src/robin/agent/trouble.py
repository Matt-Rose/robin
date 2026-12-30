"""Who still has to hear where to find help. This is the only place that decides it.

    still_to_hear(words, lost)    # the rule
    said = AllSaid(recent)        # what everybody has said, and what has become of it
    said.words(...)               # that, as the rule wants it

The mind asks at the end of every turn, however it ended, and before his last words.
Design: agent/README.md, "Somebody in trouble".
"""

import asyncio
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from robin.agent.store import ForHim, Recent, Seen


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
