"""The spending cap. Nothing is asked of Claude without room for the most that it could
cost, and that much counts as spent until the real figure is known. Design:
agent/README.md, "What it costs"."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import datetime

from robin.agent.store import Store

KEPT = 0.05  # of each cap. Only the second look may spend it


class NoRoom(Exception):
    """Spending this could go over the cap."""


class Bill:
    """What one turn costs. Each request is on it from the start, at its worst, so that
    one that never finishes is paid for too."""

    def __init__(self, number: int, held: float) -> None:
        self.number, self.held = number, held
        self.dollars = 0.0

    def begin(self, most: float) -> None:
        self.dollars += most

    def know(self, most: float, dollars: float) -> None:
        """Something that was begun has turned out to cost this."""
        self.dollars += dollars - most


class Purse:
    def __init__(
        self,
        store: Store,
        now: Callable[[], datetime],
        day: float,
        month: float,
        run: float | None = None,  # for this run of the program alone
    ) -> None:
        self._store, self._now = store, now
        self._day, self._month, self._run = day, month, run
        self.spent = 0.0  # in this run

    def room(self, dollars: float, for_look: bool = False) -> bool:
        """For the second look there's all that's left of the cap. For anything else a
        little less, so that somebody in trouble is noticed after he has stopped."""
        part = 1 if for_look else 1 - KEPT
        today = self._now().date().isoformat()
        return (
            self._store.spent(today) + dollars <= self._day * part
            and self._store.spent(today[:7]) + dollars <= self._month * part
            and (self._run is None or self.spent + dollars <= self._run * part)
        )

    @contextmanager
    def hold(self, most: float, for_look: bool = False) -> Generator[Bill]:
        """Room for something that may cost `most`. In the end it's what's on the bill
        that counts."""
        if not self.room(most, for_look):
            raise NoRoom
        bill = Bill(self._store.spend(self._now(), most), most)
        self.spent += most
        try:
            yield bill
        finally:
            self._store.settle(bill.number, bill.dollars)
            self.spent += bill.dollars - bill.held

    def more(self, bill: Bill, dollars: float) -> bool:
        """The turn needs more than was held for it. Is there room?"""
        if not self.room(dollars):
            return False
        bill.held += dollars
        self.spent += dollars
        self._store.settle(bill.number, bill.held, known=False)
        return True
