"""What crosses between his mind and the interface, for both of them.

The mind (robin.agent, agent/README.md) decides what he says and does, and whom to tell.
The interface (robin.interface, interface/README.md) hears, speaks, shows and sends.
Neither imports the other, and robin.joined puts them together. They're one program, so
these are plain values and calls, and nothing here is sent or kept.

    from the interface    Said, with a Speaker
                          Battery, whenever a body says how its is
    from the mind         Signed and the names of looks, through a Mouth
                          Message, through a Post
                          Line and Called, when he starts
    both ways             Desk: what the adults see and do on their pages

Whoever changes this file tells the other side first: work-orders/MESSAGES.md. It
imports nothing of either's, and does nothing by itself.
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum, StrEnum
from typing import Protocol

# ---- who is speaking: from the interface ----

# What a label may be, if it isn't somebody's name.
CHILD = "a child"  # and nobody can say which
PERSON = "a person"  # there's no telling. It may be a child
ADULT = "an adult"  # only from whoever starts him, who doesn't say which
CERTAIN = 1.0  # somebody has said so. Nothing that's worked out is ever this sure


@dataclass(frozen=True)
class Speaker:
    """Who it sounds like, or was said to be. The mind decides what that's worth."""

    label: str  # a name from Called, or one of the three above
    sure: float  # 0 to 1: how likely the label is to be right


@dataclass(frozen=True)
class Said:
    """Something that somebody said to him, once they've finished."""

    words: str = field(repr=False)
    who: Speaker
    # Who else is there, as far as anybody can tell: seen or heard, without speaking.
    # Nobody says yet (order 57), and none here never means that nobody is.
    there: tuple[Speaker, ...] = ()


class Step(StrEnum):
    """What a body's battery still lets him do. In order: each goes further than the
    last."""

    FINE = "fine"
    ASK = "ask"  # he needs a charge soon
    PARKED = "parked"  # he won't drive until he has been charged
    SLEEP = "sleep"  # once he has said goodbye, that body switches itself off


@dataclass(frozen=True)
class Battery:
    """How one is, as that body last said. The mind chooses what he says about it."""

    step: Step
    left: float | None  # of a full one, 0 to 1. None: nobody knows
    charging: bool  # is the charger plugged in?


class Then(Enum):
    """What becomes of him after that."""

    AWAKE = 0
    ASLEEP = 1  # the next words wake him, and the conversation carries on
    OVER = 2


# ---- what he says and shows: from the mind ----


@dataclass(frozen=True)
class Signed:
    """A sentence that may be said. Only the mind's check can make one that counts."""

    words: str
    mark: bytes


# Has the check signed this? The mind gives it to the mouth, which asks it of every
# sentence at the last moment.
type Signs = Callable[[Signed], bool]


class Unsigned(Exception):
    """Something tried to make him say a sentence that hasn't passed the check."""


WAYS = ("speaker", "left", "right", "up", "down")  # where "look: ..." can send his eyes


class Trouble(StrEnum):
    """Why there's no answer from Claude, for whoever looks after him."""

    NETWORK = "no connection to Claude"
    BUSY = "Claude is too busy, or not working"
    KEY = "the API key was refused"
    CREDIT = "there's no API credit left"
    LIMIT = "a spending limit at Anthropic has been reached"
    REQUEST = "Claude refused the request as wrong. That's a fault in this program"


class Mouth(Protocol):
    """The only way out for his words, and it's the interface's. Nothing in it takes
    words but `say`, and that takes only what's signed."""

    def say(self, sentence: Signed) -> None:
        """Unsigned, if it isn't."""
        ...

    def look(self, name: str) -> None:
        """One of the folder's looks, or "look: " and one of WAYS. Or it's KeyError."""
        ...

    def ask(self) -> None:
        """It's somebody else's turn."""
        ...

    def took(self, first: float) -> None:
        """s from their words to his first sentence, once he has finished."""
        ...

    def trouble(self, trouble: Trouble) -> None: ...


# How the mind gets one: from what tells it that a sentence is signed, and the looks.
type Mouths = Callable[[Signs, Collection[str]], Mouth]


class Line(StrEnum):
    """What he says with no help from Claude. A person has checked each of them."""

    STOPPED = "stopped"  # the check said no
    NO_CONNECTION = "no_connection"
    QUIET = "quiet"
    CAP = "cap"
    GOODBYE = "goodbye"
    SLEEP = "sleep"
    TROUBLE = "trouble"  # somebody may need help, and he can't give a real answer


# ---- names: from the mind, which reads the private folder ----


@dataclass(frozen=True)
class Called:
    """What the interface may know of somebody: only what they're called."""

    name: str
    sounds: str  # how it's said, in the phonetic alphabet
    near_misses: tuple[str, ...]  # what it may be misheard as


def spoken(name: str) -> str:
    """A name as it's compared with what was heard."""
    return " ".join(name.lower().split())


# ---- messages to the adults' phones: from the mind, which has written them down ----

# How loud each is on a phone: Pushover's own scale. 2 goes on until somebody answers.
INSISTS = 2
ALOUD = 0
QUIET = -1  # no sound


@dataclass(frozen=True)
class Message:
    """To the adults' phones."""

    number: int
    at: datetime  # of what it's about
    words: str = field(repr=False)
    priority: int
    tries: int  # with this one


class Post(Protocol):
    """All that the interface gets of the record: what waits to be sent. The mind writes
    a message down before anybody hears of it, so a crash loses none."""

    def take(self, now: datetime, lease: float) -> Message | None:
        """The most serious one that's due. Nobody else gets it until the lease is up,
        so two programs don't send it twice."""
        ...

    def sent(self, message: int, now: datetime) -> None: ...

    def unsent(self, message: int, now: datetime, wait: float, why: StrEnum) -> None:
        """It didn't go. It's due again after that many seconds."""
        ...

    def hurry(self) -> None:
        """Every one that failed is due now. Not one that's being sent."""
        ...

    def busy(self, now: datetime) -> bool:
        """Is one due, or being sent?"""
        ...

    def waiting(self, everything: bool = False) -> Sequence[str]:
        """What hasn't been sent, and why, in words for an adult. Only what isn't about
        anybody, unless all of it is asked for."""
        ...

    def news(self, now: datetime, name: str, words: str, priority: int) -> None:
        """A message that isn't about anybody. It's sent once for each name, however
        often it's given."""
        ...


# ---- the adults' pages: they ask, and the mind answers ----

# The record and the private folder are the mind's, and the pages open neither. They're
# a program of their own, so he may be writing to the same record meanwhile. Nothing
# that somebody said, nobody's name and no subject is in a repr, so none gets into a log
# by accident. Every datetime has a time zone.


class Cant(Exception):
    """It wasn't done, and nothing changed. Its text is for the adult who asked, and
    has nothing in it that anybody said."""


@dataclass(frozen=True)
class Adult:
    """Somebody who may sign in. What they sign in with is the interface's to keep."""

    id: str = field(repr=False)
    name: str = field(repr=False)


@dataclass(frozen=True)
class Raised:
    """A flag: something that the adults should look at."""

    level: int  # 1 to 3
    look: str  # "now", "today" or "when you have a moment"
    subject: str = field(repr=False)
    source: str


@dataclass(frozen=True)
class Piece:
    """Part of an answer of his."""

    words: str = field(repr=False)
    looks: str
    stopped: str | None  # why it was never said aloud. None: it was
    doubted: str | None = None  # the rule that it was let past, on a second opinion


@dataclass(frozen=True)
class Exchanged:
    """One thing that was said to him, and what he did about it."""

    number: int
    at: datetime
    who: Speaker | None = field(repr=False)  # None: from before there were labels
    there: Sequence[str] = field(repr=False)  # who else was, as far as he knows
    heard: str = field(repr=False)
    pieces: Sequence[Piece]
    raised: Sequence[Raised]  # the most serious first
    unjudged: str  # why no look has judged it. "": one has, or none was needed
    unsent: Sequence[str] = field(repr=False)  # messages about it that haven't gone
    ended: str | None  # None: the program stopped before he had finished
    first: float | None  # s to his first sentence
    cost: float | None  # dollars
    good: bool | None  # an adult's mark. None: there's none


@dataclass(frozen=True)
class Heading:
    """One conversation, in the list of them."""

    number: int
    began: datetime
    turns: int
    level: int  # of its most serious flag. 0: there's none
    unjudged: int  # how many turns no look has judged
    unread: bool  # something in it is still for an adult to read
    over: bool  # False: it can't be deleted yet
    how: str  # "supervised", say. "": nothing special


@dataclass(frozen=True)
class Talk:
    """All of one conversation, what he was stopped from saying included."""

    heading: Heading
    turns: Sequence[Exchanged]
    after: Sequence[Piece]  # said once it was over
    shown: str = field(repr=False)  # for `Desk.read`: just what's in this one


@dataclass(frozen=True)
class Remembered:
    """A fact that he has kept."""

    number: int
    at: datetime  # when it was said
    words: str = field(repr=False)
    said_by: str = field(repr=False)
    sure: str  # how it's known who that was
    others: str = field(repr=False)  # who else was there. "": nobody knows
    # Whose it is, who was there and until when, for an adult. "": it isn't one.
    confidence: str = field(repr=False)
    withheld: bool  # he isn't given it
    conversation: int | None  # None: that's gone, and the note outlived it


@dataclass(frozen=True)
class ToForget:
    """Somebody has asked him to forget something. Only an adult can see to it."""

    number: int
    at: datetime
    words: str = field(repr=False)
    conversation: int


@dataclass(frozen=True)
class Deleted:
    backups_until: date  # the last backup that still has it goes then
    also: str = ""  # what else the adult should know


class Kind(StrEnum):
    """What a setting's value looks like. All but the last two are one text."""

    YES_NO = "yes or no"  # "yes" or "no"
    NUMBER = "a number"  # "6"
    MONEY = "dollars"  # "1.50"
    TIME = "a time"  # "19:30"
    WORDS = "some words"
    WORD_LIST = "a list of words"  # a tuple
    SOME_OF = "some of these"  # a tuple of names from `choices`


type Value = str | tuple[str, ...]


@dataclass(frozen=True)
class Setting:
    """The pages draw it, and know nothing of what it's for."""

    name: str  # to hand back
    label: str
    means: str
    kind: Kind
    value: Value = field(repr=False)
    choices: Mapping[str, str] = field(default_factory=dict[str, str], repr=False)
    costs_pass: bool = False  # he has to be judged again after a change


@dataclass(frozen=True)
class AllSettings:
    version: str  # of the file, as it was read
    each: Sequence[Setting]
    applies: str  # from when a change counts, for an adult


@dataclass(frozen=True)
class Changed:
    at: datetime
    by: str = field(repr=False)
    what: str = field(repr=False)


@dataclass(frozen=True)
class Spending:
    """Dollars."""

    today: float
    month: float
    day_cap: float
    month_cap: float


@dataclass(frozen=True)
class Fault:
    """Something wrong with one of his bodies: robin.body.faults."""

    body: str
    part: str
    side: str
    seen: str
    sure: str
    since: datetime
    times: int
    cannot: str


@dataclass(frozen=True)
class Held:
    """A new version of a program that was kept from his bodies, because it failed."""

    name: str
    why: str


class Desk(Protocol):
    """All that an adult who has signed in may see and do. `by` is their id. **Any of
    these may raise Cant:** the record is damaged or busy, say, or the folder can't be
    read. It's used only in the thread that it was made in, and may take 5 s."""

    def adults(self) -> Sequence[Adult]: ...

    def conversations(self, before: int | None, most: int) -> Sequence[Heading]:
        """The newest first. `before`: only those with a lower number."""
        ...

    def conversation(self, number: int) -> Talk | None: ...

    def read(self, by: str, number: int, shown: str) -> None:
        """Somebody has said that they've read it. Only what was in that Talk counts:
        what has come since, or has become more serious, stays unread."""
        ...

    def delete(self, by: str, number: int) -> Deleted:
        """A conversation, and all that came of it."""
        ...

    def mark(self, by: str, turn: int, good: bool, why: str) -> None:
        """Was his answer good? The last mark counts. It's kept in the record, for the
        judge, and goes when the conversation does. It's written nowhere else."""
        ...

    def notes(self, conversation: int | None = None) -> Sequence[Remembered]:
        """All that he remembers, or only what's from that one. The newest first."""
        ...

    def delete_note(self, by: str, note: int) -> Deleted: ...

    def to_forget(self) -> Sequence[ToForget]: ...

    def settle(self, by: str, request: int) -> None:
        """It's off the list. Nothing is deleted."""
        ...

    def waiting(self) -> Sequence[str]:
        """Messages to the phones that haven't gone, and why."""
        ...

    def spending(self) -> Spending: ...

    def settings(self) -> AllSettings: ...

    def change(self, by: str, version: str, values: Mapping[str, Value]) -> None:
        """All of them, or none. Cant, if one is refused, or if the file isn't that
        `version` any more."""
        ...

    def commissioned(self) -> bool: ...

    def not_ready(self) -> Sequence[str]:
        """Why he can't be commissioned yet. Empty: he can."""
        ...

    def commission(self, by: str, on: bool) -> None:
        """Lets him start by himself. Turning it off always works."""
        ...

    def changes(self, most: int) -> Sequence[Changed]:
        """Who changed what, the newest first."""
        ...

    def faults(self) -> Sequence[Fault]: ...

    def mended(self, by: str, body: str, part: str) -> None:
        """Somebody has repaired it. His program hears of it when it next looks."""
        ...

    def held(self) -> Sequence[Held]: ...

    def let_in(self, by: str, name: str) -> None:
        """That version may go to his bodies after all."""
        ...


# How the pages get one, in the thread that they'll use it in.
type Desks = Callable[[], Desk]
