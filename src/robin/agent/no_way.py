"""While he sees no way to where he's going, and is looking for one: what he's told of
it, and when he may say something of it by himself. It can take five minutes, and
whoever sent him would think that he's stuck.

    no_way = NoWay(now)
    no_way.begins()             # he has set off, or is to
    no_way.went(going.search)   # each Going that he's on his way with
    no_way.facts()              # how it is, for whichever Claude is told
    no_way.told()               # and now he has been
    no_way.due                  # may he be asked to say something of it by himself?
    no_way.asks()               # he is, and until this he isn't asked again:
    no_way.answered()           # he has said it all, or somebody spoke first
    no_way.settled(news, at)    # it's no news any more, and then says(words) for each
    no_way.ends()               # he's there, or isn't going any more

**It only counts and remembers.** Whether anybody is speaking, is in trouble or is
asleep is for mind.py to ask, and remark.py does the asking. What he says changes
nothing of how he drives. Design: agent/README.md, "While he sees no way".
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from robin.between import Ahead, Search, Trying

# All guesses. Together they bound what one search costs, to about 10 cents.
GAP = timedelta(seconds=20)  # from one time that he's asked, or told, to the next
MOST = 6  # times that he's asked on one trip
STILL = timedelta(seconds=60)  # that he has known it all, and he's only still at it

NO_WAY = (
    "you're on your way, but for now you see no way to get there, so you're looking "
    "for one"
)
A_WAY_AGAIN = (
    "you're on your way. For a while you saw no way to get there, and now you see one "
    "again"
)
NOW = {
    Trying.WAITS: "you're waiting a little, in case it clears",
    Trying.MOVES: "you're going back or on a little, to look again from there",
    Trying.LOOKS: "you're going up to something, to see whether you fit under it or "
    "through it",
}
BEFORE = {
    Trying.WAITS: "you waited a little",
    Trying.MOVES: "you went back or on a little, to look again from there",
    Trying.LOOKS: "you went up to something, to see whether you fit under it or "
    "through it",
}
AHEAD = {
    Ahead.LOW: "something low, and you can't tell what it is",
    Ahead.SOMETHING: "something, and you can't tell what it is",
}


@dataclass(frozen=True)
class Known:
    """What he has been told of it. It goes back, if that was for an answer that nobody
    will hear because they went on."""

    trip: int
    news: int = 0  # up to which
    # Whether whoever is there has heard that there's none, so "a way again" is news.
    no_way: bool = False
    at: datetime | None = None  # when he was last told anything of it
    hushed: bool = False  # told to be quiet, he says no more of it on this trip


class NoWay:
    def __init__(self, now: Callable[[], datetime]) -> None:
        self._now = now
        self.news = 0  # how many changes there have been, over all trips
        self._going = False
        self._known = Known(0)
        self._is: Search | None = None
        self._at = now()  # when that came
        self._tried: list[Trying] = []  # since he last saw a way, each of them once
        self._asked: list[datetime] = []  # when, on this trip
        self._answering = False  # is he thinking of it by himself, or saying it?
        # By himself, on this trip. And had people heard before it that there was none?
        self._said: list[tuple[str, bool]] = []

    # ---- how it goes ----

    def begins(self) -> None:
        self._known = Known(self._known.trip + 1, self.news)
        self._going, self._is = True, None
        self._tried, self._asked, self._said = [], [], []

    def went(self, search: Search | None) -> None:
        now = self._now()
        if search is None:
            # Whoever hasn't heard that there was none needn't hear that there's one.
            self.news += self._is is not None
            self._is, self._at, self._tried = None, now, []
            return
        if search.trying not in self._tried:
            self._tried.append(search.trying)
            self.news += 1
        self._is, self._at = search, now

    def ends(self) -> None:
        self._going, self._is = False, None

    # ---- what he's told ----

    def facts(self) -> Mapping[str, str]:
        """Beside where he's going. Once that's over it's only what he said."""
        said = " ".join(words for words, _ in self._said)
        facts = {"you_said": said} if said else {}
        if not self._going:
            return facts
        if self._is is None:
            return {**({"how": A_WAY_AGAIN} if self._known.no_way else {}), **facts}
        since = self._is.seconds + (self._now() - self._at).total_seconds()
        before = [BEFORE[x] for x in self._tried if x is not self._is.trying]
        return {
            "how": NO_WAY,
            "for": _about(since),
            "trying_now": NOW[self._is.trying],
            **({"tried_before": "; ".join(before)} if before else {}),
            **({"in_front_of_you": AHEAD[self._is.ahead]} if self._is.ahead else {}),
            **facts,
        }

    def told(self) -> None:
        """He has been given the facts, for an answer to somebody."""
        if self._going and (self._is is not None or self._known.no_way):
            no_way, now = self._is is not None, self._now()
            self._known = replace(self._known, news=self.news, no_way=no_way, at=now)

    @property
    def known(self) -> Known:
        return self._known

    def not_told(self, was: Known) -> None:
        """Nobody will hear that answer. Unless it was for another trip, it's as it was
        before it."""
        if was.trip == self._known.trip:
            self._known = was

    # ---- what he says by himself ----

    @property
    def due(self) -> bool:
        """Is there anything worth asking him about, and hasn't he been asked too often
        or too lately?"""
        known, now = self._known, self._now()
        if not self._going or known.hushed or self._answering:
            return False
        if len(self._asked) >= MOST:
            return False
        if any(now - at < GAP for at in (*self._asked[-1:], known.at) if at):
            return False
        if self._is is None:
            return known.no_way and self.news > known.news
        # His legs say the same again while he's still at it. If they've said nothing
        # since he was told, nobody knows.
        still = known.at and self._at > known.at and now - known.at >= STILL
        return self.news > known.news or bool(still)

    def asks(self) -> datetime:
        """It counts from now, whatever comes of it."""
        self._answering = True
        self._asked.append(self._now())
        return self._asked[-1]

    def answered(self) -> None:
        """Not one word more comes of it."""
        self._answering = False

    @property
    def situation(self) -> tuple[int, bool]:
        """If this has changed since he was asked, what he answers is no longer so. That
        he's trying something else by now doesn't matter."""
        return self._known.trip if self._going else -1, self._is is None

    def settled(self, news: int, at: datetime) -> None:
        """He was asked at that time, with so many changes, and it's no news any more,
        whether or not he says anything."""
        self._known = replace(self._known, news=news, at=at)

    def says(self, words: str) -> None:
        self._said.append((words, self._known.no_way))
        self._known = replace(self._known, no_way=self._is is not None)

    def not_heard(self, words: str) -> None:
        """So nobody knows it from him. If he has said the same twice it's the last one:
        his mouth never has more than one of these."""
        for i, (said, no_way) in reversed([*enumerate(self._said)]):
            if said == words:
                del self._said[i]
                self._known = replace(self._known, no_way=no_way)
                return

    def hush(self) -> None:
        self._known = replace(self._known, hushed=True)


def _about(seconds: float) -> str:
    """Roughly, because he says it aloud, and it's already later by then."""
    if seconds < 20:
        return "a few seconds"
    if seconds < 45:
        return "about half a minute"
    minutes = round(seconds / 60)
    return "about a minute" if minutes <= 1 else f"about {minutes} minutes"
