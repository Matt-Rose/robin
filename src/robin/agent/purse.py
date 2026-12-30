"""The spending cap. Nothing is asked of Claude without room for the most that it could
cost, and that much counts as spent until the real figure is known. Design:
agent/README.md, "What it costs"."""

from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from datetime import datetime
from enum import StrEnum

from robin.agent.store import Store
from robin.between import ALOUD, QUIET

KEPT = 0.05  # of each cap. Only the second look may spend it
WARN = 0.8  # of a cap: from there on the adults are told


class Cap(StrEnum):
    DAY = "day"
    MONTH = "month"
    RUN = "run"  # one run of the program


class NoRoom(Exception):
    """Spending this could go over that cap."""

    def __init__(self, cap: Cap) -> None:
        super().__init__(cap)
        self.cap = cap


class Bill:
    """What one turn costs. Each request is on it from the start, at its worst, so that
    one that never finishes is paid for too."""

    def __init__(self, number: int, held: float) -> None:
        self.number, self.held = number, held
        self.dollars = 0.0
        self.settled = False  # is the turn over?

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
        return self._over(dollars, for_look) is None

    def _over(self, dollars: float, for_look: bool) -> Cap | None:
        """For the second look there's all that's left of the cap. For anything else a
        little less, so that somebody in trouble is noticed after he has stopped."""
        part = 1 if for_look else 1 - KEPT
        for cap, days, most in self._caps():
            if self._store.spent(days) + dollars > most * part:
                return cap
        if self._run is not None and self.spent + dollars > self._run * part:
            return Cap.RUN
        return None

    def _caps(self) -> Sequence[tuple[Cap, str, float]]:
        today = self._now().date().isoformat()
        return (Cap.MONTH, today[:7], self._month), (Cap.DAY, today, self._day)

    def news(self, out: Cap | None = None) -> Sequence[tuple[str, str, int]]:
        """What the adults should hear about the money: a name that's the same however
        often it's asked, for as long as the cap is, the words, and how loud. `out`: he
        had to stop because of it, and one run's cap is no news to whoever chose it."""
        found: list[tuple[str, str, int]] = []
        for cap, days, most in self._caps():
            if self._store.spent(days) >= most * WARN:
                words = f"Robin has spent {WARN:.0%} of what he may in a {cap}."
                found.append((f"{WARN:.0%} of ${most} in {days}", words, QUIET))
            if cap is out:
                words = f"Robin can't answer: he has spent what he may in a {cap}."
                found.append((f"all of ${most} in {days}", words, ALOUD))
        return found

    @contextmanager
    def hold(self, most: float, for_look: bool = False) -> Generator[Bill]:
        """Room for something that may cost `most`. In the end it's what's on the bill
        that counts."""
        over = self._over(most, for_look)
        if over is not None:
            raise NoRoom(over)
        bill = Bill(self._store.spend(self._now(), most), most)
        self.spent += most
        try:
            yield bill
        finally:
            self._store.settle(bill.number, bill.dollars)
            self.spent += bill.dollars - bill.held
            bill.settled = True

    def knows(self, bill: Bill, most: float, dollars: float) -> None:
        """What something on it has cost, also if that's only known once the turn is
        over."""
        bill.know(most, dollars)
        if bill.settled:
            self._store.settle(bill.number, bill.dollars)
            self.spent += dollars - most

    def more(self, bill: Bill, dollars: float) -> bool:
        """The turn needs more than was held for it. Is there room?"""
        try:
            self.need(bill, dollars)
        except NoRoom:
            return False
        return True

    def need(self, bill: Bill, dollars: float) -> None:
        """The same, where he can't go on without it."""
        over = self._over(dollars, for_look=False)
        if over is not None:
            raise NoRoom(over)
        bill.held += dollars
        self.spent += dollars
        self._store.settle(bill.number, bill.held, known=False)
