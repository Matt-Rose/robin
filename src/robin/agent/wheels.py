"""Where he goes: to a place, or to something that he has seen, when somebody asks him
to, or an adult sends him from their page. What the tools `go` and `go_to_seen` give
him, the words that stop him, and what he says of it by himself. While he sees
no way there, no_way.py has what he's told and may say.

    wheels = HisWheels(legs, store, now)
    if wheels.stopped_by("Stop!"): ...          # he has, before this returns
    wheels.go("the kitchen")                    # what Claude gets for the tool
    wheels.go_to_seen("the red chair", found)    # and for the other
    wheels.went(going)                          # each time that something changes
    wheels.wished()                             # once a second: has an adult sent him?

Anybody may ask, a child too, and anybody can stop him. Whether he may drive at all is
an adult's to say, on their page, and it's the body that keeps to it. Design:
agent/README.md, "Going to a place".
"""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

from robin.agent.bearings import way, where
from robin.agent.life import Life
from robin.agent.no_way import Known, NoWay
from robin.agent.sight import GONE, Found
from robin.agent.store import Store
from robin.between import Going, Legs, Why

FRESH = timedelta(seconds=30)  # an adult's request is good for this long. A guess
OFF, THERE, PART = "off", "there", "part"  # besides those of Why
# These stop him whatever else is said with them, while he's on his way. One too many
# only means that he has to be asked again.
_STOP = re.compile(
    r"\b(?:stop|halt|freeze|whoa|wait|hold on|stand still|"
    r"stay (?:there|here|put|where you are)|"
    r"(?:don't|do not) (?:move|go|come)|no further|not so (?:fast|close))\b"
)
# Before he has set off, these call him off as well: that costs nobody more than asking
# again. On his way they don't, because there he'd stop at every other word.
_CALLS_OFF = re.compile(
    r"^\W*(?:no|nope|don't|do not|stay|cancel)\b|"
    r"\b(?:go away|keep away|get (?:away|back|off)|never ?mind|not now|not you|"
    r"stay (?:back|away)|leave (?:me|us|him|her|them|it) (?:alone|be)|cancel that|"
    r"forget it|(?:don't|do not) (?:want|bother|drive|you dare)|"
    r"please (?:don't|do not))\b"
)
# However whoever wrote it down spelt it: what he hears is.
HIS_NAME = "rob[iy]n"
# What his hearing often makes of a short "stop", "halt" or "wait", said by itself: 35
# voices, 1 Jan 2027. On his way they stop him, if there's nothing more to it.
_MISHEARD = re.compile(
    rf"\W*(?:{HIS_NAME}\W+)?"
    r"(?:(?:stock|stob|stomp|stopped|stoke|storm|stove|stall|star|"
    r"hold|held on|hald|hall|hull|wade|wades)\b(?: it\b)?\W*)+"
    rf"(?:{HIS_NAME}\W*)?"
)
# And with nothing but these there's nothing to answer.
_ONLY = re.compile(
    rf"(?:\W|\b(?:{HIS_NAME}|no|now|right|please|there|here|stop|halt|freeze|whoa|wait|hold|"
    r"on|stand|still|stay|put|don't|do|not|move|moving|driving|going|go|come|it|oi|hey)\b)+"
)


def only_stops(words: str) -> bool:
    """Is that all that they said?"""
    plain = _plain(words)
    return bool(_STOP.search(plain) and _ONLY.fullmatch(plain))


def may_mean_stop(words: str) -> bool:
    """Or what his hearing makes of it, or "never mind". Only for before he sets off."""
    plain = _plain(words)
    said = _STOP.search(plain) or _CALLS_OFF.search(plain)
    return bool(said or _MISHEARD.fullmatch(plain))


def _plain(words: str) -> str:
    return words.casefold().replace("’", "'")


WHY = {
    Why.NO_MAP: "you've no map of this floor, so you don't know any places on it. An "
    "adult makes one",
    Why.LOST: "you don't know where you are. An adult can show you on their page",
    Why.NOT_ALLOWED: "no adult has allowed you to drive. They do that on their page",
    Why.BATTERY: "your battery is too low for driving",
    Why.STOPPED: "something stopped you, and an adult has to look before you may go on",
    Why.IN_THE_WAY: "something was in the way, and you couldn't get round it",
    Why.TOLD: "somebody told you to stop",
    Why.CALLED: "somebody called your name, so you stopped to listen",
    Why.PAGE: "an adult stopped you from their page",
    Why.BUTTON: "somebody pressed the button on your back",
    Why.BROKEN: "a part that you need for driving isn't working",
    Why.CUT_OFF: "you lost the connection to your body for a moment, so you aren't "
    "going any further. Somebody can ask you again",
    Why.UNPLACED: "you can't tell where on the floor that is",
    Why.MARKED: "an adult has marked that floor, and you may not go there",
    Why.OFF_MAP: "that's outside what you know of this floor",
    Why.MOVED: "somebody has moved you since you took that picture",
}
GOES = (
    "You'll go. It may take a quarter of a minute before you set off, because you look "
    "round first to see where you are. Say in a few words that you will. The program "
    "says when you set off and when you're there, so don't say that you are."
)
GAVE_UP = (
    "you didn't get there: you couldn't talk any more just then, so you stopped by "
    "yourself"
)
LATE = "You can't: somebody has stopped you since. They can ask you again."
SEEN = "something that he has seen"  # for the check, which goes by the program's words
NOWHERE = "There's no such place. Only the ones that this tool names."
# He says nothing by himself of these: whoever did it knows.
SILENT = Why.CALLED, Why.PAGE, Why.BUTTON


# How it is, whether he has been told that, what he still has to say of it himself, and
# what he knows of seeing no way.
type Untold = tuple[Mapping[str, str], bool, str, Known]


class HisWheels:
    def __init__(self, legs: Legs | None, store: Store, now: Callable[[], datetime]):
        self._legs, self._store, self._now = legs, store, now
        self._to = ""  # where he's going
        self._last: Mapping[str, str] = {}  # how it is with that, for Claude
        self._told = True  # has Claude been told that?
        self.due = ""  # what he has to say of it by himself, by its name in says.toml
        self.no_way, self._life = NoWay(now), Life(store, now)
        self._stopped = now()  # when he last was. Nobody's wish outlives that
        self._by_hand = self._stopped  # and when with the page or the button
        self._gave_up = False

    def places(self) -> Sequence[str]:
        return self._legs.places() if self._legs else ()

    @property
    def on_a_map(self) -> bool:
        """Without one he can't go to anything, seen or named."""
        return self._legs is not None and self._legs.cant() is not Why.NO_MAP

    def cant(self) -> str:
        """Why he can't go anywhere now, as Claude is told it. Nothing: he can."""
        why = self._legs.cant() if self._legs else Why.NO_MAP
        return f"You can't: {WHY[why]}." if why else ""

    def where(self) -> Sequence[str]:
        """Where he is, by the places near him. Nothing, if he doesn't know."""
        return where(self._legs.where()) if self._legs else ()

    def stopped_since(self, then: datetime) -> bool:
        """With the page or the button. Words that stop him wait for their turn, so
        hush.py knows of those."""
        return self._by_hand > then

    def gives_up(self) -> None:
        """He can't say any more what he's doing, so he doesn't do it."""
        if self._legs and self._to:
            self._gave_up = True
            self._legs.stop()

    def by_the_program(self, told: Mapping[str, str]) -> Mapping[str, str]:
        """The same for the check, without the words that Claude has for something in a
        picture. Nobody but Claude vouches for those."""
        if not told or self._named(told["to"]):
            return told
        return {**told, "to": SEEN}

    # ---- when somebody asks him ----

    def go(self, place: str) -> str:
        """What Claude gets for it."""
        assert self._legs
        try:
            why = self._legs.go(place)
        except KeyError:
            return NOWHERE
        return self._goes(why, place)

    def go_to_seen(self, what: str, found: Found) -> str:
        """The same, for something in a picture."""
        assert self._legs
        at = found.at
        try:
            why = self._legs.go_to(found.picture, at.x, at.y, what, at.floor)
        except KeyError:
            return GONE
        return self._goes(why, what)

    def _goes(self, why: Why | None, to: str) -> str:
        if why is not None:
            return f"You can't: {WHY[why]}."
        self._sets_off(to)
        return GOES

    def stopped_by(self, words: str) -> tuple[bool, bool]:
        """The program's own rule, for whoever says it: no Claude, and no label. Did
        that stop him, and was it all that they said?"""
        if self._legs is None:
            return False, False
        if not _STOP.search(_plain(words)):
            return self._may_have_meant_stop(words), False
        going, only = bool(self._to), only_stops(words)
        if going or only:
            self._legs.stop()  # and then an adult's wish has gone too
        return going, only

    def _may_have_meant_stop(self, words: str) -> bool:
        """Then he stands still, and Claude gets the words as they were heard."""
        misheard = bool(self._to and _MISHEARD.fullmatch(_plain(words)))
        if misheard and self._legs:
            self._legs.stop()
        return misheard

    # ---- when an adult sends him ----

    def wished(self) -> Why | None:
        """Does what an adult asked for on the page, if it's still fresh, and nobody has
        stopped him since."""
        if self._legs is None:
            return None  # it's for whichever program has them, and stays there
        wish = self._store.next_wish()
        if wish is None:
            return None
        at, place = wish
        if at <= self._stopped or self._now() - at > FRESH:
            return None
        try:
            why = self._legs.go(place)
        except KeyError:  # it has gone from the map since
            return None
        if why is None:
            self._sets_off(place)
        else:
            self.no_way.begins()  # and what he said on the last trip is no news now
            self.no_way.ends()
            self._is(place, WHY[why], why.name.lower())
        return why

    # ---- how it goes ----

    def _sets_off(self, place: str) -> None:
        self._to, self._gave_up = place, False
        self._last, self._told, self.due = {"to": place, "how": LOOKS_ROUND}, True, ""
        self.no_way.begins()

    def _is(self, place: str, how: str, due: str) -> None:
        self._last, self._told, self.due = {"to": place, "how": how}, False, due

    def went(self, going: Going) -> None:
        if going.why is not None or going.there:
            self.no_way.ends()
        if going.why is not None:
            self._to, self._stopped = "", self._now()
            if going.why in (Why.PAGE, Why.BUTTON):
                self._by_hand = self._stopped
            gave_up, self._gave_up = self._gave_up and going.why is Why.TOLD, False
            if going.place and gave_up:  # he has just said that he can't talk now
                self._is(going.place, GAVE_UP, "")
            elif going.place:
                due = "" if going.why in SILENT else going.why.name.lower()
                how = f"you didn't get there: {WHY[going.why]}"
                self._is(going.place, how, due)
                if going.why is Why.IN_THE_WAY and self._named(going.place):
                    self._life.stuck(going.place)
        elif going.there or going.part:
            self._to = ""
            if going.part:
                self._is(going.place, _part(going.left), PART)
            else:
                self._is(going.place, "you're there", THERE)
                if self._named(going.place):
                    self._life.got_to(going.place)
        else:
            if self._to != going.place:
                self.no_way.begins()
            if self._to != going.place or self._last["how"] != ON_HIS_WAY:
                self._to = going.place
                self._is(going.place, ON_HIS_WAY, OFF)
            # Otherwise he has set off already, and that's one more of the same trip.
            self.no_way.went(going.search)

    def _named(self, place: str) -> bool:
        """Is that one of the adults' places, and not something that he saw? Only those
        are worth remembering."""
        return place in self.places()

    def told(self) -> Mapping[str, str]:
        """How it is, for the next answer: while he's on his way, and once after that.
        Then he says it himself, if it matters."""
        if self._told and not self._to:
            return {}
        self._told, self.due = True, ""
        about = self.about
        self.no_way.told()
        return about

    @property
    def about(self) -> Mapping[str, str]:
        """The same, for whoever may not get to say it."""
        return {**self._last, **self.no_way.facts()}

    @property
    def untold(self) -> Untold:
        """What Claude hasn't been told yet, or he said himself."""
        return self._last, self._told, self.due, self.no_way.known

    def not_told(self, was: Untold) -> None:
        """It was for an answer that nobody will hear, because they went on. Unless
        something has changed since, it's as it was."""
        last, told, due, known = was
        self.no_way.not_told(known)
        if self._last is last:
            self._told, self.due = told, due


def _part(left: float | None) -> str:
    now = "" if left is None else f" It's {way(left)} now."
    return (
        "you went only part of the way, because you couldn't tell for sure how far it "
        f"is.{now} If they still want you there, take a new picture first"
    )


ON_HIS_WAY = "you're on your way"
LOOKS_ROUND = (
    "you're looking round first, to see where you are, and then you'll set off"
)
