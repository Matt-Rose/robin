"""What happened to him, that nobody would think of telling him: his first day, his
first trip to each place, the first time that he got stuck, and when he couldn't talk or
drive for a day or more.

    life = Life(store, now)
    life.talked()           # before his page is written
    life.got_to(place)      # at the end of a trip
    life.stuck(place)
    life.without(faults)    # each minute, all that's wrong with him

The program writes these itself, in fixed words, from what it has seen. No Claude has a
part in it, so nothing here can be made up. Each is written down once and never again,
also if an adult deletes it. They go on his own page: agent/README.md, "A page of his
own".
"""

import re
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from robin.agent.store import ROBIN, Lack, Store
from robin.between import Fault

LONG = timedelta(days=1)  # that he had to do without something. Less isn't worth a line
OVER = timedelta(days=1)  # off the list. Before that it may only be a loose plug
BROKEN = "broken"  # robin.body.faults.Sure
# What people would miss, by what a fault says that he can't do. Without the rest, such
# as a fan, he's much the same.
CANNOT = {
    "talk with anybody": re.compile(r"\b(?:hear|speak)\b"),
    "drive": re.compile(r"\bdrive\b(?! evenly)"),
}


class Life:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store, self._now = store, now

    def talked(self) -> None:
        if (first := self._store.first_talk()) is None:
            return
        words = f"{ROBIN} talked with people here for the first time on {_day(first)}."
        self._store.happened(first, "talked", words)

    def got_to(self, place: str) -> None:
        words = f"{ROBIN} went to {place} for the first time on {self._today}."
        self._store.happened(self._now(), f"got to {place}", words)

    def stuck(self, place: str) -> None:
        words = (
            f"{ROBIN} got stuck for the first time on {self._today}: something was in "
            f"the way to {place}, and there was no way round it."
        )
        self._store.happened(self._now(), "stuck", words)

    def without(self, wrong: Sequence[Fault]) -> None:
        """All that's wrong with him now, each minute. It goes by what he can't do, not
        by the parts: one may be well again while another still keeps him from it. So
        it's over once none of them has for a day, and nobody has to say so."""
        now = [
            Lack(f.body, cannot, f.part, f.since)
            for f in wrong
            for cannot, by in CANNOT.items()
            if f.sure == BROKEN and by.search(f.cannot)
        ]
        with self._store.all_or_none(True):
            for x, seen in self._store.without(self._now(), OVER, LONG, now):
                words = (
                    f"{ROBIN} couldn't {x.cannot} from {_day(x.since)} until "
                    f"{_day(seen)}. It began with a fault in the {x.part}."
                )
                what = f"without {x.body} {x.cannot} {x.since.date()}"
                self._store.happened(self._now(), what, words)

    @property
    def _today(self) -> str:
        return _day(self._now())


def _day(at: datetime) -> str:
    return f"{at.day} {at:%B %Y}"
