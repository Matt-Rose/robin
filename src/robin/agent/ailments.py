"""What's wrong with his body, as far as he may speak of it: `Senses.wrong`, which the
Pi and the interface have found.

    faults = HisFaults(senses, store, now, quiet)
    faults.told(calm)       # for Claude, in each turn
    faults.answered(said)   # what they heard of his answer
    faults.all()            # when somebody asks how he is, and for the check
    faults.for_phones()     # what he can't say himself
    faults.repaired()       # once a second: has an adult done anything about them?

**A new one is offered to him once,** when somebody next talks with him, and again only
if it has got worse. Design: agent/README.md, "What he says is wrong with him".
"""

import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime, timedelta

from robin.agent.life import BROKEN, Life
from robin.agent.private import Quiet
from robin.agent.store import Store
from robin.between import Fault, Senses

# What some of his parts share goes on the list by one name while all of them are gone.
# These are the ones that a phone would hear of by themselves: what's always among them,
# and what may be. robin.body.faults has all of it, but that writes files, so his mind
# may not import it. A test compares the two.
SHARED = {
    "USB": (("microphones",), ("microphones' ribbon",)),
    "5 V supply": (("head",), ()),
}
# Off the list for so long, and it's a new one when it comes back. A guess
OVER = timedelta(days=1)
LASTS = timedelta(minutes=2)  # before a phone hears of it: a loose plug isn't news
DAILY = timedelta(days=1)  # and then again, but not at night
# After so long without a message it isn't "again". A quiet night never makes it that.
ANEW = timedelta(days=2)
NOTHING = "Nothing is wrong with you, as far as anybody knows."
ASK = "use `whats_wrong` for all of it, if somebody asks how you are"
# He can't tell anybody himself, if one of these is what he can't do.
_MUTE = re.compile(r"\b(?:hear|listen|speak)\b")


def _how_bad(f: Fault) -> int:
    return 2 * (f.sure == BROKEN) + bool(f.cannot)


class HisFaults:
    def __init__(
        self,
        senses: Senses | None,
        store: Store,
        now: Callable[[], datetime],
        quiet: Quiet,
    ) -> None:
        self._senses, self._store, self._now = senses, store, now
        self._quiet, self._life = quiet, Life(store, now)
        self._offered: Sequence[Fault] = ()  # with this turn

    def _wrong(self) -> Sequence[Fault]:
        return self._senses.wrong() if self._senses else ()

    def all(self) -> Sequence[Mapping[str, str]]:
        return [self._plain(f) for f in self._wrong()]

    def told(self, may_say_so: bool) -> Mapping[str, object]:
        """Nothing, if there's nothing. `may_say_so`: is this a moment for him to bring
        it up himself?"""
        wrong, now = self._wrong(), self._now()
        mentioned = self._store.mentioned(now, now - OVER, wrong)
        new = [f for f in wrong if _how_bad(f) > mentioned.get(_key(f), -1)]
        self._offered = new if may_say_so else ()
        if not wrong:
            return {}
        told: dict[str, object] = {"how_many": len(wrong), "all_of_it": ASK}
        if self._offered:
            told["mention"] = [self._plain(f) for f in self._offered]
        return told

    def answered(self, said: Sequence[str]) -> None:
        """If they heard anything of an answer, those that he was offered with it don't
        come again, whether or not he chose to speak of them."""
        offered, self._offered = self._offered, ()
        if said and offered:
            worst: dict[tuple[str, str, str], int] = {}
            for f in offered:  # one part may be there twice, with two things wrong
                worst[_key(f)] = max(_how_bad(f), worst.get(_key(f), 0))
            self._store.mention(self._now(), worst)

    def repaired(self) -> None:
        """Passes on all that an adult has done about them on the page. What's still
        wrong stays on the list."""
        while self._senses and (done := self._store.next_repair()):
            body, what = done
            if body is None:
                self._senses.let_in(what)
            else:
                self._senses.mended(body, what)

    def for_phones(self) -> Sequence[tuple[str, str]]:
        """A name and the words, for each body that can't hear or can't speak, however
        many of its parts have gone: at once, and then every day until it's mended, but
        those not in quiet hours. It goes by which of them each message was about, so
        one that comes and goes is only news once a day, whatever its name is by then.
        Ask every minute: that's also how he knows when something has gone off the
        list."""
        wrong, now = self._wrong(), self._now()
        self._store.mentioned(now, now - OVER, wrong)  # which of them have gone?
        if self._senses:  # or nobody has looked: he's only being typed to
            self._life.without(wrong)
        mute = [
            f
            for f in wrong
            if f.sure == BROKEN and _MUTE.search(f.cannot) and now - f.since >= LASTS
        ]
        found: list[tuple[str, str]] = []
        for body in sorted({f.body for f in mute}):
            name = f"{body} can't say what's wrong"
            some = sorted((f for f in mute if f.body == body), key=_key)
            told: dict[str, datetime] = {}  # when there was last a message about each
            for at, about in self._store.news_about(name, now - ANEW):
                told |= dict.fromkeys(about, at)
            by_day = not self._quiet.now(now.time())
            there = {f.part for f in wrong if f.body == body}
            last = [_told(f, told, there) for f in some]
            if not any(x is None or (by_day and now - x >= DAILY) for x in last):
                continue
            says = [f"{_where(f)}: {f.seen}. He can't {f.cannot}" for f in some]
            words = f"Something is wrong with {body}. {'; '.join(says)}."
            about = json.dumps([_where(f) for f in some])
            found.append((f"{name} {now.isoformat()} {about}", words))
        return found

    def _plain(self, f: Fault) -> Mapping[str, str]:
        days = (self._now().date() - f.since.date()).days
        since = f"{f.since:%A %d %B}" if days > 1 else ("today", "yesterday")[days > 0]
        return {
            "part": _where(f),
            "which_body": f.body,
            "what_is_seen": f.seen,
            "how_sure": f.sure,
            "since": since,
            **({"so_you_cannot": f.cannot} if f.cannot else {}),
        }


def _told(
    f: Fault, told: Mapping[str, datetime], there: Collection[str]
) -> datetime | None:
    """When was there last a message about that, under any name? Everything on his USB
    is one fault while all of it is gone, and several once one of them is back. Whatever
    is on the list beside it isn't its doing. None: never, or it was well since."""
    if _where(f) in told:
        return told[_where(f)]
    for name, (always, perhaps) in SHARED.items():
        if name == f.part and all(x in told for x in always):
            return min(told[x] for x in always)
        if f.part in (*always, *perhaps) and name in told and name not in there:
            if f.since <= told[name]:
                return told[name]
    return None


def _key(f: Fault) -> tuple[str, str, str]:
    return f.body, f.part, f.side


def _where(f: Fault) -> str:
    return f"{f.part} ({f.side})" if f.side else f.part
