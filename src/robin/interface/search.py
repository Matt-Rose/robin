"""While he sees no way: since when, what he's trying, and what's ahead of him. The mind
is told, so that whoever sent him hears it (order 88). It changes nothing of how he
drives."""

from robin.between import Ahead, Search, Trying

FAILS = 2  # tries running without a way. Somebody in a doorway isn't a search
HOLDS = 2.0  # s that there has to be a way, before he believes it
# s before the same thing is told once more. He waits and moves by turns, every 4 s
AGAIN = 30.0


class Looking:
    """For one trip."""

    def __init__(self) -> None:
        self._fails, self._first = 0, 0.0
        self._since: float | None = None  # None: he isn't looking for one
        self._way: float | None = None  # since when there is one
        self._trying = Trying.WAITS
        self._ahead: Ahead | None = None
        self._told: dict[Trying, tuple[float, Ahead | None]] = {}

    def no_way(self, now: float) -> None:
        self._way = None
        if not self._fails:
            self._first = now
        self._fails += 1
        if self._fails >= FAILS and self._since is None:
            self._since = self._first

    def way(self, now: float, doubted: bool) -> None:
        """`doubted`: it leads through somewhere that he doesn't know to be open. He
        only gets one like that when there's no other, and goes there to look."""
        if doubted:
            if self._since is None:
                self._since = self._first if self._fails else now
            self._way, self._trying = None, Trying.LOOKS
        elif self._way is None:
            self._way = now
        self._fails = 0

    def tries(self, what: Trying) -> None:
        self._trying = what

    @property
    def on(self) -> bool:
        return self._since is not None

    def stands(self, ahead: Ahead | None) -> None:
        self._ahead = ahead

    def news(self, now: float) -> tuple[bool, Search | None]:
        """Is there anything to tell since it was last asked? And how it is."""
        if self._way is not None and now - self._way >= HOLDS:
            self._since = None
        if self._since is None:
            was, self._told = self._told, {}
            return bool(was), None
        trying, ahead = self._trying, self._ahead
        if trying in self._told:
            when, saw = self._told[trying]
            # What he sees changes as he turns, so that's news only once.
            if now - when < AGAIN and (saw or not ahead):
                return False, None
        self._told[trying] = now, ahead
        return True, Search(trying, now - self._since, ahead)
