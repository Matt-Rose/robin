"""What crosses between his mind and the interface, for both of them.

The mind (robin.agent, agent/README.md) decides what he says and does, and whom to tell.
The interface (robin.interface, interface/README.md) hears, speaks, shows and sends.
Neither imports the other, and robin.joined puts them together. They're one program, so
these are plain values and calls, and nothing here is sent or kept.

    from the interface    News, from Senses: Woken, Said, Spoken, Gone, Battery, Unwell
                          what it's asked for: a Still, what's wrong with him
    from the mind         Signed and the names of looks, through a Mouth
                          whether there's a conversation, and how Claude is
                          Message, through a Post
                          Line and Called, when he starts
                          which visitors he may know, and whom to learn: Learning
    both ways             Desk and Visitors: what the adults see and do on their pages

Whoever changes this file tells the other side first: work-orders/MESSAGES.md. It
imports nothing of either's, and does nothing by itself.
"""

from collections.abc import AsyncIterator, Callable, Collection, Mapping, Sequence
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
    # Voice and face each say by themselves that it's them. The mind lets nobody hear
    # anything serious without it (decisions.md 75), so it's only ever True on purpose.
    both: bool = False


@dataclass(frozen=True)
class TodaysVoice:
    """One of the voices of today that he hasn't learnt. It isn't a name, and never
    proof of who it is. One person may have two of them, and all are forgotten by the
    next day."""

    number: int  # from 1, in the order in which they came
    sure: float  # 0 to 1: that it's whoever said the other lines with that number


class Seen(StrEnum):
    """What his eyes find where a voice came from."""

    # A face or a body. Also one that hasn't been watched for long enough yet to tell
    # whether it's a picture.
    SOMEBODY = "somebody"
    PICTURE = "a picture"  # a face that never moves
    SCREEN = "a screen"  # it's lit, and what it shows changes


@dataclass(frozen=True)
class Clues:
    """Was it meant for him? What the Mac can tell. None of it is certain, and it never
    keeps words from being looked at for trouble. If he hadn't let them finish
    (`Said.again`), it's about all of the words together, but for `same_place`."""

    # Did it come from where whoever he's talking to is? None: nobody can tell. Only the
    # last part counts, if they went on. True may also be somebody behind him, because
    # his microphones can't tell that from in front.
    same_place: bool | None = None
    # All that he found there. None: nothing, or he can't tell. It's never empty, as he
    # can't be sure that nobody's there: a child may be too far off to find, behind the
    # sofa, or turned away. So a screen by itself doesn't mean that nobody is beside it.
    seen: frozenset[Seen] | None = None
    over_him: bool = False  # it began while he was speaking, so it may be his own voice
    # s from his last word until it began. None: he has said nothing since he woke up,
    # or it began while he was speaking.
    since: float | None = None


@dataclass(frozen=True)
class Lately:
    """Somebody who was seen or heard since he was called, and isn't there now. It's for
    a game, say, and never a reason to let anybody hear something again."""

    who: Speaker
    ago: float  # s, 300 at most


@dataclass(frozen=True)
class Said:
    """Something that somebody said to him, once they've finished."""

    words: str = field(repr=False)
    who: Speaker
    # Who else was seen while it was being said, give or take 2 s: by their faces alone,
    # so `both` is never True of them. None here never means that nobody is.
    there: tuple[Speaker, ...] = ()
    body: str = ""  # which of his bodies heard it. "": it was typed
    number: int = 0  # another each time, for `Mouth.say`. 0: it was typed
    # They hadn't finished: this is the one before it and what came after, together. So
    # drop whatever that one started. None of the answer to it is heard any more.
    again: bool = False
    named: bool = False  # his name is in it
    # The rule of `Senses.at_once` said yes to all of these words, and it wasn't his own
    # voice. So he was made to fall silent, but perhaps there was nothing to silence.
    # "Stop." silences him, and "Stop. I'm hurt." has this False all the same.
    cut_off: bool = False
    clues: Clues | None = None  # None: nothing is known. It was typed, say
    # None: he can't say which. It was too short, or like two of them, say. Or `who` is
    # somebody whom he has learnt.
    voice: TodaysVoice | None = None
    lately: tuple[Lately, ...] = ()  # whoever was there last comes first
    # In a lesson, it's nearly the sentence that they were to say. He misheard it, or
    # they said more than that: "help me", say. Word for word, it doesn't come at all.
    repeats: bool = False
    # Where the voice came from, in degrees from straight ahead of his body, left
    # positive. None: nobody can tell. Somebody behind him sounds the same as in front.
    # Once he has driven or turned it's out of date.
    direction: float | None = None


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
    body: str = ""


# ---- what else happens to him: from the interface ----


@dataclass(frozen=True)
class Woken:
    """Somebody called him by name, whatever he was doing. If he was talking, he has
    stopped, and nothing that he had still to say is heard."""

    body: str


class Went(StrEnum):
    ASLEEP = "he went to sleep"  # nobody spoke for a while, or the mind said so
    AWAY = "the connection broke"  # or he was switched off, as he is every day


@dataclass(frozen=True)
class Gone:
    body: str
    how: Went


class Heard(Enum):
    WHOLE = 0
    PARTLY = 1
    NOT = 2
    UNKNOWN = 3  # he went away meanwhile


@dataclass(frozen=True)
class Spoken:
    """What became of one sentence. There's one for each that `Mouth.say` took, in
    order: also for one that was dropped, hushed, or said while his voice was unwell."""

    answers: int | None  # as it was given to `say`
    sentence: Signed
    heard: Heard
    by_name: bool = False  # somebody stopped him, by calling him or as in `at_once`
    # s from the end of the words that it answers to its first sound. None: nothing was
    # heard of it, or it answers nothing.
    after: float | None = None


class Part(StrEnum):
    """What the interface does for him with a program that may crash."""

    HEARING = "hearing"
    VOICE = "voice"


@dataclass(frozen=True)
class Unwell:
    """It has crashed and is being started again. `well`: it's back."""

    part: Part
    well: bool


class Then(Enum):
    """What becomes of him after that."""

    AWAKE = 0
    ASLEEP = 1  # the next words wake him, and the conversation carries on
    OVER = 2


# ---- what he says and shows: from the mind ----


@dataclass(frozen=True)
class Signed:
    """A sentence that may be said. Only the mind's check can make one that counts."""

    words: str = field(repr=False)
    mark: bytes


# Has the check signed this? The mind gives it to the mouth, which asks it of every
# sentence at the last moment.
type Signs = Callable[[Signed], bool]


class Unsigned(Exception):
    """Something tried to make him say a sentence that hasn't passed the check."""


class Unsayable(ValueError):
    """There's something in it that his voice has no sound for, or no sure reading, as
    with some figures. None of it is heard."""

    def __init__(self, word: str) -> None:
        super().__init__("a word that can't be said")  # which one is private
        self.word = word  # for the log, and no further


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

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        """Unsigned, if it isn't. Unsayable, before there's any sound.

        `answers` is the `number` of what it answers. An answer doesn't begin while
        somebody is in the middle of saying something, and if they turn out to have
        gone on with that one it's dropped. Once some of it has been heard he goes on,
        and what's said meanwhile comes as a Said after it. An answer to anything but
        the last Said is dropped too. None: he says it unasked, so it doesn't wait."""
        ...

    def hush(self) -> None:
        """He leaves out all that he hasn't said yet, and stops in the middle."""
        ...

    def look(self, name: str) -> None:
        """One of the folder's looks, or "look: " and one of WAYS. Or it's KeyError."""
        ...

    def ask(self) -> None:
        """That was all of it, so it's somebody else's turn."""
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


# ---- his senses: the mind asks, and the interface answers ----


class Health(StrEnum):
    """How Claude is, for the light on his back. From real calls."""

    OK = "ok"
    TROUBLE = "trouble"
    DOWN = "down"


@dataclass(frozen=True)
class Still:
    """One picture that the mind asked for. Never one from his video. The interface has
    kept none of it."""

    jpeg: bytes = field(repr=False)
    left_eye: bool
    number: int = 0  # for `Legs.go_to`. 0: he can't say where anything in it is
    turned: float | None = None  # degrees that his head was, left positive
    size: tuple[int, int] = (
        0,
        0,
    )  # pixels of this jpeg, across and down. 0: nobody knows


@dataclass(frozen=True)
class NoStill:
    why: str  # in plain words. None of them are anybody's


# LessonOver joins them with the mind's half of order 98, which has to read it.
type News = Woken | Said | Spoken | Gone | Battery | Unwell | LessonOver


class Senses(Protocol):
    """All that the mind has of his bodies, besides a Mouth. Only one of them has a
    conversation at a time: the one that was called last."""

    def news(self) -> AsyncIterator[News]:
        """What happens, in order. It ends after `stop`. Read it without long pauses,
        also while an answer is on its way: Woken and `again` have to end that.

        **Every Spoken of an answer comes before the next Said,** and before that body's
        Gone. If another body is called, the first one's Gone comes before that Woken.

        **While nobody reads it, nothing goes on by itself:** then it's as if there was
        no conversation, and `claude` isn't repeated. The mind may have died."""
        ...

    def unread(self) -> Sequence[Said]:
        """Each Said that `news` hasn't given yet, in order, also one that waits until
        an answer is over. They don't come in `news` any more. For when the mind stops:
        it waits for nothing, and may be asked again. What his ears haven't understood
        yet isn't in it."""
        ...

    @property
    def talking(self) -> bool:
        """Is somebody in the middle of saying something?"""
        ...

    @property
    def may_go_on(self) -> bool:
        """Could the last Said still come `again`? Until it can't, do nothing that
        can't be undone. It lasts for 1.2 to 2.2 s."""
        ...

    def stays(self, awake: bool) -> None:
        """Is there a conversation? While there is he's kept awake. Once there isn't,
        he goes to sleep when he has finished what he's saying."""
        ...

    async def still(
        self, left_eye: bool = False, to_read: bool = False, turned: float | None = None
    ) -> Still | NoStill:
        """`to_read`: there's something small in it, so it's sent larger. `turned`: with
        his head turned that many degrees from straight ahead, left positive. His neck
        goes to 120. None: as it is."""
        ...

    def wrong(self) -> Sequence[Fault]:
        """With all of his bodies, whether or not one has been called."""
        ...

    def mended(self, body: str, part: str) -> None:
        """An adult says that they've repaired it, as Fault names the two. If it's still
        wrong, it stays in `wrong`. One that nobody knows of does nothing."""
        ...

    def let_in(self, name: str) -> None:
        """An adult says that this package may go in after all, though it's held back.
        If his list of updates can't be read, it does nothing."""
        ...

    def at_once(self, rule: Callable[[str], bool]) -> None:
        """`rule` is called with the words of each sentence as soon as they're known,
        before anything waits, whether or not he's speaking. So it can stop his wheels.
        True: he's to fall silent too, as if he had been called, and that Said needn't
        wait for his answer to be over. It comes all the same.

        He goes on speaking if those words are in what he's saying himself just then,
        because it may be his own voice that was heard. The rule is asked first, so his
        wheels never depend on that. It has to be quick. If it raises, his wheels are
        stopped, and he goes on speaking. Until this is called there's no rule."""
        ...

    def claude(self, health: Health) -> None:
        """Whenever it changes. The interface repeats it for as long as it has to."""
        ...

    async def stop(self, off: bool = False) -> None:
        """For good. What he's saying is finished first. Meanwhile his name still stops
        his wheels, but there's no Woken, and these words are said to their end: the
        sentence that it broke off comes once more from its beginning, only once.
        `off`: an adult has turned him off, so he lays his head down too, in every body,
        before somebody uses its switch."""
        ...


# ---- visitors whose voice and face he learns (order 98) ----


class Standing(StrEnum):
    """What a visitor whom he has learnt is good for."""

    TODAY = "today"  # learnt today, and no adult has said yes. A name, and never `both`
    WAITS = "waits"  # no yes yet, so he doesn't know them by it. Their files are kept
    YES = "yes"


@dataclass(frozen=True)
class Visitor:
    """Never an adult to him, whoever they are. Those of the household have an id in
    the people file, and aren't among these."""

    number: int  # by chance, from 63 bits, and never anybody else's. To a page as text
    name: str = field(repr=False)  # nobody else's, in the household or among these
    standing: Standing
    child: bool = True  # until an adult says otherwise. Children are harder to tell


class How(StrEnum):
    """How a lesson ended. Something is kept only if it's done."""

    DONE = "done"
    STOPPED = "stopped"  # by `learn_no_more`, or they left, or said no more
    COULDNT = "couldnt"  # he heard or saw too little, or it can't be kept on the Mac
    # It didn't sound like one person all through, or not like whoever said yes, or like
    # somebody else whom he has learnt.
    MIXED = "mixed"


@dataclass(frozen=True)
class LessonOver:
    """This visitor's. He says nothing about it: the mind does that."""

    number: int
    how: How


class Learning(Protocol):
    """For the mind, which offers, asks, and keeps who they are. The program gives the
    lesson. It says short sentences that are in the repository word for word, and they
    say each after him. What's nearly one of those comes as Said, with `repeats`, and
    anything else as always. Each of his sentences is broken off at once if the mind
    says anything."""

    def learn(self, number: int, voice: int | None = None) -> bool:
        """Of whoever he's talking with. False: he can't just now. Nobody is there, or
        another lesson is going on, or that number isn't one that he was given.

        `voice`: the number of whoever said yes, from Said. If somebody else says the
        sentences, it ends as MIXED. False, if he has no such voice today. Without it he
        can't tell, unless they're like somebody of the household."""
        ...

    def learn_no_more(self) -> None:
        """At once, and nothing of it is kept. Somebody may be in trouble, say."""
        ...

    def may_know(self, people: Sequence[Visitor]) -> None:
        """All of them, when he starts and whenever it changes. What's kept of anybody
        who isn't in it is deleted. So only ever give it a list that was read."""
        ...


@dataclass(frozen=True)
class Listed:
    """A visitor whom he has learnt, for the page."""

    visitor: Visitor
    learnt: datetime
    by: str | None = None  # the name of the adult who said yes


class Visitors(Protocol):
    """For the adults' pages, as Desk is, and it may raise Cant as well."""

    def visitors(self) -> Sequence[Listed]:
        """Whoever waits for a yes comes first."""
        ...

    def say_yes(self, by: str, number: int, child: bool) -> None: ...

    def forget_visitor(self, by: str, number: int) -> None:
        """He doesn't know their voice or face any more. The page deletes the files.
        What they told him stays: that goes with `delete`, or `agent-forget`."""
        ...


# ---- names: from the mind, which reads the private folder ----


# ---- his wheels ----


class Why(StrEnum):
    """Why he isn't going, or didn't arrive. The mind puts it in his own words."""

    NO_MAP = "he has no map of this floor"
    LOST = "he doesn't know where he is"
    NOT_ALLOWED = "no adult has said that he may drive"
    BATTERY = "his battery is too low"
    STOPPED = "something stopped him, and somebody has to look"
    IN_THE_WAY = "something was in the way, and he couldn't get round it"
    TOLD = "somebody told him to stop"
    CALLED = "somebody called his name"
    PAGE = "an adult stopped him from the page"
    BUTTON = "somebody pressed the button on his back"
    BROKEN = "a part that he needs for driving isn't working"
    CUT_OFF = "his wheels couldn't be reached"  # by Wi-Fi. Mostly it's back soon
    # Only for `Legs.go_to`.
    UNPLACED = "he can't tell where on the floor that is"
    MARKED = "an adult has marked that floor, and he may not go there"
    OFF_MAP = "that's outside what he knows of this floor"
    MOVED = "he has been moved since he took that picture"


class Trying(StrEnum):
    """What he does while he sees no way."""

    WAITS = "he waits a little, in case it clears"
    MOVES = "he goes back or on a little, to look again from there"
    LOOKS = "he goes up to something, to see whether he fits under it or through it"


class Ahead(StrEnum):
    """What's just in front of him, as far as his sensors can tell. Never what it is."""

    LOW = "something low"  # his lidar looks under it, or over it
    SOMETHING = "something"


@dataclass(frozen=True)
class Search:
    """He sees no way, and is looking for one."""

    trying: Trying
    seconds: float  # that he has been looking
    ahead: Ahead | None  # None: his sensors don't say


@dataclass(frozen=True)
class Going:
    """How it goes. At each change, and hardly more often. On one trip there may be
    several that are neither there nor have a `why`: the first is that he's off, and
    the others tell of `search`: he sees no way, tries something else, or is still at
    it after half a minute or so, or he sees a way again. The last one of a trip never
    has it."""

    # One of `places`, or what `go_to` was given for it. "": he was stopped when he
    # wasn't going anywhere.
    place: str
    there: bool
    why: Why | None  # None, and not there: he knows where he is, and is on the way
    search: Search | None = None  # None: he sees a way, or hasn't looked for one yet
    # Both only if he was sent by `go_to`, and is there.
    # He couldn't tell how far off it is, so he went only as far as was surely right.
    # From here he has to look again.
    part: bool = False
    left: float | None = None  # which way it is from him now, in degrees


@dataclass(frozen=True)
class Bearing:
    """Which way one of his places is from him, as the crow flies."""

    place: str
    left: float  # degrees from straight ahead of his body, left positive
    metres: float  # 0: he's at it


class Legs(Protocol):
    """All that the mind may ask of his wheels. It never gives a speed, or steers.

    The mind is given one as it's built, and has `went(going)`, which is called for
    each Going. After a stop, whoever's it was, he goes on only if the mind says `go`
    again."""

    def places(self) -> Sequence[str]: ...

    def cant(self) -> Why | None:
        """Why he can't go anywhere now. None: he can."""
        ...

    def go(self, place: str) -> Why | None:
        """None: he'll go, and may first have to look round to see where he is.
        KeyError, if there's no such place. The mind has already decided to. If he was
        on his way to another place, he no longer is, and nothing is said about it."""
        ...

    def go_to(
        self, still: int, x: float, y: float, what: str, floor: bool
    ) -> Why | None:
        """To the floor about a metre short of something in one of the newest stills.
        The same as `go` otherwise, and `what` comes back as `Going.place`.

        x and y: in pixels of that Still, where the thing meets the floor. `floor`:
        False if that's hidden, so that it's a guess. KeyError: that still is too old,
        or the conversation that it's from is over.

        How far off it is can only be told once he's on his way, so a Going may still
        say that he can't go there. It's worked out once. He follows nobody."""
        ...

    def where(self) -> Sequence[Bearing]:
        """All of his places, the nearest first. Empty: he doesn't know where he is."""
        ...

    def stop(self) -> None: ...


class Order(StrEnum):
    """What an adult asked of his wheels from the page. It went straight to them."""

    STOP = "stop"
    ALLOW = "allow"
    FORBID = "forbid"
    CLEAR = "clear"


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
class Known:
    """Somebody that he has heard of. Two people may have one name, so go by the
    number."""

    number: int
    name: str = field(repr=False)
    who: str = field(repr=False)  # to the household. "": nobody has said
    nicknames: Sequence[str] = field(repr=False)


@dataclass(frozen=True)
class PageLine:
    number: int
    words: str = field(repr=False)
    notes: Sequence[int]  # the numbers of those that it's written from
    # Whose wish it is that it isn't spread, and who was there. "": nobody's.
    confidence: str = field(repr=False)


@dataclass(frozen=True)
class HisPage:
    """What he has in mind before anybody says a word: of what's going on, or of one
    person. He writes it at night, from his notes."""

    about: Known | None  # None: what's going on
    night: date | None  # that it was written for. None: never, or it's about somebody
    lines: Sequence[PageLine]
    # What an adult has written of them that isn't on the page yet. He knows it already.
    # For what's going on it's always empty: the record can't say.
    new: Sequence[str] = field(repr=False)
    longest: int  # letters, in what an adult may write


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

    def forgotten(self, by: str) -> str:
        """Somebody's voice or face has just been deleted from this Mac. What to tell
        them of the copies outside it. Without this, those go the next night."""
        ...

    def mark(self, by: str, turn: int, good: bool, why: str) -> None:
        """Was his answer good? The last mark counts. It's kept in the record, for the
        judge, and goes when the conversation does. It's written nowhere else."""
        ...

    def notes(self, conversation: int | None = None) -> Sequence[Remembered]:
        """All that he remembers, or only what's from that one. The newest first."""
        ...

    def delete_note(self, by: str, note: int) -> Deleted: ...

    def known(self) -> Sequence[Known]:
        """Everybody that he knows. Whoever he heard of last comes first."""
        ...

    def his_page(self, person: int | None) -> HisPage | None:
        """About them, or what's going on. None: he knows nobody with that number."""
        ...

    def correct(
        self, by: str, person: int | None, words: str, wrong: Collection[int]
    ) -> None:
        """How it really is, for that page. He goes by it from the next conversation
        on, and those lines of it go at once. No note is deleted. Cant, and nothing is
        done, if one of them isn't on it any more."""
        ...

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

    def go(self, by: str, place: str) -> None:
        """Send him there. The mind does it when it next looks, if it's still fresh and
        nobody has stopped him since. Cant, if it isn't one of his places."""
        ...

    def drove(self, by: str, what: Order) -> None:
        """Write down who did that. It went straight to his wheels, so this never holds
        it up. Cant: the page says that it isn't written down."""
        ...

    def held(self) -> Sequence[Held]: ...

    def let_in(self, by: str, name: str) -> None:
        """That version may go to his bodies after all."""
        ...


# How the pages get one, in the thread that they'll use it in.
type Desks = Callable[[], Desk]
