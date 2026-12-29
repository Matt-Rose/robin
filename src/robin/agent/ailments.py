"""What's wrong with his body, as far as he may speak of it: `Senses.wrong`, which the
Pi and the interface have found.

    faults = HisFaults(senses, store, now)
    faults.told(calm)       # for Claude, in each turn
    faults.answered(said)   # what they heard of his answer
    faults.all()            # when somebody asks how he is, and for the check
    faults.for_phones()     # what he can't say himself
    faults.repaired()       # once a second: has an adult done anything about them?

**A new one is offered to him once,** when somebody next talks with him, and again only
if it has got worse. Design: agent/README.md, "What he says is wrong with him".
"""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

from robin.agent.store import Store
from robin.between import Fault, Senses

# Off the list for so long, and it's a new one when it comes back. A guess
OVER = timedelta(days=1)
BROKEN = "broken"  # robin.body.faults.Sure
LASTS = timedelta(minutes=2)  # before a phone hears of it: a loose plug isn't news
NOTHING = "Nothing is wrong with you, as far as anybody knows."
ASK = "use `whats_wrong` for all of it, if somebody asks how you are"
# He can't tell anybody himself, if one of these is what he can't do.
_MUTE = re.compile(r"\b(?:hear|listen|speak)\b")


def _how_bad(f: Fault) -> int:
    return 2 * (f.sure == BROKEN) + bool(f.cannot)


class HisFaults:
    def __init__(
        self, senses: Senses | None, store: Store, now: Callable[[], datetime]
    ) -> None:
        self._senses, self._store, self._now = senses, store, now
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
            worst = {_key(f): _how_bad(f) for f in offered}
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
        """A name and the words, for each body that can't hear or can't speak. One
        message a day for each, however many of its parts have gone. Ask every minute:
        that's also how he knows when something has gone off the list."""
        wrong, now = self._wrong(), self._now()
        self._store.mentioned(now, now - OVER, wrong)  # which of them have gone?
        mute = [
            f
            for f in wrong
            if f.sure == BROKEN and _MUTE.search(f.cannot) and now - f.since >= LASTS
        ]
        found: list[tuple[str, str]] = []
        for body in sorted({f.body for f in mute}):
            some = sorted((f for f in mute if f.body == body), key=_key)
            says = [f"{_where(f)}: {f.seen}. He can't {f.cannot}" for f in some]
            name = f"{body} can't say what's wrong {now:%Y-%m-%d}"
            found.append((name, f"Something is wrong with {body}. {'; '.join(says)}."))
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


def _key(f: Fault) -> tuple[str, str, str]:
    return f.body, f.part, f.side


def _where(f: Fault) -> str:
    return f"{f.part} ({f.side})" if f.side else f.part
