"""Who still has to hear where to find help. This is the only place that decides it.

    still_to_hear(words, lost)    # the rule
    said = AllSaid()              # what everybody has said, and what has become of it
    said.words(...)               # that, as the rule wants it

The mind asks at the end of every turn, however it ended, and before his last words.
Design: agent/README.md, "Somebody in trouble".
"""

import asyncio
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from robin.agent.store import Seen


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


@dataclass
class _One:
    turn: int
    conversation: int
    at: datetime
    look: asyncio.Task[Seen] | None = None
    meant: bool = True
    raised: bool = False
    known: bool = False  # does Claude have it in mind, whatever he answers next?
    helped: bool = False


class AllSaid:
    """Since the program was started. What was said before that is in the record."""

    def __init__(self) -> None:
        self._all: dict[int, _One] = {}  # by turn, in order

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
        if turn in self._all:
            self._all[turn].look = look

    def passed(self, turn: int) -> None:
        self._all[turn].meant = False

    def raised(self, turn: int) -> None:
        self._all[turn].raised = True

    def known(self, turn: int) -> None:
        if turn in self._all:
            self._all[turn].known = True

    def unknown(self) -> None:
        """Claude has lost some of it again."""
        for x in self._all.values():
            x.known = False

    def answered(self, turn: int) -> None:
        """Somebody has heard all of that answer. It was to whatever Claude had in mind
        of that conversation."""
        if turn in self._all:
            for x in self._answers(self._all[turn]):
                x.helped = True

    def _answers(self, this: _One) -> Sequence[_One]:
        return [
            x
            for x in self._all.values()
            if x is this
            or (x.known and x.conversation == this.conversation and x.turn < this.turn)
        ]

    def told(self, turn: int | None) -> None:
        """Somebody has heard all of the line, which he said then."""
        for x in self._all.values():
            x.helped |= turn is None or x.turn <= turn

    # ---- for the rule ----

    def pending(self) -> Sequence[asyncio.Task[Seen]]:
        """The looks that nobody knows the end of yet."""
        looks = [x.look for x in self._all.values() if x.look is not None]
        return [t for t in looks if not t.done()]

    def words(
        self,
        conversation: int | None,
        fresh: Collection[asyncio.Task[Seen] | None],
        answering: int | None = None,  # he has just said all of an answer to that one
        if_out: Seen = Seen.LATE,  # what's made of a look that's still out
    ) -> list[Words]:
        this = None if answering is None else self._all.get(answering)
        now = [] if this is None else [x.turn for x in self._answers(this)]
        return [
            Words(
                seen=None
                if x.look is None
                else x.look.result()
                if x.look.done()
                else if_out,
                meant=x.meant,
                raised=x.raised,
                helped=x.helped or x.turn in now,
                here=x.conversation == conversation,
                fresh=x.look is not None and x.look in fresh,
            )
            for x in self._all.values()
        ]
