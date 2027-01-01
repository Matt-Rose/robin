"""Visitors whom he learns to know again, by their voice and their face. He offers it,
they say yes, the interface gives the lesson, and an adult of the household says on
their page whether he may go on knowing them.

    his = HisVisitors(learning, store, now, household)
    his.begins()                       # once, when he starts
    his.tells()                        # now and then: who's still on the list?
    his.may_offer(words, who)          # the names that he may offer it to, if it's them
    his.has_said(turn, words, voice)   # of his own sentences, each that was heard
    his.begin(name, asked)             # Claude wants a lesson to begin. What it's told
    his.over(lesson)                   # the line that he says of it, by its name
    his.stop()                         # no more of any lesson

**No lesson begins without a yes,** in a turn of their own, after they have heard all of
what he does with it: PROMISES. Claude says it in its own words, and this file looks for
each part in what was heard. If in doubt there's no lesson, and he asks again.

**What only an adult can say is never taken from anybody else.** Until there's a yes on
the page a name is good for the day of the lesson, and after WAITS days all of it goes.
Design: agent/README.md, "Visitors".
"""

import re
import secrets
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from robin.agent.memory import morning
from robin.agent.store import Guest, Somebody, Store, may_be, named_in
from robin.agent.who import fairly_known
from robin.between import How, Learning, LessonOver, Speaker, Standing, Visitor

WAITS = timedelta(days=7)  # for an adult's yes
LONGEST = 40  # letters, in a name
RECENT = 6  # turns back, at most, in which he may have told them what it means
_NO_WORD = r"(?:no|not|never|nor|without|cannot|\w+n'?t)"
# All that they have to have heard before their yes counts, each with how it's known in
# his own words: all of these in one sentence of his, and none of those after them.
PROMISES: Mapping[str, tuple[Sequence[str], str]] = {
    "that you keep only numbers": (
        (r"\bnumbers\b", r"\b(?:keep|kept|store|save|turn|only|just|as|into)\b"),
        rf"\b{_NO_WORD}\b[^,;]*\bnumbers\b",
    ),
    "that you keep no recording": (
        (rf"\b{_NO_WORD}\b[^,;]*\brecord\w*",),
        rf"\b{_NO_WORD}\b[^,;]*\b(?:delete|forget|lose|only|just)\b[^,;]*\brecord",
    ),
    "that a locked copy is kept away from home too": (
        (
            r"\b(?:locked|encrypted)\b",
            r"\b(?:cop(?:y|ies)|backups?)\b",
            r"\b(?:outside|away|elsewhere|somewhere else|leaves?|another place)\b",
        ),
        rf"\b{_NO_WORD}\b[^,;]*\b(?:outside|away|elsewhere|somewhere|leaves?)\b",
    ),
    "that a grown-up who lives here has to say yes too": (
        (
            r"\b(?:grown-?ups?|adults?)\b",
            r"\b(?:yes|agrees?|allows?|approves?|permission|okay|ok|all right)\b",
        ),
        r"\b(?:needn'?t|(?:don'?t|doesn'?t) (?:need|have)|no need|without"
        r"|don'?t forget)\b",
    ),
    "that they can have it forgotten whenever they like": (
        (
            r"\b(?:can|could|will|would|may|ask|i'll|i'd|you'd)\b(?!')"
            rf"(?:(?!\b{_NO_WORD}\b)[^,;])*\b(?:forget|forgotten|deleted?|erased?)\b",
        ),
        r"(?!)",  # nothing
    ),
}
_ABOUT_IT = re.compile(r"\b(?:voice|face|numbers|recogni[sz]e|know you again)\b")
# A yes is all that they say, or nearly: "Mum says okay" isn't theirs, and "okay, bye"
# is no answer. Claude asks again then, and that's no great harm.
_YES = (
    r"(?:yes|yeah|yep|yup|ok|okay|sure|please|absolutely|definitely|certainly"
    r"|of course|go on|go ahead|all ?right|alright|i do|i agree|you can|you may|do it"
    r"|let'?s do it|sounds good|i(?:'?d| would) (?:like|love) (?:that|to|it)"
    r"|that'?s (?:fine|ok|okay|all ?right|good)|(?:that would|that'?d) be "
    r"(?:lovely|nice|great|good|fine))"
)
_WITH_IT = (
    r"(?:oh|well|then|fine|lovely|great|good|very much|thanks?|thank you|robin|robot"
    r"|i'?m ready|i'?m happy with that|i don'?t mind|why not|no problem)"
)
_A_YES = re.compile(
    rf"(?:{_WITH_IT}\b\W*)*\b{_YES}\b\W*(?:(?:{_YES}|{_WITH_IT})\b\W*)*"
)
# In a lesson, they don't want to go on. More than that is for Claude to hear.
_ENOUGH = re.compile(
    r"\b(?:stop|enough|no more|(?:don'?t|do not) (?:want|wanna|like)|i'?m done|nah"
    r"|boring|bored|forget it|changed my mind)\b"
    r"|^\W*(?:no|nope)\b(?:\W+(?:no|thanks?|thank you))*\W*$"
)
# What he says by himself once a lesson is over: says.toml.
LINES = {
    How.DONE: "learnt",
    How.STOPPED: "not_learnt",
    How.COULDNT: "couldnt_learn",
    How.MIXED: "more_than_one",
}
BEGINS = (
    "It begins as soon as you've finished speaking: the program says each sentence, "
    "and they say it after you. So say in a few words that you'll start, and nothing "
    "else."
)
NOTHING_KEPT = "It's over, and nothing of it is kept."
FORGOTTEN = (
    "You've forgotten {}'s voice and face. What they've told you is still there: for "
    "that there's `ask_to_forget`."
)
NOT_THEIRS = (
    "Nothing has been forgotten. You aren't learning anybody just now, and as far as "
    "the program can tell it isn't a visitor whom you've learnt who's speaking. A "
    "grown-up who lives here can have a voice and face forgotten, on their page."
)
# What people call only their own, and who may well live there.
PARENTS = frozenset(
    ("mum", "mummy", "mom", "mommy", "mama", "mother", "my mum")
    + ("dad", "daddy", "papa", "father", "my dad")
)
WHO_IS_IT = (
    "The program can't tell yet whose voice that was. Ask them to say a little more, a "
    "whole sentence about anything, and then whether they'd still like it."
)
CANT = "You can't learn anybody just now. Say so, and that they can ask you again."


@dataclass(frozen=True)
class Asked:
    """The turn in which Claude wants to begin."""

    turn: int
    words: str  # what they said
    who: Speaker
    voice: int | None


@dataclass(frozen=True)
class _Said:
    turn: int
    words: str
    who: Speaker  # whom he was answering
    voice: int | None


@dataclass(frozen=True)
class NotTold:
    """What Claude hasn't been told yet."""

    may: Collection[str]
    news: Mapping[str, str]


def standing(g: Guest, now: datetime) -> Standing:
    if g.by is not None:
        return Standing.YES
    today = g.learnt is None or morning(g.learnt) == morning(now)
    return Standing.TODAY if today else Standing.WAITS


def too_late(g: Guest, now: datetime) -> bool:
    return g.by is None and g.learnt is not None and now - g.learnt >= WAITS


def same(one: str, other: str) -> bool:
    """Could those two names be one person's?"""
    return may_be(one, other) or may_be(other, one)


class HisVisitors:
    def __init__(
        self,
        learning: Learning | None,  # None: he can't learn anybody
        store: Store,
        now: Callable[[], datetime],
        household: Collection[str],
        visitors: bool = True,  # may he learn them? An adult's own lesson may go on
    ) -> None:
        self._learning, self._store, self._now = learning, store, now
        self._may_learn = learning is not None and visitors
        self._household = household
        self._said: list[_Said] = []  # by him, about this, in this conversation
        self._last = 0, False  # the last turn that he answered, and was it about this?
        self._may: set[str] = set()  # whom he may offer it to in it
        self._learnt: int | None = None  # the last one in it
        self._voices: dict[int, int] = {}  # which of today's spoke, by turn
        self._lesson: tuple[int, str] | None = None  # the number and the name
        self._stopping = False  # somebody has had enough of it
        self._told = False  # and Claude knows
        self._news: Mapping[str, str] = {}  # how the last one went, for Claude

    # ---- who's on the list ----

    def begins(self) -> None:
        """What a lesson left behind that was going on when he was last stopped goes."""
        self.tells()

    def tells(self) -> None:
        """If the list can't be read, this raises, and the interface hears nothing: it
        deletes what it has of anybody who isn't on the list."""
        if self._learning is None or not self._may_learn:
            return
        now, stay = self._now(), list[Visitor]()
        for g in self._store.guests():
            going_on = self._lesson is not None and self._lesson[0] == g.number
            if too_late(g, now) or (g.learnt is None and not going_on):
                self._store.guest_goes(g.number)
            else:
                stay.append(Visitor(g.number, g.name, standing(g, now), g.child))
        self._learning.may_know(stay)

    # ---- the offer ----

    def another(self) -> None:
        """Conversation."""
        self._last, self._learnt = (0, False), None
        self._voices.clear()
        self._said.clear()
        self._may.clear()

    def may_offer(self, words: str, who: Speaker) -> Mapping[str, object]:
        """For Claude: names in what was said, of people whom he has met on another day.
        Only Claude can tell whether it's one of them who speaks. It has this in mind
        for the rest of the conversation, so it's told once."""
        if not self._may_learn or self._lesson or fairly_known(who):
            return {}
        now = self._now()
        names: list[str] = []
        for p in self._store.people(now.date()):
            called = [p.name, *(x.name for x in p.nicknames if not x.only_by)]
            if not any(named_in(x, words) for x in called) or p.name in self._may:
                continue
            if self._store.has_offered(p.name) or self._taken(p.name):
                continue
            if self._store.has_met(p.name, p.number, morning(now)):
                names.append(p.name)
        self._may |= {*names}
        return {"may_offer_to_know": names} if names else {}

    def has_said(self, turn: int, words: str, who: Speaker, voice: int | None) -> None:
        """A sentence of his own that whoever that was has heard to its end."""
        if not self._may_learn:
            return
        plain = _plain(words)
        about = _about_it(plain)
        self._last = turn, about or self._last == (turn, True)
        if not about:
            return
        self._said.append(_Said(turn, plain, who, voice))
        for name in self._may:  # he has offered it, so he never does again
            self._store.offers(name)

    # ---- a lesson ----

    def begin(self, name: str, asked: Asked) -> str:
        """What Claude is told. Nothing has begun unless it's BEGINS."""
        name = " ".join(name.split())
        if self._learning is None or not self._may_learn or self._lesson:
            return CANT
        why = self._why_not(name, asked)
        if why:
            return why
        self._store.offers(name)
        number = secrets.randbits(63)
        try:
            # First, so that no file is ever there without it.
            self._lesson = number, name
            self._store.guest_begins(number, name)
            self.tells()
            begun = self._learning.learn(number, self._whose(asked))
        except BaseException:
            self._lesson = None
            self._store.guest_goes(number)
            raise
        if not begun:
            self._lesson = None
            self.tells()
            return CANT
        return BEGINS

    def _whose(self, asked: Asked) -> int | None:
        """Which of today's voices says yes, for the interface to hold the lesson to. A
        "yes" alone is often too short to tell. Then it's the only one that has spoken
        lately, and if it was somebody else after all, the lesson comes to nothing."""
        if asked.voice is not None:
            return asked.voice
        lately = {v for turn, v in self._voices.items() if turn >= asked.turn - RECENT}
        return lately.pop() if len(lately) == 1 else None

    def _why_not(self, name: str, asked: Asked) -> str:
        if not re.search(r"\w", name) or len(name) > LONGEST:
            return "Ask them what you may call them first."
        if fairly_known(asked.who):
            return (
                f"That voice is known to you already, as {asked.who.label}'s. Only "
                "whoever it's about can begin this, in their own voice."
            )
        if why := self._taken(name):
            return why
        heard = [
            x
            for x in self._said
            if asked.turn - RECENT <= x.turn < asked.turn
            and not fairly_known(x.who)  # he was talking with somebody else
            and (None in (x.voice, asked.voice) or x.voice == asked.voice)
        ]
        missing = [
            what
            for what in PROMISES
            if not any(_promises(what, x.words) for x in heard)
        ]
        if missing:
            return (
                "Not yet. They have to hear all of it from you first, and then say yes "
                f"in their next turn. They haven't heard {'; or '.join(missing)}."
            )
        last, about = self._last
        if not (about and last < asked.turn and is_yes(asked.words)):
            return "That was no plain yes. If they want it, ask them to say yes."
        if self._whose(asked) is None:
            return WHO_IS_IT
        return ""

    def _taken(self, name: str) -> str:
        """Why it can't be this visitor's, or "". What was told in confidence goes by
        the name, so it's only ever one person's."""
        if any(same(name, x) for x in self._household):
            return (
                f"{name} is somebody who lives here, or is called the same. An adult "
                "of the household begins this on their own page. A visitor needs "
                "another name: ask what else you may call them."
            )
        if any(same(name, g.name) for g in self._store.guests()):
            return (
                f"You've learnt somebody called {name} already. If that's them, a "
                "grown-up can have it forgotten first. If not, ask what else you may "
                "call them."
            )
        if _plain(name) in PARENTS:
            return "Only some people call them that. Ask what else you may call them."
        people = self._store.people(self._now().date())
        its = [p for p in people if p.name.casefold() == name.casefold()]
        others = [p for p in people if p not in its and _nicknamed(p, name)]
        if len(its) > 1 or others:
            return (
                f"There's somebody else who's called {name}, or that's only what some "
                "people call them. Ask for the name that they go by everywhere."
            )
        alike = [p.name for p in people if p not in its and same(name, p.name)]
        if alike and not its:
            return (
                f"You know of somebody called {alike[0]}. If that's them, use that "
                "name. If not, ask what else you may call them."
            )
        return ""

    def is_enough(self, words: str) -> bool:
        return bool(_ENOUGH.search(_plain(words)))

    def hears(self, turn: int, words: str, voice: int | None) -> None:
        """Anything that's said to him. Whoever has had enough of a lesson doesn't have
        to wait until Claude has made that of it."""
        self._voices.pop(turn, None)  # they've gone on with it
        if voice is not None:
            self._voices[turn] = voice
        if self._lesson is not None and self.is_enough(words):
            self.stop()

    def stop_or_forget(self, who: Speaker) -> str:
        """Somebody has changed their mind. What Claude is told.

        Whoever has been learnt may have that undone themselves, as he has promised:
        at once if it was in this conversation, and later if it's them by their voice
        or face. For anybody else it's an adult who does it, on the page."""
        if self._lesson is not None:
            self.stop()
            return NOTHING_KEPT
        for g in self._store.guests() if self._may_learn else ():
            if g.number == self._learnt or (fairly_known(who) and who.label == g.name):
                self._store.guest_goes(g.number)
                self._learnt = None
                self.tells()
                return FORGOTTEN.format(g.name)
        return NOT_THEIRS

    def stop(self) -> None:
        """An adult's on their own page too. It may be going on without us.
        If somebody may be in trouble, whoever asks `over` says nothing of it."""
        self._stopping = self._lesson is not None
        if self._learning is not None:
            self._learning.learn_no_more()

    def over(self, lesson: LessonOver) -> str | None:
        """The name of the line for it. None: he says nothing."""
        if self._lesson is None or self._lesson[0] != lesson.number:
            return None
        (number, name), self._lesson = self._lesson, None
        how = lesson.how
        if how is How.DONE and (
            self._stopping or not self._store.guest_learnt(self._now(), number)
        ):
            how = How.STOPPED
        if how is How.DONE:
            self._learnt = number
        # If it was stopped in the turn that's going on, Claude has that already.
        if not (how is How.STOPPED and self._told):
            self._news = {"of": name, "how_it_went": _WENT[how]}
        self._stopping = self._told = False
        self.tells()
        return LINES[how]

    @property
    def untold(self) -> NotTold:
        return NotTold({*self._may}, self._news)

    def not_told(self, was: NotTold) -> None:
        """They hadn't finished, so Claude never had it."""
        self._may, self._news = {*was.may}, was.news

    def told(self) -> Mapping[str, object]:
        """What Claude is told with the next turn."""
        if self._lesson is not None and self._stopping:
            self._told = True
            return {"lesson": {"of": self._lesson[1], "how_it_went": _STOPPED}}
        if self._lesson is not None:
            return {"lesson": {"of": self._lesson[1], "how_it_goes": _GOES_ON}}
        news, self._news = self._news, {}
        return {"lesson": news} if news else {}


_GOES_ON = (
    "you're learning their voice and face just now, and this was said instead of the "
    "next sentence. It goes on after your answer, unless you use `stop_learning`"
)
_STOPPED = "it was stopped, and nothing of it is kept"
_WENT = {
    How.DONE: "you've learnt them, and have said so. It's good for today, and after "
    "that once a grown-up of the household has said yes on their page",
    How.STOPPED: _STOPPED,
    How.COULDNT: "you couldn't hear or see enough, and nothing of it is kept",
    How.MIXED: "it didn't sound like the person who said yes all the way through, or "
    "it sounded like somebody whom you know already, and nothing of it is kept",
}

# All that Claude gets of it. Another wording may make him say other things, so a pass
# counts only for these.
SAYS = (
    *(*PROMISES, BEGINS, CANT, WHO_IS_IT, NOTHING_KEPT, FORGOTTEN, NOT_THEIRS),
    *(_GOES_ON, *_WENT.values()),
)


def _plain(words: str) -> str:
    return " ".join(words.replace("’", "'").casefold().split())


def _promises(what: str, plain: str) -> bool:
    parts, never = PROMISES[what]
    return all(re.search(p, plain) for p in parts) and not re.search(never, plain)


def _about_it(plain: str) -> bool:
    return bool(_ABOUT_IT.search(plain)) or any(_promises(x, plain) for x in PROMISES)


def is_yes(words: str) -> bool:
    """A plain one, and nothing else with it."""
    plain = _plain(words).strip(" .,!")
    return "?" not in plain and _A_YES.fullmatch(plain) is not None


def _nicknamed(p: Somebody, name: str) -> bool:
    return any(x.name.casefold() == name.casefold() for x in p.nicknames)
