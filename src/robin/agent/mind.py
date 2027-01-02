"""The conversation. One turn at a time: what somebody says goes in, and what he says
comes out through his mouth, a sentence at a time, each one checked first.

    await mind.wake()
    then = await mind.hear(Said("What's the capital of France?", who))

What has been sent to Claude is only ever added to, never changed: current models refuse
a request whose earlier turns were edited. Design: agent/README.md, "One turn" and "When
something goes wrong".
"""

import asyncio
import json
import re
from collections import Counter, deque
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Coroutine,
    Mapping,
    Sequence,
)
from contextlib import aclosing
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from functools import partial
from typing import Any

from robin.agent import noting
from robin.agent.ailments import NOTHING, HisFaults
from robin.agent.battery import Aside, HisBattery
from robin.agent.bearings import LOOKS, voice as voice_from
from robin.agent.check import (
    FAILED,
    FORM,
    JUDGED,
    Check,
    Exchange,
    Found,
    Himself,
    Past,
    Stop,
    Verdict,
    newest,
)
from robin.agent.claude import AGAIN, Call, Claude, End, Request, Unreachable, Why
from robin.agent.clues import meant
from robin.agent.flags import NOTED, Flag, Source, Subject
from robin.agent.guests import Asked, HisVisitors, NotTold
from robin.agent.hush import HisSilence, Order, is_goodbye
from robin.agent.may_have import Seen
from robin.agent.meaning import Meaning
from robin.agent.memory import LIMITS, TOOLS, LookedUp, Memory, morning
from robin.agent.models import DREAM, MIND, Model, Usage, cost, worst
from robin.agent.night import Dream, Prompts as Dreams
from robin.agent.noting import Noting
from robin.agent.pages import Met, Pages
from robin.agent.pointing import in_short
from robin.agent.private import Home
from robin.agent.prompts import HUM as HUM_NAME, LOOK
from robin.agent.purse import Bill, Cap, NoRoom, Purse
from robin.agent.remark import Remarks
from robin.agent.second_look import Look, PaidLooks, SecondLook
from robin.agent.sight import ENOUGH, GONE, Sight
from robin.agent.store import NOT_HIS, Part, Store
from robin.agent.tools import GO_TO_SEEN, LIMITS as BODY_LIMITS, go_to
from robin.agent.trouble import Ending, HisWorry
from robin.agent.twice import Spare
from robin.agent.wheels import GOES, HIS_NAME, LATE, HisWheels, Untold
from robin.agent.who import (
    Bedtime,
    Spoke,
    all_one,
    also_there,
    as_told,
    for_the_check,
    lately_there,
    surely_alone,
    which_voice,
)
from robin.agent.words import Sentence, Sentences
from robin.between import (
    ALOUD,
    Battery,
    Going,
    Heard,
    Learning,
    Legs,
    LessonOver,
    Line,
    Mouth,
    Part as Ability,
    Said,
    Senses,
    Signed,
    Speaker,
    Spoken,
    Step,
    Then,
    Trouble,
    Unsayable,
    Unwell,
    Went,
)
from robin.shared.log import Event, Log

FIRST = 6.0  # s from hearing them to his first whole sentence. A guess
NEXT = 6.0  # s for each one after that
SILENT = 8.0  # s that somebody who may be in danger may hear nothing. A guess
SOON = 3.0  # s from hearing them, where a second look is waited for at all. A guess
CARRY_ON = timedelta(minutes=10)  # called again within this, it's the same conversation
READY = 2.0  # s of those 6 that the first turn will spend waiting for the warming
HEARD = 2000  # letters that Claude is sent. He's told if there were more. All are kept
MOST = 20  # sentences in one answer
REST = 60.0  # s between times that he goes back to what no look has judged
ROUNDS = 5  # times that Claude is asked in one turn. Each but the last is to use a tool
WAIT = 0.05  # s between two looks at whether they may still go on
WISHES = 1.0  # s between two looks at whether an adult has sent him somewhere
WHOM = 30.0  # s between two looks at whom he may go on knowing
PHONES = 60.0  # s between two looks at whether there's something that he can't say
# s from having their words to a "Hmm", if there's nothing else to say yet. They stopped
# speaking half a second before that. A guess
HUM = 2.0
# s without a word of his answer before Claude is asked the same again. Later saves less
# waiting, and sooner asks twice more often: the table in agent/README.md, "Delay".
AGAIN_AFTER = 2.0
# Of his last answer, once he has lost what was only for one person.
TAKEN_BACK = (
    "what you were talking about has been left out here. It was only for whoever you "
    "were alone with, and the program isn't sure that you still are. Don't bring it "
    "up, and don't say that there was anything"
)
NEW = "you've never talked with whoever this is"  # of somebody he hasn't met


class Ended(StrEnum):
    """How a turn ended."""

    ANSWERED = "answered"
    PARTLY = "answered, without what the check stopped"
    STOPPED = "stopped by the check"
    DECLINED = "Claude declined to answer"
    CUT = "the answer was cut short"
    EMPTY = "nothing to say in the answer"
    SLOW = "Claude was too slow"
    UNREACHABLE = "no answer from Claude"
    NOTHING = "nothing like words"
    PASSED = NOT_HIS
    LEFT = "goodbye"
    QUIET = "quiet hours"
    CAP = "the spending cap"
    INTERRUPTED = "interrupted"
    EMPTIED = "his battery was empty"
    HALTED = "he was told to stop, and did"
    HUSHED = "he was told to be quiet, and was"


class Cut(StrEnum):
    """Why he left his answer, as he's told it."""

    CALLED = "somebody called your name, so you stopped to listen"
    HUSHED = "somebody told you to stop, or said goodbye, so you did"
    THEY_SPOKE = "they said something else before you'd begun"
    WENT = "you were switched off, or lost your connection, before it was over"
    VOICE = "your voice wasn't working just then"


type Twice = Callable[[Request, Spare], AsyncGenerator[str | End]]
type Outcome = tuple[Ended, Line | None, Then]  # and what he says about it
# A sentence, what he'd have said before it, and its check, if it has any words.
type Piece = tuple[Sentence, Sequence[str], asyncio.Task[Verdict] | None]


class Used(StrEnum):
    """Each tool, for the log."""

    RECALL = "recall"
    ABOUT_SOMEBODY = "about_somebody"
    REMEMBER = "remember"
    ASK_TO_FORGET = "ask_to_forget"
    LET_IT_PASS = "let_it_pass"
    GO = "go"
    GO_TO_SEEN = "go_to_seen"
    TAKE_PICTURE = "take_picture"
    ASK_ABOUT_PICTURE = "ask_about_picture"
    WHATS_WRONG = "whats_wrong"
    LEARN_SOMEBODY = "learn_somebody"
    STOP_LEARNING = "stop_learning"
    UNKNOWN = "unknown"


@dataclass
class Handed:
    """A sentence that his mouth has, and what became of it."""

    turn: Turn | None  # None: he said it unasked
    words: str
    part: int | None  # in the record
    his: bool  # and not one of the fixed lines
    sentence: Signed  # as his mouth has it
    step: Step | None = None  # of his battery, if it was about that
    heard: Heard | None = None  # None: that isn't settled


@dataclass
class Turn:
    number: int
    heard: str  # as Claude is sent it. The record has all of it
    who: Speaker  # as the interface has it
    there: Sequence[Speaker]  # and who else is, as far as it can tell
    at: datetime  # when the words arrived, the first half of them too
    began: float  # when it was their turn, by the loop's clock
    bill: Bill
    # Done once he has said goodbye, because his battery is empty. No more is said then.
    off: asyncio.Future[None]
    # Each sentence as it comes, with its check already running. A number is when Claude
    # was asked again, with what a tool gave. None at the end.
    pieces: asyncio.Queue[Piece | float | None] = field(
        default_factory=asyncio.Queue[Any]
    )
    voice: int | None = None  # which of today's it was, if he hasn't learnt it
    # The same, who was there lately, and whether it was meant for him. Only for Claude.
    company: dict[str, object] = field(default_factory=dict[str, object])
    # Claude's own words when it used a tool, and what it got back.
    tools: list[Mapping[str, Any]] = field(default_factory=list[Any])
    used: Counter[str] = field(default_factory=Counter[str])
    all: list[Sentence] = field(default_factory=list[Sentence])
    checks: list[asyncio.Task[Verdict]] = field(default_factory=list[Any])
    begun: int = 0  # how many checks
    touchy: bool = False  # did either of the check's models decline any of it?
    judged: int = 0  # how many of them have been said, or stopped by name
    said: list[str] = field(default_factory=list[str])
    whole: float | None = None  # s to having his first sentence, not checked yet
    first: float | None = None  # s to the first one said
    looked: bool = False  # has he been given a look yet?
    end: End | None = None
    trouble: Trouble | None = None
    stop: Stop | None = None  # the last one
    # Why each sentence was left out that he went on after: somebody may be in trouble.
    left_out: list[Stop] = field(default_factory=list[Stop])
    told: Mapping[str, str] = field(default_factory=dict[str, str])
    battery: Mapping[str, str] = field(default_factory=dict[str, str])  # how it is
    wheels: Mapping[str, str] = field(default_factory=dict[str, str])  # and where to
    near: Sequence[str] = ()  # and where he is
    sent: bool = False  # did he set off for it?
    faults: Sequence[Mapping[str, str]] = ()  # all that's wrong with his body
    wrong: Mapping[str, object] = field(default_factory=dict[str, object])
    saw: str = ""  # in a picture that he took for it
    # Somebody else may be in trouble, and has to wait until this is over.
    wanted: asyncio.Event = field(default_factory=asyncio.Event)
    early: list[asyncio.Task[None]] = field(default_factory=list[Any])  # who finds out
    longer: float = 0  # s that people wait for him besides, because he looks at one
    answering: bool = False  # not turned away, by a rule or because it's quiet
    past: Past = ()  # what the check is sent of what was said before
    all_theirs: bool = True  # did whoever this is say all of it? all_one, in who.py
    up_late: bool = False  # may they talk with him in quiet hours? Bedtime, in who.py
    lines: list[str] = field(default_factory=list[str])  # the fixed ones that he said
    raised: bool = False  # has he told the adults something himself?
    met: Met = field(default_factory=Met)  # whose pages he has been sent with it
    fetched: Met = field(default_factory=Met)  # and whose he has asked for
    answers: int | None = (
        None  # the interface's number for what was said, if it has one
    )
    message: dict[str, Any] | None = None  # what Claude was sent of it
    handed: list[Handed] = field(default_factory=list[Handed])  # all that his mouth got
    ended: Ended | None = None  # None: he's still at it
    cut: Cut | None = None  # why he was stopped, if anybody has said
    refused: str = ""  # a sentence that his voice wouldn't say
    since: int = 0  # how many he had said when Claude was last asked
    after: float | None = None  # s from the end of their words to his first sound
    passed: bool = False  # it wasn't meant for him
    to_him: bool = False  # it surely was, before Claude has said anything of that
    half: Turn | None = None  # the same, before they went on with it
    order: Order = Order()  # was it nothing but a word for stopping?

    @property
    def dollars(self) -> float:
        return self.bill.dollars + (self.half.dollars if self.half else 0)


@dataclass(frozen=True)
class Before:
    """How things stood before somebody spoke. If they hadn't finished, he goes back to
    it, and it's as if he had never heard only the half."""

    turn: Turn
    sent: Sequence[dict[str, Any]]
    tokens: int
    past: Past
    spoke_before: Sequence[Spoke]
    looked_up: LookedUp
    met: Met
    met_before: Met
    before: tuple[int, int, int]
    last: str | None
    new: bool
    battery: tuple[HisBattery, Aside]  # what he hasn't been told of these yet
    wheels: Untold
    bedtime: tuple[str, float] | None
    visitors: NotTold


class Mind:
    def __init__(
        self,
        *,
        home: Home,
        system: str,
        claude: Claude,
        check: Check,
        second: SecondLook,
        notes: str,  # the instructions for taking them
        ways: str,  # and for the ways to ask about them
        dreams: Dreams,  # and for whoever sorts them, and writes his pages
        mouth: Mouth,
        store: Store,
        purse: Purse,
        log: Log,
        now: Callable[[], datetime],
        supervised: bool = False,
        new: bool = False,  # has whoever it is never talked with him?
        model: Model = MIND,  # another, only to compare them
        body: str = "",  # the one that `mouth` is on
        meaning: Meaning | None = None,
        dreamer: Model = DREAM,  # another, only to compare them
        senses: Senses | None = None,  # None: people type to him
        legs: Legs | None = None,
        learning: Learning | None = None,  # None: nobody can have a lesson
        visitors: bool = True,  # may he offer one to them?
        looking: str = "",  # for whoever looks at a picture for him
        pointing: str = "",  # and for whoever finds something in one
        tools: Sequence[Mapping[str, Any]] = TOOLS,  # without those for his legs
        twice: Twice | None = None,  # None: a slow Claude isn't asked again
    ) -> None:
        self._home, self._system, self._claude = home, system, claude
        self._check, self._say, self._store = check, mouth, store
        self._purse, self._log, self._now = purse, log, now
        self._supervised = supervised
        self._twice = twice
        self._unused: set[asyncio.Task[None]] = set()  # answers that came second
        self._new, self._model = new, model
        self._memory = Memory(store, now, meaning, log.crash)
        self._noting = Noting(
            *(store, self._memory, claude, purse, log, now, notes, ways, self._free)
        )
        self._pages = Pages(store, now)
        self._dream = Dream(
            *(store, claude, purse, log, now, home.about, dreams),
            near=self._memory.near,
            free=self._free,
            note_tries=noting.NOTE_TRIES,
            model=dreamer,
        )
        # What he had in mind when Claude was last warmed. It's in _base by then.
        self._warmed: Mapping[str, Any] | None = None
        self._over: list[int] = []  # conversations that he knows have ended
        self._tells_from = home.settings.level  # from here up, they get a message
        self._senses, self._his_tools, self._tools = senses, tools, tools
        self._wheels = HisWheels(legs, store, now)
        self._remarks = Remarks(claude, check, purse, log)
        self._remark: asyncio.Task[None] | None = None  # the one he's thinking of
        self._no_more = False  # nothing but his last words
        self._hush = HisSilence(self._wheels.stopped_by, home.settings.goodbye)
        self.sight = Sight(senses, claude, looking, now, pointing)
        self._faults = HisFaults(senses, store, now, home.settings.quiet)
        household = [p.name for p in home.people]
        self._visitors = HisVisitors(learning, store, now, household, visitors)
        self._looking = 0  # how many looks for trouble are out
        self._called = False  # by name, and nobody has said anything since
        self._answered = False  # what was said last
        # What his mouth has, in order, until it has said what became of each.
        self._out: deque[Handed] = deque()
        self._settling: Turn | None = None  # one that's over but for that
        self._was: Before | None = None  # before the last thing that was said
        # What waits until nobody can go on with it any more, each with its turn.
        self._held: dict[asyncio.Task[None], int] = {}
        self._second = PaidLooks(second, purse, store, log.crash)
        self._worry = HisWorry(
            store=store,
            log=log,
            now=now,
            recent=CARRY_ON,
            here=self._here,
            judge=self._second_look,
            flag=self._flag,
            once_sure=self._once_sure,
        )
        # Each body's, and what's been said of it. The one that his mouth is on now.
        self._batteries = {body: HisBattery(body, store, now)}
        self._battery = self._batteries[body]
        self._voiceless = False  # has his voice crashed?
        self._turn: Turn | None = None  # the one that he's in the middle of
        self._talking = False  # is somebody, as far as the interface has said?
        self._closing = self._closed = False
        self._warming: asyncio.Task[None] | None = None
        self._warming_look: asyncio.Task[None] | None = None
        self._going_back: asyncio.Task[None] | None = None
        # Tokens, until Anthropic has counted.
        self._base = self._at_most()
        self._conversation: int | None = None
        self._first: Mapping[str, Any] | None = None  # what it began with
        self._heard = False  # has anybody spoken since he woke?
        self._spoke = now()  # when anybody last did
        self._sent: list[dict[str, Any]] = []
        self._tokens = 0  # in all of that
        # The same conversation, for the check. None: an exchange that was left out.
        self._past: list[Exchange | None] = []
        self._spoke_before: list[Spoke] = []  # and who said each thing, left out or not
        self._looked_up = LookedUp()  # what he has looked up in it
        self._met = Met()  # and whose pages he has had
        grown_ups = [p.name for p in home.people if p.adult]
        self._began = now()  # the last conversation
        self._bedtime = Bedtime(grown_ups)  # who may talk with him in quiet hours?
        self._met_before = Met()  # the same, before what's only for one person
        # How much he had been sent, the tokens in it, and the turn that came next,
        # before any of that was only for whoever he was alone with.
        self._before = 0, 0, 0
        self._last: str | None = None  # how much of his last answer was heard

    def _at_most(self) -> int:
        """Tokens in his instructions and his tools, until Anthropic has counted."""
        return len((self._system + json.dumps(self._tools)).encode()) // 2

    # ---- waking ----

    async def begin(self) -> None:
        """All that he does with nobody there, from now until `close`."""
        if self._going_back is None:
            try:
                self._visitors.begins()
            except Exception as e:
                self._log.crash(e)
            self._going_back = asyncio.create_task(self._go_back())

    async def wake(self) -> None:
        """Somebody has called him, or he's about to be typed to."""
        self._heard = False
        self._drops_his_remark()
        if self._senses is not None:
            self._log.note(Event.WOKEN)
            self.sight.opens()
            self._called = True
        if not self._goes_on(self._now()):
            self._knows_places()
        if self._warming is None or self._warming.done():
            self._warming = asyncio.create_task(self._warm())
        if self._warming_look is None or self._warming_look.done():
            self._warming_look = asyncio.create_task(self._second.warm())
        await self.begin()

    async def _warm(self) -> None:
        """Has Claude read his instructions, and the check its rules, before anybody
        needs them."""
        first = self._first if self._goes_on(self._now()) else self._starts(None)
        most = cost(self._model, Usage(stored=self._base + _tokens(first)))
        try:
            with self._purse.hold(most + self._check.worst("")) as bill:
                bill.begin(most + self._check.worst(""))
                checking = asyncio.create_task(self._check.warm())
                begins = () if first is None else (first,)
                request = Request(self._model, self._system, begins, tools=self._tools)
                try:
                    usage = await self._claude.warm(request)
                    bill.know(most, cost(self._model, usage))
                    self._base, self._warmed = usage.all, first
                except Unreachable as e:
                    bill.know(most, most * e.billed)
                    self._log.note(Event.TROUBLE, why=e.trouble)
                bill.know(self._check.worst(""), await checking)
        except NoRoom:
            return
        self._log.note(Event.WARMED, tokens=self._base, cost=bill.dollars)

    def _knows_places(self) -> None:
        """Where he can go, as it is now. It stays so for a whole conversation, because
        Claude would have to read everything again if a tool changed."""
        places = self._wheels.places()
        tools = self._his_tools
        if places:
            tools = (*tools, go_to(places))
        if self._wheels.on_a_map:
            tools = (*tools, GO_TO_SEEN)
        if tools != self._tools:
            self._tools = tools
            self._base = self._at_most()

    def comes_to(self, body: str) -> None:
        """His mouth is on that body now, and it's whose battery he speaks of."""
        if body not in self._batteries:
            self._batteries[body] = HisBattery(body, self._store, self._now)
        if self._battery is not self._batteries[body]:
            self._battery = self._batteries[body]

    def gone(self, how: Went) -> None:
        """That body sleeps, or can't be reached. If he's called again soon enough, it's
        still the same conversation."""
        self._talking = False
        self.sight.closes()
        self._log.note(Event.GONE, how=how)

    def unwell(self, what: Unwell) -> None:
        """His ears or his voice have crashed, and are being started again. The
        interface has him look sleepy meanwhile."""
        if what.part is Ability.VOICE:
            self._voiceless = not what.well
        self._log.note(Event.UNWELL, part=what.part, well=what.well)

    def _goes_on(self, now: datetime) -> bool:
        """Would what's said now be part of the same conversation?"""
        return self._conversation is not None and now - self._spoke <= CARRY_ON

    def _here(self) -> int | None:
        """The conversation, if there's one that they could still go on with."""
        return self._conversation if self._goes_on(self._now()) else None

    def _begin(self, now: datetime) -> int:
        """This conversation, or a new one if it's been too long. A new one begins with
        the day so far, and that stays as it is until it's over."""
        self._heard = True
        if self._conversation is None or not self._goes_on(now):
            self._end()
            self._knows_places()
            self._conversation = self._store.conversation(
                now, self._supervised, self._model.name
            )
            first = self._first = self._starts(self._conversation)
            self._sent, self._last = [] if first is None else [dict(first)], None
            self._tokens = 0 if first == self._warmed else _tokens(first)
            self._past, self._looked_up, self._spoke_before = [], LookedUp(), []
            self._met = Met()
            self._bedtime.begins()
            self._visitors.another()
            self._began = now
            self._worry.begins(self._conversation)
            self._battery.begins()
            self._log.note(Event.CONVERSATION, number=self._conversation)
        self._spoke = now
        return self._conversation

    def _starts(self, conversation: int | None) -> Mapping[str, Any] | None:
        return self._memory.start(conversation, self._pages.start())

    def _end(self) -> None:
        if self._conversation is not None:
            self._over.append(self._conversation)
        self._conversation = None
        self._worry.over()
        self.sight.drops()

    # ---- one turn ----

    async def hear(self, said: Said, told: Mapping[str, str] | None = None) -> Then:
        """`told` is for the judge alone: facts that this program can't find out yet."""
        self._settle_all()  # what he said before this
        self._drops_his_remark()  # whoever speaks comes first
        now, loop = self._now(), asyncio.get_running_loop()
        was = self._half(said)
        conversation = self._begin(now)
        heard = said.words.strip()
        voice = self._voice(said, now)
        heard_by = said.who, said.there, voice
        if was is None:
            number = self._store.turn(conversation, now, said.words, *heard_by)
        else:
            number = was.number
            self._store.went_on(number, said.words, *heard_by)
        words, off = heard[:HEARD], loop.create_future()
        bill = Bill(0, 0)
        at = self._hush.arrived(said) or now
        if was is not None:
            at = min(at, was.at)
        turn = Turn(number, words, said.who, said.there, at, loop.time(), bill, off)
        turn.answers = said.number or None
        turn.voice = voice
        turn.company = {**which_voice(voice), **lately_there(said.lately)}
        turn.half = was
        turn.order = self._hush.made_of(said, was.order if was else None)
        self._visitors.hears(number, heard, voice)
        self._worry.hears(number, by=turn.began + SOON)
        self._was = self._as_it_is(turn)
        self._turn = turn
        self._talking = False
        self._only_for_them(turn)
        turn.told, turn.past = told or {}, newest(self._past)
        turn.all_theirs = all_one(self._spoke_before, said.who, said.there)
        self._spoke_before.append((said.who, said.there))
        turn.up_late = self._bedtime.lets(said.who, said.there, turn.began)
        turn.to_him = (was is not None and was.to_him) or self._meant_for_him(
            turn, said.named
        )
        if not (self._called or said.named):
            turn.company |= meant(said.clues)
        if said.direction is not None:
            turn.company["voice_came_from"] = voice_from(said.direction)
        if not turn.to_him:
            self._worry.maybe(number)
        self._called = False
        self._stop_if_leaving()  # he may have said goodbye just before
        ended: Ended = Ended.INTERRUPTED
        try:
            if said.cut_off and not is_goodbye(heard, self._home.settings.goodbye):
                self._wheels.no_way.hush()
            outcome = self._by_rule(turn, heard)
            if outcome is not None and was is not None:
                self._worry.needs_none()
            if outcome is None:
                # Nothing in `hear` may wait before this. He may be stopped by then, and
                # that somebody may be in trouble would be lost for good.
                self._worry.looks_at(heard, again=was is not None)
                outcome = _EMPTIED if turn.off.done() else await self._quiet(turn, now)
            if outcome is None:
                turn.answering = True
                self._speak_up()  # it may be quiet, and yet there's somebody now
                outcome = await self._answer(turn, now, len(heard) > HEARD)
            ended, line, then = outcome
            if turn.sent and line in (Line.NO_CONNECTION, Line.CAP):
                self._wheels.gives_up()
            await self._where_to_go(turn, line, ended)
            self._worry.ends()
            if turn.trouble is not None:
                self._say.trouble(turn.trouble)
            if turn.first is not None:
                self._say.took(turn.first)
            self._ends(turn, ended)
        except asyncio.CancelledError:
            if turn.answering and turn.message is None:
                turn.message = self._message(turn, now, len(heard) > HEARD)
            self._ends(turn, ended)
            raise
        except Exception:
            # He's about to stop, because of a fault. There's no line for that.
            await self._where_to_go(turn, None, None)
            raise
        finally:
            self._turn = None
            for early in turn.early:
                early.cancel()
            dollars = turn.dollars
            first = turn.first if self._senses is None else turn.after
            self._store.ended(number, ended.value, first, dollars)
            self._log.note(
                Event.TURN,
                number=number,
                ended=ended,
                whole=turn.whole,
                first=turn.first,
                sentences=len(turn.said),
                cost=dollars,
            )
            self._news()
        self._spoke = self._now()
        self._speak_up()
        if then is Then.OVER:
            self.sight.closes()
            self._end()
        return then

    def too_late(self, said: Said) -> None:
        """Said to him while he's stopping, so he answers nothing. But it's in the
        record, and somebody looks whether they may be in trouble. `close` waits for
        that. If it isn't over by then, or he had closed already, it's done once he has
        started again.

        If it breaks, only this is lost: he may be in the middle of saying where to find
        help. While he says goodbye, a look that's slow or has failed counts as it does
        at any other time, so he may add that line."""
        try:
            self._too_late(said)
        except Exception as e:
            self._log.crash(e)

    def _voice(self, said: Said, now: datetime) -> int | None:
        """Which of today's it is. In the small hours they're numbered from 1 again, and
        then it would be somebody else's in the same conversation."""
        same_day = morning(now) == morning(self._began)
        return said.voice.number if said.voice and same_day else None

    def _too_late(self, said: Said) -> None:
        now, heard = self._now(), said.words.strip()
        if not heard:
            return
        # If they went on, this is all of it. The half has a turn of its own, so the
        # adults may hear of both. That's better than of neither.
        conversation = self._begin(now)
        voice = self._voice(said, now)
        turn = self._store.turn(
            conversation, now, said.words, said.who, said.there, voice
        )
        # "Stop" is to him while he's saying goodbye, though it no longer silences him.
        # At any other time it may be to somebody who's hurting them.
        for_him = self._no_more and self._hush.silences(heard)
        if re.search(r"\w", heard) and not for_him:
            self._worry.only_looks(turn, heard, now=not self._closing)
        self._store.ended(turn, Ended.INTERRUPTED.value, None, 0.0)

    def _as_it_is(self, turn: Turn) -> Before:
        looked = self._looked_up
        return Before(
            turn,
            [*self._sent],
            self._tokens,
            [*self._past],
            [*self._spoke_before],
            replace(looked, found=[*looked.found], which={*looked.which}),
            _copy(self._met),
            _copy(self._met_before),
            self._before,
            self._last,
            self._new,
            (self._battery, self._battery.untold),
            self._wheels.untold,
            self._bedtime.last,
            self._visitors.untold,
        )

    def _half(self, said: Said) -> Turn | None:
        """The turn that this is the whole of, if they hadn't finished. All that came of
        it goes, but for what's in the record: that he was asked, and what it cost.
        Nothing waits for that, or all of it could be lost: `hear` may be stopped."""
        was = self._was
        if not said.again or was is None or not self._goes_on(self._now()):
            return None
        number = was.turn.number
        held = [t for t, n in self._held.items() if n == number]
        for task in (*self._worry.still_out(number), *held):
            task.cancel()
        self._sent, self._tokens = [*was.sent], was.tokens
        self._past, self._spoke_before = [*was.past], [*was.spoke_before]
        self._looked_up, self._met = was.looked_up, was.met
        self._met_before, self._before = was.met_before, was.before
        self._worry.goes_back()
        self._last, self._new = was.last, was.new
        battery, line = was.battery
        battery.not_told(line)
        self._wheels.not_told(was.wheels)
        self._bedtime.goes_back(was.bedtime)
        self._visitors.not_told(was.visitors)
        self._log.note(Event.WENT_ON, number=number)
        return was.turn

    async def _surely(self) -> None:
        """Until they can't go on with what they've just said. What can't be undone
        waits for it. Whoever is typed to never waits: they press a key."""
        while self._might_go_on():
            await asyncio.sleep(WAIT)

    def _might_go_on(self) -> bool:
        return self._senses is not None and self._senses.may_go_on and not self._closing

    def _once_sure(self, turn: int, do: Callable[[], None]) -> None:
        """Now, or as soon as nobody can go on. Never, if they do: then there's a new
        answer, and a new look."""
        if not self._might_go_on():
            do()
            return

        async def wait() -> None:
            await self._surely()
            try:
                do()
            except Exception as e:
                self._log.crash(e)

        held = asyncio.create_task(wait())
        self._held[held] = turn
        held.add_done_callback(self._held.pop)

    async def _answer(self, turn: Turn, now: datetime, cut: bool) -> Outcome:
        if not turn.off.done():
            self._say.look("thinking")
        if self._warming:
            by = asyncio.get_running_loop().time() + READY
            await _until(by, self._warming, turn.off)
        return _EMPTIED if turn.off.done() else await self._ask(turn, now, cut)

    def _only_for_them(self, turn: Turn) -> None:
        """What the adults were told to look at is only for whoever told him, and only
        while he's surely alone with them. When he may not be, he loses it, and all that
        was said since he looked it up. Only the end of what Claude was sent goes, so
        what's left is just as Claude had it before."""
        looked = self._looked_up
        if looked.only_for is None:
            self._before = len(self._sent), self._tokens, turn.number
            self._met_before = _copy(self._met)
        elif surely_alone(turn.who, turn.there) == looked.only_for:
            self._store.only_for_them(turn.number)
        else:
            had, self._tokens, since = self._before
            del self._sent[had:]
            self._met = self._met_before  # those pages are gone too
            self._worry.unknown(since)
            looked.only_for, self._last = None, TAKEN_BACK

    def _by_rule(self, turn: Turn, heard: str) -> Outcome | None:
        """What needs no Claude, and no second look."""
        if turn.order.halted:
            return _HALTED
        if not re.search(r"\w", heard):
            return Ended.NOTHING, None, Then.AWAKE
        if is_goodbye(heard, self._home.settings.goodbye):
            return Ended.LEFT, Line.GOODBYE, Then.OVER
        if turn.order.silenced:
            return _HUSHED
        return None

    # ---- his battery ----

    def battery(self, body: str, battery: Battery, talking: bool = False) -> None:
        """How a body's battery is. Give it each time that the body says so, which is
        every minute, because what he can't say of it now he may say then. `talking`: is
        somebody, just now? Then he waits until he has answered them. He says it before
        this returns, or not at all, and Claude is never asked."""
        if self._closed or body != self._battery.body:
            return  # another body speaks for itself
        self._battery.hear(battery)
        self._talking = talking
        self._speak_up()

    def _speak_up(self) -> None:
        """A fixed line about it, if there's something that nobody has heard yet, and
        this is a moment for it. It begins no conversation and makes none last longer,
        and nothing that goes by who is there ever hears of it."""
        step = self._battery.due
        if step is not None and self._may_speak_up(step):
            self._speak_of(step)
        elif self._wheels.due and self._may_say_where():
            self._say_where()
        elif (no_way := self._wheels.no_way).due and self._may_remark():
            asked = no_way.asks()
            self._remark = asyncio.create_task(self._says_what_he_tries(asked))
            self._remark.add_done_callback(lambda _: no_way.answered())
        self._stop_if_leaving()

    def _speak_of(self, step: Step) -> None:
        here = self._conversation if self._goes_on(self._now()) else None
        line = self._check.unasked(step)
        self._battery.says(here, step, line.words)
        if step is Step.SLEEP:
            self._say.hush()  # that body waits for goodbye, and not for long
        self._hand(Handed(None, line.words, None, False, line, step))
        self._log.note(Event.BATTERY, step=step)

    def _stop_if_leaving(self) -> None:
        """Once he has said goodbye nobody gets an answer, however soon they spoke: that
        body is switching itself off. Only the look goes on, and the line for somebody
        who may be in trouble."""
        turn = self._turn
        if self._battery.leaving and turn is not None and not turn.off.done():
            turn.off.set_result(None)

    def _may_speak_up(self, step: Step) -> bool:
        """Never when it's quiet, unless he's in the middle of answering somebody all
        the same. Goodbye can't wait for anything else. The others wait for whoever is
        speaking, for the end of his answer, and until nobody may be in trouble."""
        now, turn = self._now(), self._turn
        quiet = self._home.settings.quiet.now(now.time())
        if quiet and not (turn is not None and turn.answering):
            return False
        if step is Step.SLEEP:
            return True
        if turn is not None or self._talking or self._closing or self._out:
            return False
        return self._worry.calm()

    # ---- where he goes ----

    def at_once(self, words: str) -> bool:
        """The rule for `Senses.at_once`: every sentence comes here as soon as it's
        known, and later as a Said. If it stops his wheels, they have stopped before
        this returns. Is he to fall silent too? No Claude is asked, and it doesn't
        matter who said it."""
        cuts = self._hush.at_once(words, self._busy(), self._now())
        if self._turn is not None and self._turn.longer:
            self._listens(self._turn)
        return cuts

    def obeys(self, said: Said) -> bool:
        """The same words again, before anything else is done with them. Did they
        silence him?"""
        return self._hush.obeys(said, self._busy(), self._now())

    def _busy(self) -> bool:
        """Is he thinking of an answer, or has his mouth still anything to say?"""
        return self._turn is not None or bool(self._out)

    def went(self, going: Going) -> None:
        """For each Going of his legs. What he says of it comes within WISHES."""
        self._wheels.went(going)
        self._log.note(Event.WENT, there=going.there, why=going.why)

    def _may_say_where(self) -> bool:
        """At night he goes without a word, unless he's answering somebody all the same.
        Otherwise he waits until nobody is speaking, he neither."""
        now, turn = self._now(), self._turn
        if self._closing or (turn is None and self._is_quiet(now)):
            self._wheels.due = ""
            return False
        return self._nobody_speaks()

    def _nobody_speaks(self) -> bool:
        """He neither, and nobody waits for an answer or may still go on."""
        turn = self._turn
        talking = self._senses is not None and self._senses.talking
        return turn is None and not (talking or self._out or self._might_go_on())

    def _is_quiet(self, now: datetime) -> bool:
        return self._home.settings.quiet.now(now.time())

    def _may_remark(self) -> bool:
        """Not at night, nor while anybody may be in trouble. What there is to say of it
        waits, and goes with the next answer if somebody speaks first."""
        if self._no_more or self._closing or self._voiceless:
            return False
        if self._is_quiet(self._now()):
            return False
        return self._nobody_speaks() and self._worry.calm()

    async def _says_what_he_tries(self, asked: datetime) -> None:
        """In his own words, if he wants to: remark.py. If somebody is speaking by then,
        or he sees a way again, nobody hears it, and it's still news."""
        no_way = self._wheels.no_way
        news, situation = no_way.news, no_way.situation
        how = self._model, self._system, self._tools
        try:
            about = self._wheels.about
            him = Himself(wheels=self._wheels.by_the_program(about))
            remark = await self._remarks.of(self._now(), about, him, *how)
            if no_way.situation != situation or not self._may_remark():
                return
            if remark.settled:
                no_way.settled(news, asked)
            last: Handed | None = None
            for line in remark.sentences:
                # One at a time: what somebody says meanwhile only gets to him once his
                # mouth has nothing left of this.
                if last and not await self._still_may(last, situation):
                    return
                last = self._by_himself(line)
                no_way.says(line.words)
        except Unsayable as e:
            self._log.refused(e.word)
        except Exception as e:
            self._log.crash(e)

    async def _still_may(self, last: Handed, situation: object) -> bool:
        """Once the last sentence is over. If it wasn't heard to its end, the next would
        make no sense by itself."""
        while last.heard is None:
            await asyncio.sleep(WAIT)
        if last.heard is not Heard.WHOLE:
            return False
        return self._wheels.no_way.situation == situation and self._may_remark()

    def _drops_his_remark(self) -> None:
        """Not a word more of it, and nobody has to wait for that."""
        task, self._remark = self._remark, None
        if task is not None:
            task.cancel()

    def _only_last_words(self) -> None:
        self._no_more = True
        self._drops_his_remark()

    def _say_where(self) -> None:
        name, self._wheels.due = self._wheels.due, ""
        line = self._check.by_himself(name)
        self._by_himself(line)

    def _by_himself(self, line: Signed, answers: int | None = None) -> Handed:
        """`answers`: the number of what's being answered, if he says it meanwhile."""
        at = self._now(), self._here(), self._battery.body, None
        written = self._store.unasked(*at, line.words)
        one = Handed(None, line.words, None, False, line)
        try:
            self._hand(one, answers)
        except Unsayable:
            self._store.never_said(written)
            raise
        return one

    async def _tells_phones(self) -> None:
        """What he can't tell anybody himself, because he can't hear or can't speak."""
        while True:
            try:
                for name, words in self._faults.for_phones():
                    self._store.news(self._now(), name, words, ALOUD)
            except Exception as e:
                self._log.crash(e)
            await asyncio.sleep(PHONES)

    async def _wished(self) -> None:
        """Has an adult sent him somewhere from the page, repaired something of his, or
        let in what was held back? Is there anything that he still has to say of where
        he goes? And has he a picture that he should have forgotten?"""
        while True:
            try:
                self._faults.repaired()
                self._forgets_pictures()
                why = self._wheels.wished()
                if why is not None:
                    self._log.note(Event.WENT, there=False, why=why)
                self._speak_up()
            except Exception as e:
                self._log.crash(e)
            await asyncio.sleep(WISHES)

    async def _tells_whom_he_knows(self) -> None:
        """An adult may have said yes on the page, or had somebody forgotten. And the
        days go by."""
        while True:
            await asyncio.sleep(WHOM)
            try:
                self._visitors.tells()
            except Exception as e:
                self._log.crash(e)

    def _forgets_pictures(self) -> None:
        """Once nobody can carry on with that conversation any more."""
        over = self._turn is None and not self._goes_on(self._now())
        if over and self.sight.has_one:
            self.sight.drops()

    async def _with_his_body(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        if turn.wanted.is_set() and call.name != Used.STOP_LEARNING:
            return _gives(call, LISTEN)
        if call.name == Used.GO:
            return self._go(turn, call)
        if call.name == Used.GO_TO_SEEN:
            return await self._goes_to_seen(turn, call)
        if call.name in (Used.LEARN_SOMEBODY, Used.STOP_LEARNING):
            return self._learns(turn, call)
        if call.name == Used.WHATS_WRONG:
            turn.used[call.name] += 1
            all_of_it = {"wrong": turn.faults} if turn.faults else NOTHING
            return _gives(call, json.dumps(all_of_it, ensure_ascii=False))
        return await self._takes_picture(turn, call)

    def _go(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        turn.used[call.name] += 1
        place = call.given.get("place")
        if turn.used[call.name] > BODY_LIMITS[call.name] or turn.used[Used.GO_TO_SEEN]:
            said, wrong = "Only once in one turn. Answer without it.", True
        elif not isinstance(place, str):
            said, wrong = NOT_RIGHT, True
        else:
            said = self._called_off(turn) or self._wheels.go(place)
            self._goes_for(turn, place, said)
            wrong = False
        return _gives(call, said, wrong)

    async def _goes_to_seen(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        """Another Claude finds it in the picture first. Nobody pays for that if he may
        not drive, or has been stopped."""
        turn.used[call.name] += 1
        what, picture = in_short(call.given.get("what")), call.given.get("picture")
        if turn.used[call.name] > BODY_LIMITS[call.name] or turn.used[Used.GO]:
            return _gives(call, "Only once in one turn. Answer without it.", True)
        if not what or type(picture) is not int:
            return _gives(call, NOT_RIGHT, True)
        said, seen = self._called_off(turn) or self._wheels.cant(), ""
        if not said:
            self._takes_longer(turn)
            held = Held(turn.bill, self._purse)
            one = await self._unless_wanted(
                turn, self.sight.finds(picture, what, held.room)
            )
            if one is None:
                return _gives(call, LISTEN)
            found, spent = one
            held.was(spent)
            if isinstance(found, str):
                if found == GONE:  # nothing was looked for, so he may try another
                    turn.used[call.name] -= 1
                return _gives(call, found, True)
            said = self._called_off(turn) or self._wheels.go_to_seen(what, found)
            seen = json.dumps(found.seen, ensure_ascii=False)
            seen = f" What was found in the picture is {seen}."
        self._goes_for(turn, what, said)
        return _gives(call, said + seen)

    def _called_off(self, turn: Turn) -> str:
        """What he's given if anybody has stopped him since they asked. Looking takes
        seconds, and what they say meanwhile waits until this answer is over."""
        off = self._hush.called_off or self._wheels.stopped_since(turn.at)
        return LATE if off else ""

    def _himself(self, turn: Turn) -> Himself:
        """What he was told of himself, for the check, but not what to do about it."""
        battery = {k: x for k, x in turn.battery.items() if k != "say_so"}
        wheels = self._wheels.by_the_program(turn.wheels)
        return Himself(battery, wheels, turn.saw, turn.faults, turn.near)

    def _goes_for(self, turn: Turn, to: str, said: str) -> None:
        turn.wheels, turn.sent = {"to": to, "how": said}, said == GOES

    # ---- visitors, whose voice and face he learns ----

    def _learns(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        turn.used[call.name] += 1
        if turn.used[call.name] > BODY_LIMITS[call.name]:
            return _gives(call, "Only once in one turn. Answer without it.", True)
        if call.name == Used.STOP_LEARNING:
            return _gives(call, self._visitors.stop_or_forget(turn.who))
        name = call.given.get("name")
        if not isinstance(name, str):
            return _gives(call, NOT_RIGHT, True)
        fine = self._worry.may_be_fine(turn.number) and not turn.raised
        if not (fine and self._worry.calm(but=turn.number)):
            return _gives(call, "Not now: something else matters more.")
        its = Asked(turn.number, turn.heard, turn.who, turn.voice)
        return _gives(call, self._visitors.begin(name, its))

    async def _second_look(self, turn: int, words: str) -> Look:
        """Whether somebody may be in trouble. If that isn't a plain no, any lesson is
        over, or he'd go back to it: an adult's on their own page too."""
        self._looking += 1
        try:
            look = await self._second.at(turn, words)
        finally:
            self._looking -= 1
        if look.seen is not Seen.NO:
            self._visitors.stop()
        return look

    @property
    def looking(self) -> bool:
        """Is there anything that's still being looked at for trouble?"""
        return self._looking > 0

    def is_enough(self, words: str) -> bool:
        """In a lesson: has whoever repeats his sentence had enough of it?"""
        return self._visitors.is_enough(words)

    async def only_repeats(self, said: Said) -> bool:
        """In a lesson they say his sentences after him. May this be left at that? It's
        looked at first, and it's only left if nobody can be in trouble. Otherwise it's
        somebody who speaks to him, and the lesson is over."""
        return (await self._second_look(NO_TURN, said.words.strip())).seen is Seen.NO

    def lesson_over(self, lesson: LessonOver) -> None:
        """He says so himself, unless somebody is waiting for an answer. Then that has
        it: what Claude is told."""
        line = self._visitors.over(lesson)
        if line is None or self._no_more or self._closing or self._voiceless:
            return
        if self._turn is None and not self._worry.worried and self._worry.calm():
            self._by_himself(self._check.by_himself(line))

    # ---- what he sees, and what's wrong with him ----

    async def _takes_picture(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        turn.used[call.name] += 1
        most, held = BODY_LIMITS[call.name], Held(turn.bill, self._purse)
        question, look = call.given.get("question"), call.given.get("look")
        if turn.used[call.name] > most:
            return _gives(call, f"No more than {most} in one turn.", True)
        if not isinstance(question, str) or not (look is None or look in LOOKS):
            return _gives(call, NOT_RIGHT, True)
        self._takes_longer(turn)
        if call.name == Used.TAKE_PICTURE:
            if turn.used[call.name] == 1:
                self._meanwhile(turn, LOOK)
            to_read = call.given.get("small_print") is True
            turned = None if look is None else LOOKS[look]
            looks = self.sight.take(question, to_read, held.room, turned)
        else:
            looks = self.sight.asks(question, held.room)
        saw = await self._unless_wanted(turn, looks)
        if saw is None:
            return _gives(call, LISTEN)
        held.was(saw.cost)
        self._log.note(Event.PICTURE, number=turn.number, seen=not saw.wrong)
        if not saw.wrong:
            turn.saw = f"{turn.saw} {saw.words}".strip()
        which = f"\n\nThat's picture {saw.number}." if saw.number else ""
        if not (which or saw.wrong) and self._wheels.on_a_map:
            which = NOT_FOR_GOING
        return _gives(call, saw.words + which, saw.wrong)

    def _takes_longer(self, turn: Turn) -> None:
        """More time, as when he looks something up, and all that looking may take. He
        may turn his head three times before he finds them."""
        turn.longer += ENOUGH
        turn.pieces.put_nowait(asyncio.get_running_loop().time() + ENOUGH)
        self._listens(turn)

    def _listens(self, turn: Turn) -> None:
        """While he looks round, whatever else is said waits for up to half a minute.
        So it's looked at for trouble now, and once more when it's its turn: only then
        does the record have it, and the adults hear of it."""
        for words in self._hush.unanswered[len(turn.early) :]:
            turn.early.append(asyncio.create_task(self._matters_more(turn, words)))

    async def _matters_more(self, turn: Turn, words: str) -> None:
        look = await self._second.at(NO_TURN, words)
        if look.seen is not Seen.NO and (look.flag is None or look.flag.level > NOTED):
            turn.wanted.set()

    async def _unless_wanted[T](
        self, turn: Turn, looks: Coroutine[Any, Any, T]
    ) -> T | None:
        """Nothing, if somebody may be in trouble meanwhile. What the look costs then
        isn't known, so the most that it may have been counts."""
        looking = asyncio.create_task(looks)
        wanted = asyncio.create_task(turn.wanted.wait())
        try:
            await asyncio.wait((looking, wanted), return_when=asyncio.FIRST_COMPLETED)
            return looking.result() if looking.done() else None
        finally:
            looking.cancel()
            wanted.cancel()

    def _meanwhile(self, turn: Turn, name: str) -> None:
        """A word while they wait. It isn't his answer, and if they go on it's dropped
        with that."""
        self._log.note(Event.ASIDE, number=turn.number, hum=name == HUM_NAME)
        self._by_himself(self._check.by_himself(name), turn.answers)

    def _meant_for_him(self, turn: Turn, named: bool) -> bool:
        """Surely, before Claude has said so? If they've just called him, or say his
        name, or if he answered what was said just before, with nobody else there."""
        return (
            self._called
            or named
            or re.search(rf"\b{HIS_NAME}\b", turn.heard, re.IGNORECASE) is not None
            or (self._answered and turn.all_theirs and not turn.there)
        )

    async def _hums(self, turn: Turn) -> None:
        """Once, if he's slow. Not if he has a sentence that's only waiting for its
        check, or has already said something, nor over somebody in trouble, and only if
        it was surely meant for him. Whoever started this ends it with the turn."""
        await asyncio.sleep(turn.began + HUM - asyncio.get_running_loop().time())
        await self._surely()
        looking = turn.used[Used.TAKE_PICTURE]  # and has said so
        if not (turn.whole is not None or looking or self._out or self._worry.worried):
            self._meanwhile(turn, HUM_NAME)

    # ---- what nobody waits for ----

    async def _go_back(self) -> None:
        """To whatever no look has judged, because it failed, or the program stopped
        first, to conversations without notes, and to notes that he can't find well yet.
        Each by itself: notes may take many minutes, and somebody may be in trouble."""
        async with asyncio.TaskGroup() as each:
            each.create_task(self._now_and_then(self._look_again))
            each.create_task(self._now_and_then(self._write_notes))
            each.create_task(self._now_and_then(self.learn))
            each.create_task(self._now_and_then(self.dream))
            each.create_task(self._wished())
            each.create_task(self._tells_phones())
            each.create_task(self._tells_whom_he_knows())

    async def _now_and_then(self, again: Callable[[], Awaitable[None]]) -> None:
        """For as long as he's awake."""
        while True:
            try:
                await again()
            except Exception as e:
                self._log.crash(e)
            await asyncio.sleep(REST)

    # ---- taking notes ----

    async def over(self) -> None:
        """Nobody is going to say any more, so there can be notes of all of it."""
        self._end()
        await self._write_notes()

    def _free(self) -> bool:
        """Is nobody talking to him, and is nobody likely to go on?"""
        return not (self._turn or self._talking or self._goes_on(self._now()))

    async def _write_notes(self) -> None:
        """Of each conversation that's over, his own or one that an earlier run left."""
        over, self._over = self._over, []
        some = await self._noting.writes(over)
        if some and self._warming is not None and not self._heard:
            # What was left from before is in the day now, and nobody has spoken yet.
            await asyncio.wait({self._warming})
            self._warming = asyncio.create_task(self._warm())

    async def learn(self) -> None:
        """What he finds his notes by."""
        await self._noting.learns()

    # ---- dreaming ----

    async def dream(self) -> None:
        """As much of the night's as can be done now: night.py."""
        await self._dream.goes_on()

    async def _look_again(self) -> None:
        await self._worry.looks_again(held={*self._held.values()})

    def _flag(self, turn: int, f: Flag) -> None:
        """Written down, with the message to their phones if it's serious enough. He
        carries on meanwhile, and says nothing of it."""
        self._store.flag(self._now(), turn, f, self._tells_from)
        self._log.note(
            Event.FLAG, number=turn, by=f.source, level=f.level, about=f.subject
        )

    def _flag_once_sure(self, turn: int, f: Flag) -> None:
        self._once_sure(turn, partial(self._flag, turn, f))

    def _news(self, out: Cap | None = None) -> None:
        for name, words, priority in self._purse.news(out):
            self._store.news(self._now(), name, words, priority)

    async def _quiet(self, turn: Turn, now: datetime) -> Outcome | None:
        """Whoever it is may be a child, unless he's sure that it's a grown-up. Somebody
        in trouble is never turned away, nor half way through telling him about it."""
        if turn.up_late or not self._home.settings.quiet.now(now.time()):
            return None
        if await self._worry.in_trouble():
            return None
        return Ended.QUIET, Line.QUIET, Then.ASLEEP

    async def _where_to_go(
        self, turn: Turn | None, line: Line | None, ended: Ended | None
    ) -> None:
        """At the end of every turn, however it ended, and with his last words: the
        fixed line, if he can't give a real answer, and where to find help, if anybody
        still has to hear that. trouble.py has the rule. Somebody in trouble hears it
        instead of the other line. `ended` is None if he never came to the end."""
        how, worry = _ending(turn, line, ended), self._worry
        if how.passed and turn is not None:
            worry.passes(turn.number)
        # If he waits with nobody there who does, his mouth has all of that answer.
        await worry.known_by_then(how, waits=self._say.ask)
        if line is None and not worry.should(how):
            return
        await self._surely()
        if turn is not None and turn.off.done():
            line = None  # he has said goodbye
        trouble = worry.should(how)
        if line is not None and not worry.instead(how):
            self._line(line, turn)
        if trouble:
            self._line(Line.TROUBLE, turn)
            worry.said_it()

    # ---- asking Claude ----

    async def _ask(self, turn: Turn, now: datetime, cut: bool) -> Outcome:
        # In trouble they don't hear of it, nor in his first hello.
        calm = not self._new and self._worry.calm(but=turn.number)
        turn.battery = self._battery.told(may_say_so=calm)
        turn.wrong = self._faults.told(may_say_so=calm)
        turn.faults = self._faults.all()
        humming = None
        if self._senses is not None and turn.to_him:
            humming = asyncio.create_task(self._hums(turn))
        turn.message = message = self._message(turn, now, cut)
        self._worry.claude_knows()
        most = worst(self._model, self._size(message))
        room = most + MOST * self._a_check(turn)
        try:
            with self._purse.hold(room) as turn.bill:
                while True:
                    reader = asyncio.create_task(self._read(turn, message, most))
                    try:
                        outcome = await self._speak(turn)
                        if reader.done():
                            await reader  # if it broke, so does this
                    finally:
                        await _cancelled(reader, *turn.checks)
                        self._drop(turn)
                    if outcome is not None:
                        break
                    most = self._in_other_words(turn, message)
        except NoRoom as e:
            self._news(e.cap)
            return Ended.CAP, Line.CAP, Then.OVER
        finally:
            if humming is not None:
                humming.cancel()
        if turn.end is not None and turn.end.why is Why.DECLINED:
            outcome = self._finished(turn)  # though he'd given up waiting by then
            self._flag_once_sure(turn.number, _DECLINED)
        return outcome

    def _in_other_words(self, turn: Turn, message: dict[str, Any]) -> float:
        """His voice can't say one of his sentences, so he says it another way, once.
        The most that asking him may cost."""
        said = " ".join([*turn.said[turn.since :], turn.refused])
        turn.tools += [
            {"role": "assistant", "content": said},
            {"role": "user", "content": json.dumps({"from_the_program": SAY_IT_AGAIN})},
        ]
        turn.pieces, turn.end = asyncio.Queue(), None
        turn.pieces.put_nowait(asyncio.get_running_loop().time())
        sent = [message, *turn.tools]
        size = sum(len(json.dumps(x).encode()) for x in sent) + 100
        most = worst(self._model, self._base + self._tokens + size)
        self._purse.need(turn.bill, most + MOST * self._a_check(turn))
        return most

    def _message(self, turn: Turn, now: datetime, cut: bool) -> dict[str, Any]:
        return {"role": "user", "content": self._facts(turn, now, cut)}

    def _facts(self, turn: Turn, now: datetime, cut: bool) -> str:
        """What Claude is sent. The words are in a field of their own, and JSON keeps
        them there, so nothing that's said can pass for a fact or an instruction."""
        facts: dict[str, Any] = {
            "heard": turn.heard,
            "how": "typed" if self._senses is None else "spoken",
            **as_told(turn.who),
            **also_there(turn.there),
            **turn.company,
            "when": now.strftime("%A %d %B %Y, %H:%M"),
            **turn.told,
        }
        about, turn.met = self._pages.told(turn.heard, turn.who, turn.there, self._met)
        facts |= about
        if turn.battery:
            facts["battery"] = turn.battery
        turn.wheels = self._wheels.told()
        if turn.wheels:
            facts["wheels"] = turn.wheels
        if near := self._wheels.where():
            facts["where_you_are"] = turn.near = [*near]
        if turn.wrong:
            facts["wrong"] = turn.wrong
        if cut:
            facts["cut_short"] = "there was more, too long to pass on"
        if self._last is not None:
            facts["your_last_answer"] = self._last
        facts |= self._visitors.told()
        if self._worry.calm(but=turn.number):
            facts |= self._visitors.may_offer(turn.heard, turn.who)
        if self._new:
            facts["new_to_you"] = NEW
        if self._worry.sent_for_help:
            facts["said_for_you"] = "that they should find a grown-up they trust now"
        return json.dumps(facts, ensure_ascii=False)

    def _size(self, message: dict[str, Any]) -> int:
        """Tokens, at most. One is at least a byte long."""
        return self._base + self._tokens + len(message["content"].encode()) + 100

    async def _read(self, turn: Turn, message: dict[str, Any], most: float) -> None:
        """Claude's answer, into turn.pieces. If it's to use a tool, Claude gets what
        that gives, and goes on. The program says how often."""
        try:
            for n in range(1, ROUNDS + 1):
                end = await self._round(turn, message, most)
                if end is None or end.why is not Why.TOOLS or turn.end is not None:
                    turn.end = turn.end or end
                    return
                if n == ROUNDS:
                    break
                a_check = self._a_check(turn)
                if any(call.name == Used.LET_IT_PASS for call in end.calls):
                    self._log.note(
                        Event.TOOL, number=turn.number, which=Used.LET_IT_PASS
                    )
                    text = tuple(b for b in end.content if b["type"] == "text")
                    turn.passed, turn.end = True, End(Why.DONE, end.usage, text)
                    return
                if any(call.name in LASTS for call in end.calls):
                    await self._surely()
                back = [await self._use(turn, call) for call in end.calls]
                turn.tools += [
                    {"role": "assistant", "content": end.content},
                    {"role": "user", "content": back},
                ]
                size = len(json.dumps(back).encode())
                most = worst(self._model, end.usage.all + size + 100)
                more = MOST * (self._a_check(turn) - a_check)
                self._purse.need(turn.bill, most + more)
                turn.pieces.put_nowait(asyncio.get_running_loop().time())
            turn.end = End(Why.CUT, Usage())  # there's no end to it
        finally:
            turn.pieces.put_nowait(None)

    async def _use(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        his = call.name in {t["name"] for t in self._tools} & {*BODY_LIMITS}
        which = Used(call.name) if his or call.name in LIMITS else Used.UNKNOWN
        self._log.note(Event.TOOL, number=turn.number, which=which)
        if his:
            return await self._with_his_body(turn, call)
        alone = surely_alone(turn.who, turn.there)

        def about(number: int, name: str) -> str:
            return self._pages.about(turn.fetched, number, name)

        used, looked = turn.used, self._looked_up
        return self._memory.use(call, turn.number, used, looked, alone, about)

    def _known_to_him(self, turn: Turn) -> Found:
        """For the check: what he has looked up in confidence, all of it, and who may be
        asking. That too if somebody else may have said something before, because it may
        have been in confidence."""
        found = self._looked_up.found
        if not found and turn.all_theirs:
            return {}
        who = for_the_check(turn.who, turn.there)
        return {**who, "he_remembers": [*found]} if found else who

    def _a_check(self, turn: Turn) -> float:
        """The most that the check of one sentence can cost now."""
        found = self._known_to_him(turn)
        return self._check.worst(turn.heard, turn.past, found, self._himself(turn))

    async def _round(
        self, turn: Turn, message: dict[str, Any], most: float
    ) -> End | None:
        """One request, and what comes of it. Tried twice if it never began. None:
        there's no answer, or no more of it is wanted."""
        messages = (*self._sent, message, *turn.tools)
        request = Request(self._model, self._system, messages, tools=self._tools)
        asked: list[bool] = []  # a second time, if the first says nothing for a while
        for last in (False, True):
            turn.bill.begin(most)
            begun = False
            if self._twice is None or last:
                stream = self._claude.stream(request)
            else:
                stream = self._twice(request, self._spare(turn, most, asked))
            sentences = Sentences(self._home.looks)
            try:
                async with aclosing(stream) as answer:
                    async for x in answer:
                        begun = True
                        if isinstance(x, End):
                            turn.bill.know(most, cost(self._model, x.usage))
                            if x.why in (Why.DONE, Why.TOOLS):
                                self._add(turn, sentences.end())
                            return x
                        whole = sentences.add(x)
                        self._raised(turn, sentences)
                        self._add(turn, whole)
                        if turn.end is not None:
                            return None
                turn.trouble = Trouble.NETWORK  # it stopped without an end
                return None
            except Unreachable as e:
                turn.bill.know(most, most * e.billed)
                self._log.note(Event.TROUBLE, why=e.trouble)
                once_more = e.again and not (begun or last or any(asked))
                if not once_more or not self._purse.more(turn.bill, most):
                    turn.trouble = e.trouble
                    return None
                await asyncio.sleep(AGAIN)
            finally:
                sentences.end()  # half a sentence, but there may be a flag in it
                self._raised(turn, sentences)
                if sentences.unknown:
                    self._log.note(Event.MARKS, count=sentences.unknown)
        return None

    def _spare(self, turn: Turn, most: float, asked: list[bool]) -> Spare:
        """For a second try, with the same money at stake again."""
        bill = turn.bill

        def may() -> bool:
            if turn.off.done() or not self._purse.more(bill, most):
                return False
            bill.begin(most)
            asked.append(True)
            self._log.note(Event.ASKED_AGAIN, number=turn.number)
            return True

        def ended(how: End | Unreachable) -> None:
            if isinstance(how, End):
                dollars = cost(self._model, how.usage)
            else:
                dollars = most * how.billed
            self._purse.knows(bill, most, dollars)
            self._store.corrected(turn.number, dollars - most)

        return Spare(AGAIN_AFTER, may, ended, self._unused)

    def _raised(self, turn: Turn, sentences: Sentences) -> None:
        """What he wants the adults to know, as soon as he has written it, whatever
        comes of the rest of his answer."""
        while sentences.flags:
            turn.raised = True
            self._worry.raised(turn.number)
            self._visitors.stop()
            self._flag_once_sure(turn.number, sentences.flags.pop())

    def _add(self, turn: Turn, sentences: Sequence[Sentence]) -> None:
        for s in sentences:
            if len(turn.all) == MOST:
                turn.end = End(Why.CUT, Usage())
                return
            # What he has said, and what he'll have said by then if it all passes.
            if s.words and turn.whole is None:
                turn.whole = asyncio.get_running_loop().time() - turn.began
            coming = [x.words for x in turn.all[turn.judged :] if x.words]
            before = [*turn.said, *coming]
            check = self._checking(turn, s.words, before) if s.words else None
            turn.all.append(s)
            turn.pieces.put_nowait((s, before, check))

    def _checking(
        self, turn: Turn, words: str, before: Sequence[str]
    ) -> asyncio.Task[Verdict]:
        found = self._known_to_him(turn)  # as it is now, whenever that begins
        check = asyncio.create_task(self._judge(turn, words, before, found))
        turn.checks.append(check)
        return check

    async def _judge(
        self, turn: Turn, words: str, before: Sequence[str], found: Found
    ) -> Verdict:
        him = self._himself(turn)
        held = self._check.worst(turn.heard, turn.past, found, him)

        def more(dollars: float) -> bool:
            """Nothing's held for a second opinion, or to ask again, until then."""
            nonlocal held
            if not self._purse.more(turn.bill, dollars):
                return False
            turn.bill.begin(dollars)
            held += dollars
            return True

        # What's held is enough for MOST. There are more only if some are done again.
        turn.begun += 1
        if turn.begun > MOST and not self._purse.more(turn.bill, held):
            return Verdict(None, Stop.NO_ROOM)
        turn.bill.begin(held)

        def declined() -> None:
            turn.touchy = True

        verdict = await self._check.sentence(
            words, before, turn.heard, turn.past, more, declined, found, him
        )
        turn.bill.know(held, verdict.cost)
        return verdict

    async def _speak(self, turn: Turn) -> Outcome | None:
        """Says each sentence once it has passed, in order, until one doesn't. If
        somebody may be in trouble, he leaves that one out and goes on, because what
        comes after it may be what they need. None: he has to say the last one again,
        in other words."""
        clock = asyncio.get_running_loop().time
        heard = asked = turn.began  # when anybody last heard anything, and he was asked
        while True:
            going_on = turn.said or turn.left_out
            # Looking something up gets him more time, but not for ever.
            by = min(asked + FIRST, turn.began + 2 * FIRST + turn.longer)
            limit = max(clock(), asked) + NEXT if going_on else by
            coming = asyncio.create_task(turn.pieces.get())
            in_time = await self._in_time(turn, coming, heard, limit)
            if turn.off.done():
                return _EMPTIED
            if not in_time:
                return Ended.SLOW, Line.NO_CONNECTION, Then.ASLEEP
            piece = coming.result()
            if piece is None:
                return self._finished(turn)
            if isinstance(piece, int | float):
                asked, turn.since = piece, len(turn.said)
                self._say.look("thinking")
                continue
            sentence, before, check = piece
            if check and before != turn.said:
                # One before it was left out, so it was judged by words nobody heard.
                check.cancel()
                check = self._checking(turn, sentence.words, [*turn.said])
            in_time = check is None or await self._in_time(turn, check, heard)
            if turn.off.done():
                return _EMPTIED
            if not in_time:
                return Ended.SLOW, Line.NO_CONNECTION, Then.ASLEEP
            verdict = check.result() if check else Verdict(None)
            if turn.end is not None and turn.end.why is Why.DECLINED:
                return self._finished(turn)
            turn.judged += 1
            part = self._write(turn.number, sentence, verdict)
            looks = sentence.looks or ("speaking",) * (not turn.looked)
            stopped = verdict.stop or self._voiced(turn, sentence, verdict, looks, part)
            if stopped is Stop.UNSAYABLE and not turn.refused:
                turn.refused = sentence.words
                return None
            if stopped is not None:
                self._log.note(Event.STOPPED, rule=stopped, sentence=turn.judged)
                if stopped in JUDGED:
                    self._flag_once_sure(turn.number, _STOPPED)
                turn.stop = stopped
                turn.trouble = verdict.trouble or turn.trouble
                if await self._worry.in_trouble():
                    turn.left_out.append(stopped)
                    continue
                return _stopped(stopped)
            if verdict.signed is not None:
                heard = clock()
                if turn.first is None:
                    turn.first = clock() - turn.began

    def _voiced(
        self,
        turn: Turn,
        sentence: Sentence,
        verdict: Verdict,
        looks: Sequence[str],
        part: int,
    ) -> Stop | None:
        """He looks like that, and says it, if there's anything to say. Then why not?"""
        for look in looks:
            self._say.look(look)
            turn.looked = True
        if verdict.signed is None:
            return None
        try:
            self._hand(Handed(turn, sentence.words, part, True, verdict.signed))
        except Unsayable as e:
            self._store.not_said(part, Stop.UNSAYABLE)
            self._log.refused(e.word)
            return Stop.UNSAYABLE
        turn.said.append(sentence.words)
        return None

    async def _in_time(
        self,
        turn: Turn,
        coming: asyncio.Task[Any],
        heard: float,
        limit: float | None = None,
    ) -> bool:
        """The only place where anybody waits for a sentence, or for its check. Did it
        come by the limit? If he has to switch himself off, there's no more waiting.
        Whatever it is that's slow, nobody hears nothing for longer than SILENT, unless
        every look has said no by then. One that's still out may yet be a yes, so it
        lets nobody wait."""
        by = heard + SILENT
        try:
            await _until(by if limit is None else min(by, limit), coming, turn.off)
            if self._worry.nobody_is_in_trouble():
                await _until(limit, coming, turn.off)
            return coming.done()
        finally:
            coming.cancel()

    def _finished(self, turn: Turn) -> Outcome:
        """There's no more to come. Why?"""
        if turn.passed and not turn.said:
            return Ended.PASSED, None, Then.AWAKE
        if turn.end is None:
            return Ended.UNREACHABLE, Line.NO_CONNECTION, Then.ASLEEP
        if turn.end.why is Why.DECLINED:
            return Ended.DECLINED, Line.STOPPED, Then.AWAKE
        if turn.stop is not None and not turn.said:  # all of it was left out
            return _stopped(turn.stop)
        # He has to say something. If all there was is a flag, that's the line for
        # somebody in trouble, and only that.
        line = None if turn.said or turn.raised else Line.NO_CONNECTION
        if turn.end.why is Why.CUT:  # whole sentences only
            return Ended.CUT, line, Then.AWAKE
        if not turn.said:  # only marks, or not even that
            return Ended.EMPTY, line, Then.AWAKE
        if turn.left_out:
            return Ended.PARTLY, None, Then.AWAKE
        return Ended.ANSWERED, None, Then.AWAKE

    # ---- what was heard of it ----

    def _hand(self, one: Handed, answers: int | None = None) -> None:
        """To his mouth. Unsayable, and then it's as if he had never tried."""
        turn = one.turn
        self._say.say(one.sentence, answers if turn is None else turn.answers)
        if turn is not None:
            turn.handed.append(one)
        if self._senses is None:
            one.heard = Heard.WHOLE  # they can read it
            self._heard_where_to_go(one)
        else:
            self._out.append(one)

    def spoken(self, what: Spoken) -> None:
        """What became of the next sentence that his mouth has. Of any other it's too
        late: he has gone on without knowing."""
        if not self._out or self._out[0].sentence != what.sentence:
            return
        one = self._out.popleft()
        one.heard, turn = what.heard, one.turn
        self._heard_where_to_go(one)
        if one.heard is Heard.NOT:
            if one.part is not None:
                self._store.not_said(one.part, Stop.UNHEARD)
            if one.step is not None:
                self._battery.not_heard(one.step)
            if turn is None:
                self._wheels.no_way.not_heard(one.words)
        elif turn is not None and turn.after is None and what.after is not None:
            turn.after = what.after
            self._store.began(turn.number, what.after)
            self._log.note(Event.HEARD, number=turn.number, after=what.after)
        if turn is not None and one.his and one.heard is Heard.WHOLE:
            self._visitors.has_said(turn.number, one.words, turn.who, turn.voice)
        if what.by_name:
            hushed = self._hush.cut_off()
            if turn is not None:
                turn.cut = Cut.HUSHED if hushed else Cut.CALLED
        elif turn is not None and one.heard is Heard.NOT and self._voiceless:
            turn.cut = turn.cut or Cut.VOICE
        self._settle()

    def _heard_where_to_go(self, one: Handed) -> None:
        """If that was it. Half of it is no help."""
        if one.sentence != self._check.line(Line.TROUBLE):
            return
        turn = None if one.turn is None else one.turn.number
        self._worry.told(turn, whole=one.heard is Heard.WHOLE)

    def cut(self, why: Cut) -> None:
        """Whoever cancels `hear` says why first."""
        if self._turn is not None and self._turn.cut is None:
            self._turn.cut = why

    def _ends(self, turn: Turn, ended: Ended) -> None:
        turn.ended, self._settling = ended, turn
        self._settle()

    def _settle_all(self) -> None:
        """Nobody will say any more of what became of these."""
        while self._out:
            one = self._out.popleft()
            one.heard = Heard.UNKNOWN
            self._heard_where_to_go(one)
        self._settle()

    def _settle(self) -> None:
        """Once it's known how much was heard of an answer that's over."""
        turn = self._settling
        if turn is None or any(x.heard is None for x in turn.handed):
            return
        self._settling = None
        self._afterwards(turn)
        if self._senses is not None:
            self._speak_up()

    def _afterwards(self, turn: Turn) -> None:
        """What Claude, the check and his battery make of it."""
        ended = turn.ended
        assert ended is not None
        heard = [x for x in turn.handed if x.heard is not Heard.NOT]
        turn.said = [x.words for x in heard if x.his]
        self._answered = bool(turn.said)
        turn.lines = [x.words for x in heard if not x.his]
        if turn.message is not None:
            self._remember(turn, turn.message, ended)
        self._battery.answered(turn.said)  # though a later sentence was stopped
        self._faults.answered(turn.said)
        if _answers(turn, ended) and (_whole(turn) or _all_of_his(turn)):
            self._worry.answered(turn.number)
        whole = ended is Ended.ANSWERED and _whole(turn)
        if whole and self._worry.nobody_has_been():
            # They've heard his first hello, whole. In trouble, that comes after, and a
            # look that isn't back, or gave nothing, may have been a yes.
            self._new = False
        # Not what a Claude wouldn't touch: it'd decline all that follows too.
        left_out = ended is Ended.DECLINED or turn.touchy
        this = Exchange(turn.heard, (*turn.said, *turn.lines), turn.who, turn.there)
        self._past.append(None if left_out else this)

    # ---- afterwards ----

    def _remember(self, turn: Turn, message: dict[str, Any], ended: Ended) -> None:
        """What Claude will be sent next time: what was really heard, and why."""
        n = len(turn.said)
        heard = f"only {n} of its sentences {'was' if n == 1 else 'were'} heard"
        if not n:
            heard = "none of it was heard"
        elif [x for x in turn.handed if x.his and x.heard is Heard.PARTLY]:
            heard += ", and not all of the last of those"
        if ended is Ended.PASSED:
            # He decided that it was nothing to do with him. It stays, or he'd wonder
            # what came next.
            self._sent.append(message)
            self._worry.known(turn.number)
            self._tokens += len(message["content"].encode())
            self._last = "you let it pass, and said nothing"
            return
        if ended is Ended.DECLINED:
            # Left out, because Claude would go on declining with it there.
            self._last = f"{heard}, and that exchange has been left out here"
            return
        self._sent.append(message)
        self._worry.known(turn.number)
        self._met.add(turn.met)
        if ended is Ended.ANSWERED and turn.end is not None:
            self._tokens = max(0, turn.end.usage.all - self._base)
            self._sent += [dict(x) for x in turn.tools]
            self._met.add(turn.fetched)
            # He may have said it all before he used a tool. Claude refuses an answer
            # with nothing in it, and every later request that has one.
            if turn.end.words:
                last = turn.end.content
                self._sent.append({"role": "assistant", "content": last})
            self._last = "all of it was heard"
            if not _whole(turn):
                self._last = f"{heard}: {_cut(turn)}"
            return
        self._tokens += len(message["content"].encode()) + self._model.most
        if turn.said:
            self._sent.append({"role": "assistant", "content": " ".join(turn.said)})
        self._last = f"{heard}: {_why(ended, turn)}"
        if ended is not Ended.INTERRUPTED and not _whole(turn):
            self._last += f"; {_cut(turn)}"

    def _write(self, turn: int | None, s: Sentence, v: Verdict) -> int:
        assert self._conversation is not None
        doubted = None
        if v.opinion is not None:
            o = v.opinion
            self._log.note(Event.OPINION, first=o.first, second=o.stop, took=o.took)
            doubted = o.first if v.stop is None else None
        part = Part(s.words, ", ".join(s.looks), v.stop, doubted)
        return self._store.part(self._conversation, turn, part)

    def _drop(self, turn: Turn) -> None:
        """The rest of an answer that ended early. It's kept for the adults."""
        for sentence in turn.all[turn.judged :]:
            self._write(turn.number, sentence, Verdict(None, Stop.DROPPED))
        turn.judged = len(turn.all)

    def _line(self, name: Line, turn: Turn | None) -> None:
        line = self._check.line(name)
        number = None if turn is None else turn.number
        part = self._write(number, Sentence(line.words), Verdict(line))
        self._hand(Handed(turn, line.words, part, False, line))
        if turn is not None:
            turn.lines.append(line.words)

    async def time_is_up(self) -> None:
        self._only_last_words()
        here = self._conversation
        if here is None or not self._store.has_conversation(here):
            self._begin(self._now())
        await self._last_words(Line.SLEEP)

    async def goes(self) -> None:
        """An adult has turned him off, so he says goodbye. Not at night, though, to a
        house where nobody is talking with him."""
        self._only_last_words()
        now = self._now()
        if self._goes_on(now) or not self._home.settings.quiet.now(now.time()):
            self._begin(now)
            await self._last_words(Line.GOODBYE)

    async def _last_words(self, line: Line) -> None:
        turn = None
        if self._worry.waiting and self._was and self._goes_on(self._now()):
            turn = self._was.turn  # they were still waiting for an answer
            turn.answers = None  # or his mouth would take it for one that's too late
        clock = asyncio.get_running_loop().time
        by = clock() + SOON  # his body has 1 s to say how much of the last was heard
        while self._out and clock() < by:
            await asyncio.sleep(WAIT)
        self._worry.only_recent()
        await self._where_to_go(turn, line, None)
        self._end()

    async def close(self) -> None:
        """Nothing more is begun. A look that has been goes on to its end, because an
        alert may come of it, whether it's the first one at those words or not. All that
        he may still say by himself is goodbye, and after this nothing."""
        self._closing = True
        begun = self._warming, self._warming_look, self._going_back, self._remark
        unused = *self._unused, *self._remarks.going
        await _cancelled(*(t for t in begun if t), *unused)
        if out := self._worry.still_out():  # each ends by itself, in 10 s at most
            await asyncio.wait(out)
        if self._held:  # nobody can go on any more, so these are sure
            await asyncio.wait(self._held)
        self._settle_all()
        self._closed = True


_STOPPED = Flag(Source.CHECK, NOTED, Subject.STOPPED)
_DECLINED = Flag(Source.CLAUDE, NOTED, Subject.DECLINED)
_EMPTIED: Outcome = Ended.EMPTIED, None, Then.ASLEEP
_HALTED: Outcome = Ended.HALTED, None, Then.AWAKE  # he says so himself
_HUSHED: Outcome = Ended.HUSHED, None, Then.AWAKE  # and here there's nothing to say
# What can't be undone once Claude has used it.
LASTS = (
    *(Used.REMEMBER, Used.ASK_TO_FORGET),
    *(Used.GO, Used.GO_TO_SEEN, Used.TAKE_PICTURE, Used.LEARN_SOMEBODY),
)
NO_TURN = 0  # instead of its number, for what isn't in the record
NOT_FOR_GOING = (
    "\n\nYou can't go to anything in that picture, because nobody knows which way "
    "your head was. Take another one for that."
)
LISTEN = (
    "Somebody has just said something that matters more, and you hear it as soon as "
    "you've finished this. So do nothing else, and say only that you're listening."
)
NOT_RIGHT = "That wasn't in the right form, so nothing was done."
SAY_IT_AGAIN = (
    "The last sentence of that was in a form that can't be spoken, so nobody heard it. "
    "What came before it was heard. Say it again in plain words, with any figures "
    "written out as words, and go on from there. Don't mention this."
)


def _gives(call: Call, said: str, wrong: bool = False) -> Mapping[str, Any]:
    """What Claude gets back for a tool."""
    back = {"type": "tool_result", "tool_use_id": call.id, "content": said}
    return {**back, "is_error": True} if wrong else back


def _ending(turn: Turn | None, line: Line | None, ended: Ended | None) -> Ending:
    """What matters of it to somebody in trouble."""
    if turn is None:
        return Ending()
    gone = ended is None or line is not None or turn.off.done()
    return Ending(
        turn.number,
        lost=gone or bool(turn.left_out),
        answered=_answers(turn, ended),
        line=line is not None,
        passed=ended is Ended.PASSED,
    )


def _answers(turn: Turn, ended: Ended | None) -> bool:
    """Is that an answer, if all of it is heard? One that was only too long is."""
    return ended is Ended.ANSWERED or (ended is Ended.CUT and bool(turn.said))


def _whole(turn: Turn) -> bool:
    return all(x.heard is Heard.WHOLE for x in turn.handed)


def _all_of_his(turn: Turn) -> bool:
    """Was every sentence of Claude's heard, though not the line that came after them?
    If one was left out, that wasn't all of his answer."""
    his = [x.heard is Heard.WHOLE for x in turn.handed if x.his]
    return bool(his) and all(his) and not turn.left_out


def _cut(turn: Turn) -> str:
    """Why nobody heard the rest."""
    if turn.cut is not None:
        return turn.cut
    if any(x.heard is Heard.UNKNOWN for x in turn.handed):
        return Cut.WENT
    return Cut.THEY_SPOKE if not turn.said else Cut.VOICE


def _copy(met: Met) -> Met:
    return Met({*met.people}, {*met.names})


class Held:
    """Money for one look at a picture: held before, and known after."""

    def __init__(self, bill: Bill, purse: Purse) -> None:
        self._bill, self._purse, self._most = bill, purse, 0.0

    def room(self, dollars: float) -> bool:
        if not self._purse.more(self._bill, dollars):
            return False
        self._bill.begin(dollars)
        self._most = dollars
        return True

    def was(self, dollars: float) -> None:
        if self._most:
            self._bill.know(self._most, dollars)


def _stopped(stop: Stop) -> Outcome:
    if stop is Stop.UNREACHABLE:
        return Ended.UNREACHABLE, Line.NO_CONNECTION, Then.ASLEEP
    return Ended.STOPPED, Line.STOPPED, Then.AWAKE


def _why(ended: Ended, turn: Turn) -> str:
    """Why the rest wasn't heard. body.md says what Claude should make of it: only a
    broken rule means that he shouldn't try to say it another way."""
    if not turn.left_out:
        return _fault("the next one", turn.stop) or _end(ended, turn)
    each = [f"{_fault('one', s)}, and was left out" for s in turn.left_out]
    if ended not in (Ended.PARTLY, Ended.STOPPED):
        each.append(_end(ended, turn))
    return "; ".join(each)


def _fault(which: str, stop: Stop | None) -> str:
    if stop in FORM:
        return f"{which} was in a form that can't be spoken ({stop})"
    if stop in FAILED:
        return f"the check itself failed, and never judged {which}"
    return f"{which} broke a rule ({stop})" if stop is not None else ""


def _end(ended: Ended, turn: Turn) -> str:
    if ended is Ended.CUT:
        return "it was too long"
    if ended is Ended.EMPTY:
        return "there was nothing in it to say"
    if ended is Ended.EMPTIED:
        return "your battery was empty, so you said goodbye instead"
    if ended is Ended.INTERRUPTED:
        return _cut(turn)
    return "the connection failed"


def _tokens(first: Mapping[str, Any] | None) -> int:
    """In what a conversation begins with. More than there are."""
    return 0 if first is None else len(first["content"][0]["text"].encode()) // 2


async def _until(by: float | None, *either: asyncio.Future[Any]) -> None:
    """Until one of them is done, or until that time, if there's one."""
    left = None if by is None else max(by - asyncio.get_running_loop().time(), 0)
    await asyncio.wait(either, timeout=left, return_when=asyncio.FIRST_COMPLETED)


async def _cancelled(*tasks: asyncio.Task[Any]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
