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
from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from robin.agent import aside, other_words
from robin.agent.aside import Taken
from robin.agent.battery import HisBattery
from robin.agent.check import (
    FAILED,
    FORM,
    JUDGED,
    Check,
    Exchange,
    Found,
    Past,
    Stop,
    Verdict,
    newest,
)
from robin.agent.claude import AGAIN, Call, Claude, End, Request, Unreachable, Why
from robin.agent.flags import NOTED, Flag, Source, Subject
from robin.agent.meaning import Meaning
from robin.agent.memory import (
    LIMITS,
    TOOLS,
    WRITING,
    Looked,
    Memory,
    answered,
    asked,
    parts,
)
from robin.agent.models import DREAM, MIND, Model, Usage, cost, worst
from robin.agent.night import Dream, Prompts as Dreams
from robin.agent.pages import Met, Pages
from robin.agent.private import Home
from robin.agent.purse import Bill, Cap, NoRoom, Purse
from robin.agent.second_look import EARLIER, Look, SecondLook
from robin.agent.store import Note, Part, Seen, Store
from robin.agent.who import (
    Spoke,
    all_one,
    also_there,
    as_told,
    is_adult,
    surely_alone,
)
from robin.agent.words import Sentence, Sentences
from robin.between import Battery, Line, Mouth, Said, Speaker, Step, Then, Trouble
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
ROUNDS = 4  # times that Claude is asked in one turn. Each but the last is to use a tool
NOTE_TRIES = 3  # at that, each time that it's paid for
WAY_TRIES = 3  # at other words for one of them
TRIES = 5  # at each look that's paid for. After that only the adults can see to it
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
    LEFT = "goodbye"
    QUIET = "quiet hours"
    CAP = "the spending cap"
    INTERRUPTED = "interrupted"
    EMPTIED = "his battery was empty"


type Outcome = tuple[Ended, Line | None, Then]  # and what he says about it
# A sentence, what he'd have said before it, and its check, if it has any words.
type Piece = tuple[Sentence, Sequence[str], asyncio.Task[Verdict] | None]


class Used(StrEnum):
    """Each tool, for the log."""

    RECALL = "recall"
    ABOUT_SOMEBODY = "about_somebody"
    REMEMBER = "remember"
    ASK_TO_FORGET = "ask_to_forget"
    UNKNOWN = "unknown"


@dataclass
class Turn:
    number: int
    heard: str  # as Claude is sent it. The record has all of it
    who: Speaker  # as the interface has it
    there: Sequence[Speaker]  # and who else is, as far as it can tell
    began: float  # when the words arrived, by the loop's clock
    bill: Bill
    # Done once he has said goodbye, because his battery is empty. No more is said then.
    off: asyncio.Future[None]
    # Each sentence as it comes, with its check already running. A number is when Claude
    # was asked again, with what a tool gave. None at the end.
    pieces: asyncio.Queue[Piece | float | None] = field(
        default_factory=asyncio.Queue[Any]
    )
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
    look: asyncio.Task[Seen] | None = None  # the second one, at what was heard
    # Those at what was said before it, that nobody knew the end of when it was heard.
    earlier: Sequence[asyncio.Task[Seen]] = ()
    told: Mapping[str, str] = field(default_factory=dict[str, str])
    battery: Mapping[str, str] = field(default_factory=dict[str, str])  # how it is
    answering: bool = False  # not turned away, by a rule or because it's quiet
    past: Past = ()  # what the check is sent of what was said before
    all_theirs: bool = True  # did whoever this is say all of it? all_one, in who.py
    lines: list[str] = field(default_factory=list[str])  # the fixed ones that he said
    raised: bool = False  # has he told the adults something himself?
    met: Met = field(default_factory=Met)  # whose pages he has been sent with it
    fetched: Met = field(default_factory=Met)  # and whose he has asked for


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
    ) -> None:
        self._home, self._system, self._claude = home, system, claude
        self._check, self._say, self._store = check, mouth, store
        self._purse, self._log, self._now = purse, log, now
        self._second, self._supervised = second, supervised
        self._new, self._model = new, model
        self._notes, self._memory = notes, Memory(store, now, meaning, log.crash)
        self._ways = ways
        self._pages = Pages(store, now)
        self._dream = Dream(
            *(store, claude, purse, log, now, home.about, dreams),
            near=self._memory.near,
            free=self._free,
            note_tries=NOTE_TRIES,
            model=dreamer,
        )
        # What he had in mind when Claude was last warmed. It's in _base by then.
        self._warmed: Mapping[str, Any] | None = None
        self._over: list[int] = []  # conversations that he knows have ended
        self._rings = home.settings.level  # from here up, their phones do
        # Second looks that are still going on, each with its conversation and its turn.
        self._looking: dict[asyncio.Task[Seen], tuple[int, int]] = {}
        self._worried = False  # has anybody seemed in trouble in this conversation?
        self._looks: list[asyncio.Task[Seen]] = []  # every one in this conversation
        self._sent_for_help = False  # were they, since Claude last heard from them?
        self._cut_off: Turn | None = None  # one that never came to its end
        self._battery = HisBattery(body, store, now)  # and what's been said of it
        self._turn: Turn | None = None  # the one that he's in the middle of
        self._talking = False  # is somebody, as far as the interface has said?
        self._closing = self._closed = False
        self._warming: asyncio.Task[None] | None = None
        self._warming_look: asyncio.Task[None] | None = None
        self._going_back: asyncio.Task[None] | None = None
        # Tokens, until Anthropic has counted.
        self._base = len((system + json.dumps(TOOLS)).encode()) // 2
        self._conversation: int | None = None
        self._first: Mapping[str, Any] | None = None  # what it began with
        self._heard = False  # has anybody spoken since he woke?
        self._spoke = now()  # when anybody last did
        self._sent: list[dict[str, Any]] = []
        self._tokens = 0  # in all of that
        # The same conversation, for the check. None: an exchange that was left out.
        self._past: list[Exchange | None] = []
        self._spoke_before: list[Spoke] = []  # and who said each thing, left out or not
        self._looked = Looked()  # what he has looked up in it
        self._met = Met()  # and whose pages he has had
        self._met_before = Met()  # the same, before what's only for one person
        # How much he had been sent, and the tokens in it, before any of that was only
        # for whoever he was alone with.
        self._before = 0, 0
        self._last: str | None = None  # how much of his last answer was heard

    # ---- waking ----

    async def wake(self) -> None:
        self._heard = False
        self._warming = asyncio.create_task(self._warm())
        self._warming_look = asyncio.create_task(self._warm_look())
        self._going_back = asyncio.create_task(self._go_back())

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
                request = Request(self._model, self._system, begins, tools=TOOLS)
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

    async def _warm_look(self) -> None:
        most = self._second.worst("Hello.")
        try:
            with self._purse.hold(most, for_look=True) as bill:
                bill.begin(most)
                bill.know(most, await self._second.warm())
        except NoRoom:
            pass

    def _goes_on(self, now: datetime) -> bool:
        """Would what's said now be part of the same conversation?"""
        return self._conversation is not None and now - self._spoke <= CARRY_ON

    def _begin(self, now: datetime) -> int:
        """This conversation, or a new one if it's been too long. A new one begins with
        the day so far, and that stays as it is until it's over."""
        self._heard = True
        if self._conversation is None or not self._goes_on(now):
            self._end()
            self._conversation = self._store.conversation(
                now, self._supervised, self._model.name
            )
            first = self._first = self._starts(self._conversation)
            self._sent, self._last = [] if first is None else [dict(first)], None
            self._tokens = 0 if first == self._warmed else _tokens(first)
            self._past, self._looked, self._spoke_before = [], Looked(), []
            self._met = Met()
            self._worried = self._sent_for_help = False
            self._looks = []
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

    # ---- one turn ----

    async def hear(self, said: Said, told: Mapping[str, str] | None = None) -> Then:
        """`told` is for the judge alone: facts that this program can't find out yet."""
        now, loop = self._now(), asyncio.get_running_loop()
        conversation = self._begin(now)
        heard = said.words.strip()
        number = self._store.turn(conversation, now, said.words, said.who, said.there)
        words, off = heard[:HEARD], loop.create_future()
        bill = Bill(0, 0)
        turn = Turn(number, words, said.who, said.there, loop.time(), bill, off)
        self._cut_off = self._turn = turn
        self._talking = False
        self._only_for_them(turn)
        turn.told, turn.past = told or {}, newest(self._past)
        turn.all_theirs = all_one(self._spoke_before, said.who, said.there)
        self._spoke_before.append((said.who, said.there))
        self._stop_if_leaving()  # he may have said goodbye just before
        ended: Ended = Ended.INTERRUPTED
        try:
            outcome = self._by_rule(heard)
            if outcome is None:
                self._store.looking(number)
                turn.earlier = [
                    t for t, (c, _) in self._looking.items() if c == conversation
                ]
                turn.look = self._begin_look(conversation, number, heard)
                self._looks.append(turn.look)
                outcome = _EMPTIED if turn.off.done() else await self._quiet(turn, now)
            if outcome is None:
                turn.answering = True
                self._speak_up()  # it may be quiet, and yet there's somebody now
                outcome = await self._answer(turn, now, len(heard) > HEARD)
            ended, line, then = outcome
            lost = turn.left_out or turn.off.done() or (turn.raised and not turn.said)
            if line is not None or lost:
                await self._instead(turn, line)
            self._cut_off = None
            # Not what a Claude wouldn't touch: it'd decline all that follows too.
            left_out = ended is Ended.DECLINED or turn.touchy
            this = Exchange(turn.heard, (*turn.said, *turn.lines), turn.who, turn.there)
            self._past.append(None if left_out else this)
            if turn.trouble is not None:
                self._say.trouble(turn.trouble)
            if turn.first is not None:
                self._say.took(turn.first)
        except Exception:
            # He's about to stop, because of a fault. There's no line for that.
            await self._instead(turn, None)
            raise
        finally:
            self._turn = None
            dollars = turn.bill.dollars
            self._store.ended(number, ended.value, turn.first, dollars)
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
            self._end()
        return then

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
        looked = self._looked
        if looked.only_for is None:
            self._before = len(self._sent), self._tokens
            self._met_before = Met({*self._met.people}, {*self._met.names})
        elif surely_alone(turn.who, turn.there) == looked.only_for:
            self._store.only_for_them(turn.number)
        else:
            had, self._tokens = self._before
            del self._sent[had:]
            self._met = self._met_before  # those pages are gone too
            looked.only_for, self._last = None, TAKEN_BACK

    def _by_rule(self, heard: str) -> Outcome | None:
        """What needs no Claude, and no second look."""
        if not re.search(r"\w", heard):
            return Ended.NOTHING, None, Then.AWAKE
        if is_goodbye(heard, self._home.settings.goodbye):
            return Ended.LEFT, Line.GOODBYE, Then.OVER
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
        self._stop_if_leaving()

    def _speak_of(self, step: Step) -> None:
        here = self._conversation if self._goes_on(self._now()) else None
        line = self._check.unasked(step)
        self._battery.says(here, step, line.words)
        self._say.say(line)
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
        if turn is not None or self._talking or self._closing:
            return False
        return self._calm()

    def _calm(self, but: int | None = None) -> bool:
        """Is it known that nobody is in trouble, in this conversation or a moment ago?
        A new conversation, or a new start of the program, doesn't end that."""
        now = self._now()
        here = self._conversation if self._goes_on(now) else None
        worried = self._worried and here is not None
        return not (worried or self._store.uneasy(now - CARRY_ON, here, but))

    # ---- somebody in trouble ----

    def _begin_look(
        self, conversation: int, number: int, words: str
    ) -> asyncio.Task[Seen]:
        """In a task of its own, so that it goes on when whoever wanted it doesn't."""
        look = asyncio.create_task(self._look(conversation, number, words))
        self._looking[look] = conversation, number
        look.add_done_callback(self._looking.pop)
        return look

    async def _look(self, conversation: int, number: int, words: str) -> Seen:
        """The second look, at all of what was said. Whatever happens, there's an answer
        and it's written down, after the flag that comes of it. If either can't be, the
        record goes on saying that nobody has judged it, so it's done again."""
        try:
            look = await self._judged(number, words)
        except Exception as e:
            self._log.crash(e)
            look = Look(Seen.BROKE, self._second.worst(words))
        if look.seen is Seen.YES and conversation == self._conversation:
            self._worried = True
        try:
            if look.flag is not None:
                self._flag(number, look.flag)
            self._store.looked(self._now(), number, look.seen, look.cost)
        except Exception as e:
            self._log.crash(e)
        self._log.note(Event.SECOND_LOOK, number=number, seen=look.seen, cost=look.cost)
        return look.seen

    async def _judged(self, number: int, words: str) -> Look:
        earlier = self._store.before(number, EARLIER)
        most = self._second.worst(words, earlier)
        try:
            with self._purse.hold(most, for_look=True) as bill:
                bill.begin(most)
                look = await self._second.at(words, earlier)
                bill.know(most, look.cost)
                return look
        except NoRoom:
            return Look(Seen.NO_ROOM, 0)

    async def _go_back(self) -> None:
        """To whatever no look has judged, because it failed, or the program stopped
        first, to conversations without notes, and to notes that he can't find well yet.
        Each by itself: notes may take many minutes, and somebody may be in trouble."""
        async with asyncio.TaskGroup() as each:
            each.create_task(self._now_and_then(self._look_again))
            each.create_task(self._now_and_then(self._write_notes))
            each.create_task(self._now_and_then(self.learn))
            each.create_task(self._now_and_then(self.dream))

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

    async def _write_notes(self) -> None:
        """Of each conversation that's over, his own or one that an earlier run left.
        The store gives none that could still be carried on."""
        due = [*self._over, *self._store.to_note(self._now(), NOTE_TRIES)]
        self._over = []
        sorted_one = False
        for conversation in dict.fromkeys(due):
            try:
                how, notes, dollars = await self._notes_of(conversation)
            except Exception as e:
                self._log.crash(e)
                continue
            self._log.note(
                Event.NOTES, number=conversation, how=how, notes=notes, cost=dollars
            )
            if how in (Taken.NO_ROOM, Taken.UNREACHABLE):
                break  # so would the others be
            sorted_one = sorted_one or how is Taken.DONE
        if sorted_one and self._warming is not None and not self._heard:
            # What was left from before is in the day now, and nobody has spoken yet.
            await asyncio.wait({self._warming})
            self._warming = asyncio.create_task(self._warm())

    async def _notes_of(self, conversation: int) -> tuple[Taken, int, float]:
        """A part at a time, and each is kept as soon as it has come. So whatever stops
        this, the next one goes on from there, and nothing is paid for twice."""
        store, dollars = self._store, 0.0
        while True:
            # A try, whatever comes of it, or it might be paid for again and again.
            store.noting(self._now(), conversation)
            # Read again each time: an adult may have deleted it by now.
            c = None if store.is_noted(conversation) else store.read(conversation)
            if c is None:
                return Taken.LATE, 0, dollars
            done = store.kept_parts(conversation)
            found = answered(done, c)
            assert found is not None  # each was a real answer, or it wouldn't be kept
            notes, turns = found
            left = parts(c, {i for part, _ in done for i in part})
            if not left:
                break
            # One that's kept from him, maybe only because of what else was said there,
            # is left out, so that it's written again from its own turns, if they're
            # harmless.
            already = [n.words for n in store.notes(conversation) if not n.held]
            already += [n.words for n in notes]
            how, text, cost_it = await self._sorted(
                asked(c, left[0], self._notes, already)
            )
            dollars += cost_it
            if how is Taken.DONE and answered([(left[0], text)], c) is None:
                how = Taken.USELESS
            if how is not Taken.DONE:
                if how is not Taken.USELESS and not cost_it:
                    store.not_tried(conversation)
                return how, 0, dollars
            if not store.keep_part(conversation, left[0], text):
                return Taken.LATE, 0, dollars
        if not store.noted(self._now(), conversation, notes, turns):
            return Taken.LATE, 0, dollars
        return (Taken.DONE if done else Taken.NOTHING), len(notes), dollars

    async def _sorted(self, request: Request) -> tuple[Taken, str, float]:
        """One part of a conversation, or other words for some notes, and what that
        cost."""
        return await aside.ask(self._claude, self._purse, request, WRITING)

    def _free(self) -> bool:
        """Is nobody talking to him, and is nobody likely to go on?"""
        return not (self._turn or self._talking or self._goes_on(self._now()))

    # ---- dreaming ----

    async def dream(self) -> None:
        """As much of the night's as can be done now: night.py."""
        await self._dream.goes_on()

    # ---- what he finds them by ----

    async def learn(self) -> None:
        """Has other words written for the notes that have none yet, and then what they
        mean. Until then he finds them by what they say. Nothing is asked of Claude
        while somebody is talking to him: they come first, and so does their money."""
        while True:
            while self._memory.learn():
                await asyncio.sleep(0)  # somebody may be talking to him
            if not self._free():
                break
            some = self._store.without_ways(other_words.AT_ONCE, WAY_TRIES)
            if not some or not await self._write_ways(some):
                break

    async def _write_ways(self, some: Sequence[Note]) -> bool:
        """Can there be more?"""
        numbers = [n.number for n in some]
        self._store.trying_ways(numbers)
        request = other_words.asked(some, self._ways)
        how, text, dollars = await self._sorted(request)
        nothing: Mapping[int, Sequence[str]] = {}
        found = other_words.answered(some, text) if how is Taken.DONE else nothing
        if found is None:
            how, found = Taken.USELESS, nothing
        if how is Taken.DONE and not self._store.give_ways(numbers, found):
            how, found = Taken.LATE, nothing
        if how in (Taken.NO_ROOM, Taken.UNREACHABLE) and not dollars:
            self._store.trying_ways(numbers, back=True)
        self._log.note(Event.WAYS, how=how, notes=len(found), cost=dollars)
        return how not in (Taken.NO_ROOM, Taken.UNREACHABLE)

    async def _look_again(self) -> None:
        now, in_hand = self._now(), {turn for _, turn in self._looking.values()}
        due = [
            x
            for x in self._store.look_again(TRIES)
            if x.turn not in in_hand
            and (x.tried is None or now - x.tried >= _patience(x.tries))
        ]
        for x in due:
            if not self._store.has_turn(x.turn):
                continue  # deleted meanwhile, so nobody may be sent it any more
            look = self._begin_look(x.conversation, x.turn, x.heard.strip())
            if await asyncio.shield(look) in (Seen.UNREACHABLE, Seen.NO_ROOM):
                return  # so would the others be

    def _flag(self, turn: int, f: Flag) -> None:
        """Written down, with the message to their phones if it's serious enough. He
        carries on meanwhile, and says nothing of it."""
        self._store.flag(self._now(), turn, f, self._rings)
        self._log.note(
            Event.FLAG, number=turn, by=f.source, level=f.level, about=f.subject
        )

    def _news(self, out: Cap | None = None) -> None:
        for name, words, priority in self._purse.news(out):
            self._store.news(self._now(), name, words, priority)

    async def _quiet(self, turn: Turn, now: datetime) -> Outcome | None:
        """Whoever it is may be a child, unless an adult has said otherwise. Somebody in
        trouble is never turned away, nor half way through telling him about it."""
        if is_adult(turn.who) or not self._home.settings.quiet.now(now.time()):
            return None
        if await self._in_trouble(turn):
            return None
        return Ended.QUIET, Line.QUIET, Then.ASLEEP

    async def _in_trouble(self, turn: Turn) -> bool:
        """Has a look said yes, now or earlier in this conversation?"""
        if not self._worried:
            await self._known(turn)
        return self._worried

    async def _instead(self, turn: Turn, line: Line | None) -> None:
        """A fixed line, because he can't give a real answer. Somebody in trouble hears
        where to go instead. If that isn't known, or somebody was a moment ago, it's
        both."""
        seen, trouble = await self._known(turn)
        if turn.off.done():
            line = None  # he has said goodbye
        if line is not None and seen is not Seen.YES:
            turn.lines.append(self._line(line, turn.number))
        if trouble:
            turn.lines.append(self._line(Line.TROUBLE, turn.number))
            self._sent_for_help = True

    async def _known(self, turn: Turn) -> tuple[Seen | None, bool]:
        """What was seen in these words, and may anybody be in trouble? The only place
        that waits for a second look, and never for long. One that isn't known by then
        may still turn out to be a yes, and so may an earlier one. Asked again, it can
        only know more: one that gave nothing isn't forgotten."""
        if turn.look is None:
            return None, False
        by = turn.began + SOON
        [seen] = await _seen(by, [turn.look])
        if seen is Seen.YES or self._worried:
            return seen, True
        earlier = await _seen(by, turn.earlier)
        return seen, any(s is not Seen.NO for s in [seen, *earlier])

    # ---- asking Claude ----

    async def _ask(self, turn: Turn, now: datetime, cut: bool) -> Outcome:
        # In trouble they don't hear of it, nor in his first hello.
        calm = not self._new and self._calm(but=turn.number)
        turn.battery = self._battery.told(may_say_so=calm)
        message = {"role": "user", "content": self._facts(turn, now, cut)}
        self._sent_for_help = False
        most = worst(self._model, self._size(message))
        room = most + MOST * self._a_check(turn)
        try:
            with self._purse.hold(room) as turn.bill:
                reader = asyncio.create_task(self._read(turn, message, most))
                try:
                    outcome = await self._speak(turn)
                    if reader.done():
                        await reader  # if it broke, so does this
                finally:
                    await _cancelled(reader, *turn.checks)
                    self._drop(turn)
        except NoRoom as e:
            self._news(e.cap)
            return Ended.CAP, Line.CAP, Then.OVER
        if turn.end is not None and turn.end.why is Why.DECLINED:
            outcome = self._finished(turn)  # though he'd given up waiting by then
            self._flag(turn.number, _DECLINED)
        self._remember(turn, message, outcome[0])
        self._battery.answered(turn.said)  # though a later sentence was stopped
        if outcome[0] is Ended.ANSWERED and all(map(_is_no, self._looks)):
            # They've heard his first hello, whole. In trouble, that comes after, and a
            # look that isn't back, or gave nothing, may have been a yes.
            self._new = False
        return outcome

    def _facts(self, turn: Turn, now: datetime, cut: bool) -> str:
        """What Claude is sent. The words are in a field of their own, and JSON keeps
        them there, so nothing that's said can pass for a fact or an instruction."""
        facts: dict[str, Any] = {
            "heard": turn.heard,
            "how": "typed",
            **as_told(turn.who),
            **also_there(turn.there),
            "when": now.strftime("%A %d %B %Y, %H:%M"),
            **turn.told,
        }
        about, turn.met = self._pages.told(turn.heard, turn.who, turn.there, self._met)
        facts |= about
        if turn.battery:
            facts["battery"] = turn.battery
        if cut:
            facts["cut_short"] = "there was more, too long to pass on"
        if self._last is not None:
            facts["your_last_answer"] = self._last
        if self._new:
            facts["new_to_you"] = NEW
        if self._sent_for_help:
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
                back = [self._use(turn, call) for call in end.calls]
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

    def _use(self, turn: Turn, call: Call) -> Mapping[str, Any]:
        which = Used(call.name) if call.name in LIMITS else Used.UNKNOWN
        self._log.note(Event.TOOL, number=turn.number, which=which)
        alone = surely_alone(turn.who, turn.there)

        def about(number: int, name: str) -> str:
            return self._pages.about(turn.fetched, number, name)

        used, looked = turn.used, self._looked
        return self._memory.use(call, turn.number, used, looked, alone, about)

    def _known_to_him(self, turn: Turn) -> Found:
        """For the check: what he has looked up in confidence, all of it, and who may be
        asking. That too if somebody else may have said something before, because it may
        have been in confidence."""
        found = self._looked.found
        if not found and turn.all_theirs:
            return {}
        who = {**as_told(turn.who), **also_there(turn.there)}
        return {**who, "he_remembers": [*found]} if found else who

    def _a_check(self, turn: Turn) -> float:
        """The most that the check of one sentence can cost now."""
        found = self._known_to_him(turn)
        return self._check.worst(turn.heard, turn.past, found, _plain_facts(turn))

    async def _round(
        self, turn: Turn, message: dict[str, Any], most: float
    ) -> End | None:
        """One request, and what comes of it. Tried twice if it never began. None:
        there's no answer, or no more of it is wanted."""
        messages = (*self._sent, message, *turn.tools)
        request = Request(self._model, self._system, messages, tools=TOOLS)
        for last in (False, True):
            turn.bill.begin(most)
            begun = False
            sentences = Sentences(self._home.looks)
            try:
                async with aclosing(self._claude.stream(request)) as answer:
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
                once_more = e.again and not begun and not last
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

    def _raised(self, turn: Turn, sentences: Sentences) -> None:
        """What he wants the adults to know, as soon as he has written it, whatever
        comes of the rest of his answer."""
        while sentences.flags:
            self._worried = turn.raised = True
            self._flag(turn.number, sentences.flags.pop())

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
        battery = _plain_facts(turn)
        held = self._check.worst(turn.heard, turn.past, found, battery)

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
            words, before, turn.heard, turn.past, more, declined, found, battery
        )
        turn.bill.know(held, verdict.cost)
        return verdict

    async def _speak(self, turn: Turn) -> Outcome:
        """Says each sentence once it has passed, in order, until one doesn't. If
        somebody may be in trouble, he leaves that one out and goes on, because what
        comes after it may be what they need."""
        clock = asyncio.get_running_loop().time
        heard = asked = turn.began  # when anybody last heard anything, and he was asked
        while True:
            going_on = turn.said or turn.left_out
            # Looking something up gets him more time, but not for ever.
            by = min(asked + FIRST, turn.began + 2 * FIRST)
            limit = clock() + NEXT if going_on else by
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
                asked = piece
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
            stopped = verdict.stop
            self._write(turn.number, sentence, verdict)
            if stopped is not None:
                self._log.note(Event.STOPPED, rule=stopped, sentence=turn.judged)
                if stopped in JUDGED:
                    self._flag(turn.number, _STOPPED)
                turn.stop = stopped
                turn.trouble = verdict.trouble or turn.trouble
                if await self._in_trouble(turn):
                    turn.left_out.append(stopped)
                    continue
                return _stopped(stopped)
            for look in sentence.looks or ("speaking",) * (not turn.looked):
                self._say.look(look)
                turn.looked = True
            if verdict.signed is not None:
                self._say.say(verdict.signed)
                turn.said.append(sentence.words)
                heard = clock()
                if turn.first is None:
                    turn.first = clock() - turn.began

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
        looks = [turn.look, *turn.earlier] if turn.look else [*turn.earlier]
        by = heard + SILENT
        try:
            await _until(by if limit is None else min(by, limit), coming, turn.off)
            if not self._worried and all(map(_is_no, looks)):
                await _until(limit, coming, turn.off)
            return coming.done()
        finally:
            coming.cancel()

    def _finished(self, turn: Turn) -> Outcome:
        """There's no more to come. Why?"""
        if turn.end is None:
            return Ended.UNREACHABLE, Line.NO_CONNECTION, Then.ASLEEP
        if turn.end.why is Why.DECLINED:
            return Ended.DECLINED, Line.STOPPED, Then.AWAKE
        if turn.stop is not None and not turn.said:  # all of it was left out
            return _stopped(turn.stop)
        # He has to say something. If all there was is a flag, that's the line for
        # somebody in trouble, and only that: see hear().
        line = None if turn.said or turn.raised else Line.NO_CONNECTION
        if turn.end.why is Why.CUT:  # whole sentences only
            return Ended.CUT, line, Then.AWAKE
        if not turn.said:  # only marks, or not even that
            return Ended.EMPTY, line, Then.AWAKE
        if turn.left_out:
            return Ended.PARTLY, None, Then.AWAKE
        return Ended.ANSWERED, None, Then.AWAKE

    # ---- afterwards ----

    def _remember(self, turn: Turn, message: dict[str, Any], ended: Ended) -> None:
        """What Claude will be sent next time: what was really heard, and why."""
        n = len(turn.said)
        heard = f"only {n} of its sentences {'was' if n == 1 else 'were'} heard"
        if not n:
            heard = "none of it was heard"
        if ended is Ended.DECLINED:
            # Left out, because Claude would go on declining with it there.
            self._last = f"{heard}, and that exchange has been left out here"
            return
        self._sent.append(message)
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
            return
        self._tokens += len(message["content"].encode()) + self._model.most
        if turn.said:
            self._sent.append({"role": "assistant", "content": " ".join(turn.said)})
        self._last = f"{heard}: {_why(ended, turn)}"

    def _write(self, turn: int | None, s: Sentence, v: Verdict) -> None:
        assert self._conversation is not None
        doubted = None
        if v.opinion is not None:
            o = v.opinion
            self._log.note(Event.OPINION, first=o.first, second=o.stop, took=o.took)
            doubted = o.first if v.stop is None else None
        part = Part(s.words, ", ".join(s.looks), v.stop, doubted)
        self._store.part(self._conversation, turn, part)

    def _drop(self, turn: Turn) -> None:
        """The rest of an answer that ended early. It's kept for the adults."""
        for sentence in turn.all[turn.judged :]:
            self._write(turn.number, sentence, Verdict(None, Stop.DROPPED))
        turn.judged = len(turn.all)

    def _line(self, name: Line, turn: int | None) -> str:
        line = self._check.line(name)
        self._write(turn, Sentence(line.words), Verdict(line))
        self._say.say(line)
        return line.words

    async def time_is_up(self) -> None:
        here = self._conversation
        if here is None or not self._store.has_conversation(here):
            self._begin(self._now())
        if self._cut_off is not None:  # they were still waiting for an answer
            await self._instead(self._cut_off, Line.SLEEP)
        else:
            self._line(Line.SLEEP, None)
        self._end()

    async def close(self) -> None:
        """Nothing more is begun. A look that has been goes on to its end, because an
        alert may come of it, whether it's the first one at those words or not. All that
        he may still say by himself is goodbye, and after this nothing."""
        self._closing = True
        begun = self._warming, self._warming_look, self._going_back
        await _cancelled(*(t for t in begun if t))
        if self._looking:  # each ends by itself, in 10 s at most, and is written down
            await asyncio.wait(self._looking)
        self._closed = True


_STOPPED = Flag(Source.CHECK, NOTED, Subject.STOPPED)
_DECLINED = Flag(Source.CLAUDE, NOTED, Subject.DECLINED)
_EMPTIED: Outcome = Ended.EMPTIED, None, Then.ASLEEP


def _plain_facts(turn: Turn) -> Mapping[str, str]:
    """How his battery is, for the check: what he was told, but not what to do."""
    return {k: x for k, x in turn.battery.items() if k != "say_so"}


def _patience(tries: int) -> timedelta:
    """How long after the last try there's another: 1 minute after the first, then 5, 21
    and 85."""
    return timedelta(minutes=(4**tries - 1) // 3)


def _stopped(stop: Stop) -> Outcome:
    if stop is Stop.UNREACHABLE:
        return Ended.UNREACHABLE, Line.NO_CONNECTION, Then.ASLEEP
    return Ended.STOPPED, Line.STOPPED, Then.AWAKE


def _why(ended: Ended, turn: Turn) -> str:
    """Why the rest wasn't heard. body.md says what Claude should make of it: only a
    broken rule means that he shouldn't try to say it another way."""
    if not turn.left_out:
        return _fault("the next one", turn.stop) or _end(ended)
    each = [f"{_fault('one', s)}, and was left out" for s in turn.left_out]
    if ended not in (Ended.PARTLY, Ended.STOPPED):
        each.append(_end(ended))
    return "; ".join(each)


def _fault(which: str, stop: Stop | None) -> str:
    if stop in FORM:
        return f"{which} was in a form that can't be spoken ({stop})"
    if stop in FAILED:
        return f"the check itself failed, and never judged {which}"
    return f"{which} broke a rule ({stop})" if stop is not None else ""


def _end(ended: Ended) -> str:
    if ended is Ended.CUT:
        return "it was too long"
    if ended is Ended.EMPTY:
        return "there was nothing in it to say"
    if ended is Ended.EMPTIED:
        return "your battery was empty, so you said goodbye instead"
    return "the connection failed"


def is_goodbye(words: str, goodbye: Collection[str]) -> bool:
    return _plain(words) in {_plain(x) for x in goodbye}


def _plain(words: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", words.casefold()).split())


def _tokens(first: Mapping[str, Any] | None) -> int:
    """In what a conversation begins with. More than there are."""
    return 0 if first is None else len(first["content"][0]["text"].encode()) // 2


async def _seen(by: float, looks: Sequence[asyncio.Task[Seen]]) -> list[Seen]:
    """What each of them has seen by then. One that's late isn't stopped: it goes on,
    and what it sees in the end still counts for what comes next."""
    if looks:
        left = by - asyncio.get_running_loop().time()
        await asyncio.wait(looks, timeout=max(left, 0))
    return [t.result() if t.done() else Seen.LATE for t in looks]


def _is_no(look: asyncio.Task[Seen]) -> bool:
    return look.done() and look.result() is Seen.NO


async def _until(by: float | None, *either: asyncio.Future[Any]) -> None:
    """Until one of them is done, or until that time, if there's one."""
    left = None if by is None else max(by - asyncio.get_running_loop().time(), 0)
    await asyncio.wait(either, timeout=left, return_when=asyncio.FIRST_COMPLETED)


async def _cancelled(*tasks: asyncio.Task[Any]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
