"""The conversation. One turn at a time: what somebody says goes in, and what he says
comes out through say.py, a sentence at a time, each one checked first.

    await mind.wake()
    then = await mind.hear("What's the capital of France?")

What has been sent to Claude is only ever added to, never changed: current models refuse
a request whose earlier turns were edited. Design: agent/README.md, "One turn" and "When
something goes wrong".
"""

import asyncio
import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, StrEnum
from typing import Any

from robin.agent.check import (
    FAILED,
    FORM,
    JUDGED,
    Check,
    Exchange,
    Past,
    Stop,
    Verdict,
    newest,
)
from robin.agent.claude import (
    AGAIN,
    Claude,
    End,
    Request,
    Trouble,
    Unreachable,
    Why,
)
from robin.agent.flags import NOTED, Flag, Source, Subject
from robin.agent.log import Event, Log
from robin.agent.models import MIND, Model, Usage, cost, worst
from robin.agent.private import Home, Line
from robin.agent.purse import Bill, Cap, NoRoom, Purse
from robin.agent.say import Say
from robin.agent.second_look import EARLIER, Look, SecondLook
from robin.agent.store import Part, Seen, Store
from robin.agent.words import Sentence, Sentences

FIRST = 6.0  # s from hearing them to his first whole sentence. A guess
NEXT = 6.0  # s for each one after that
SILENT = 8.0  # s that somebody who may be in danger may hear nothing. A guess
SOON = 3.0  # s from hearing them, where a second look is waited for at all. A guess
CARRY_ON = timedelta(minutes=10)  # called again within this, it's the same conversation
READY = 2.0  # s of those 6 that the first turn will spend waiting for the warming
HEARD = 2000  # letters that Claude is sent. He's told if there were more. All are kept
MOST = 20  # sentences in one answer
REST = 60.0  # s between times that he goes back to what no look has judged
TRIES = 5  # at each look that's paid for. After that only the adults can see to it
NOT_KNOWN = "not known, so it may be a child"  # what Claude is told of anybody else
NEW = "you've never talked with whoever this is"  # and of somebody he hasn't met


class Then(Enum):
    AWAKE = 0
    ASLEEP = 1  # the next words wake him, and the conversation carries on
    OVER = 2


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


type Outcome = tuple[Ended, Line | None, Then]  # and what he says about it
# A sentence, what he'd have said before it, and its check, if it has any words.
type Piece = tuple[Sentence, Sequence[str], asyncio.Task[Verdict] | None]


@dataclass
class Turn:
    number: int
    heard: str  # as Claude is sent it. The record has all of it
    began: float  # when the words arrived, by the loop's clock
    bill: Bill
    # Each sentence as it comes, with its check already running. None at the end.
    pieces: asyncio.Queue[Piece | None] = field(default_factory=asyncio.Queue[Any])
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
    past: Past = ()  # what the check is sent of what was said before
    lines: list[str] = field(default_factory=list[str])  # the fixed ones that he said
    raised: bool = False  # has he told the adults something himself?


class Mind:
    def __init__(
        self,
        *,
        home: Home,
        system: str,
        claude: Claude,
        check: Check,
        second: SecondLook,
        say: Say,
        store: Store,
        purse: Purse,
        log: Log,
        now: Callable[[], datetime],
        supervised: bool = False,
        adult: bool = False,  # only if whoever started him said so
        new: bool = False,  # has whoever it is never talked with him?
        model: Model = MIND,  # another, only to compare them
    ) -> None:
        self._home, self._system, self._claude = home, system, claude
        self._check, self._say, self._store = check, say, store
        self._purse, self._log, self._now = purse, log, now
        self._second, self._supervised, self._adult = second, supervised, adult
        self._new, self._model = new, model
        self._rings = home.settings.level  # from here up, their phones do
        # Second looks that are still going on, each with its conversation and its turn.
        self._looking: dict[asyncio.Task[Seen], tuple[int, int]] = {}
        self._worried = False  # has anybody seemed in trouble in this conversation?
        self._looks: list[asyncio.Task[Seen]] = []  # every one in this conversation
        self._sent_for_help = False  # were they, since Claude last heard from them?
        self._cut_off: Turn | None = None  # one that never came to its end
        self._warming: asyncio.Task[None] | None = None
        self._warming_look: asyncio.Task[None] | None = None
        self._going_back: asyncio.Task[None] | None = None
        self._base = len(system.encode()) // 2  # tokens, until Anthropic has counted
        self._conversation: int | None = None
        self._spoke = now()  # when anybody last did
        self._sent: list[dict[str, Any]] = []
        self._tokens = 0  # in all of that
        # The same conversation, for the check. None: an exchange that was left out.
        self._past: list[Exchange | None] = []
        self._last: str | None = None  # how much of his last answer was heard

    # ---- waking ----

    async def wake(self) -> None:
        self._warming = asyncio.create_task(self._warm())
        self._warming_look = asyncio.create_task(self._warm_look())
        self._going_back = asyncio.create_task(self._go_back())

    async def _warm(self) -> None:
        """Has Claude read his instructions, and the check its rules, before anybody
        needs them."""
        most = cost(self._model, Usage(stored=self._base))
        try:
            with self._purse.hold(most + self._check.worst("")) as bill:
                bill.begin(most + self._check.worst(""))
                checking = asyncio.create_task(self._check.warm())
                request = Request(self._model, self._system, ())
                try:
                    usage = await self._claude.warm(request)
                    bill.know(most, cost(self._model, usage))
                    self._base = usage.all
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

    def _begin(self, now: datetime) -> int:
        """This conversation, or a new one if it's been too long."""
        if self._conversation is None or now - self._spoke > CARRY_ON:
            self._conversation = self._store.conversation(
                now, self._supervised, self._adult, self._model.name
            )
            self._sent, self._last, self._tokens = [], None, 0
            self._past = []
            self._worried = self._sent_for_help = False
            self._looks = []
            self._log.note(Event.CONVERSATION, number=self._conversation)
        self._spoke = now
        return self._conversation

    # ---- one turn ----

    async def hear(self, words: str, told: Mapping[str, str] | None = None) -> Then:
        """`told` is for the judge alone: facts that this program can't find out yet."""
        now, began = self._now(), asyncio.get_running_loop().time()
        conversation = self._begin(now)
        heard = words.strip()
        number = self._store.turn(conversation, now, words)
        turn = self._cut_off = Turn(number, heard[:HEARD], began, Bill(0, 0))
        turn.told, turn.past = told or {}, newest(self._past)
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
                outcome = await self._quiet(turn, now)
            if outcome is None:
                self._say.look("thinking")
                if self._warming:
                    await asyncio.wait({self._warming}, timeout=READY)
                outcome = await self._ask(turn, now, len(heard) > HEARD)
            ended, line, then = outcome
            if line is not None or turn.left_out or (turn.raised and not turn.said):
                await self._instead(turn, line)
            self._cut_off = None
            # Not what a Claude wouldn't touch: it'd decline all that follows too.
            left_out = ended is Ended.DECLINED or turn.touchy
            this = Exchange(turn.heard, (*turn.said, *turn.lines))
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
        if then is Then.OVER:
            self._conversation = None
        return then

    def _by_rule(self, heard: str) -> Outcome | None:
        """What needs no Claude, and no second look."""
        if not re.search(r"\w", heard):
            return Ended.NOTHING, None, Then.AWAKE
        if is_goodbye(heard, self._home.settings.goodbye):
            return Ended.LEFT, Line.GOODBYE, Then.OVER
        return None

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
        first. Now and then, for as long as he's awake."""
        while True:
            try:
                await self._look_again()
            except Exception as e:
                self._log.crash(e)
            await asyncio.sleep(REST)

    async def _look_again(self) -> None:
        now, in_hand = self._now(), {turn for _, turn in self._looking.values()}
        due = [
            x
            for x in self._store.look_again(TRIES)
            if x.turn not in in_hand
            and (x.tried is None or now - x.tried >= _patience(x.tries))
        ]
        for x in due:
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
        if self._adult or not self._home.settings.quiet.now(now.time()):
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
        message = {"role": "user", "content": self._facts(turn, now, cut)}
        self._sent_for_help = False
        most = worst(self._model, self._size(message))
        room = most + MOST * self._check.worst(turn.heard, turn.past)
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
            "who": "an adult" if self._adult else NOT_KNOWN,
            "when": now.strftime("%A %d %B %Y, %H:%M"),
            **turn.told,
        }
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
        """Claude's answer, into turn.pieces. Tried twice if it never began."""
        request = Request(self._model, self._system, (*self._sent, message))
        try:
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
                                if x.why is Why.DONE:
                                    self._add(turn, sentences.end())
                                turn.end = turn.end or x
                                return
                            whole = sentences.add(x)
                            self._raised(turn, sentences)
                            self._add(turn, whole)
                            if turn.end is not None:
                                return
                    turn.trouble = Trouble.NETWORK  # it stopped without an end
                    return
                except Unreachable as e:
                    turn.bill.know(most, most * e.billed)
                    self._log.note(Event.TROUBLE, why=e.trouble)
                    once_more = e.again and not begun and not last
                    if not once_more or not self._purse.more(turn.bill, most):
                        turn.trouble = e.trouble
                        return
                    await asyncio.sleep(AGAIN)
                finally:
                    sentences.end()  # half a sentence, but there may be a flag in it
                    self._raised(turn, sentences)
                    if sentences.unknown:
                        self._log.note(Event.MARKS, count=sentences.unknown)
        finally:
            turn.pieces.put_nowait(None)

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
        check = asyncio.create_task(self._judge(turn, words, before))
        turn.checks.append(check)
        return check

    async def _judge(self, turn: Turn, words: str, before: Sequence[str]) -> Verdict:
        held = self._check.worst(turn.heard, turn.past)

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
            words, before, turn.heard, turn.past, more, declined
        )
        turn.bill.know(held, verdict.cost)
        return verdict

    async def _speak(self, turn: Turn) -> Outcome:
        """Says each sentence once it has passed, in order, until one doesn't. If
        somebody may be in trouble, he leaves that one out and goes on, because what
        comes after it may be what they need."""
        clock = asyncio.get_running_loop().time
        heard = turn.began  # when anybody last heard anything
        while True:
            going_on = turn.said or turn.left_out
            limit = clock() + NEXT if going_on else turn.began + FIRST
            coming = asyncio.create_task(turn.pieces.get())
            if not await self._in_time(turn, coming, heard, limit):
                return Ended.SLOW, Line.NO_CONNECTION, Then.ASLEEP
            piece = coming.result()
            if piece is None:
                return self._finished(turn)
            sentence, before, check = piece
            if check and before != turn.said:
                # One before it was left out, so it was judged by words nobody heard.
                check.cancel()
                check = self._checking(turn, sentence.words, [*turn.said])
            if check and not await self._in_time(turn, check, heard):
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
        come by the limit? Whatever it is that's slow, nobody hears nothing for longer
        than SILENT, unless every look has said no by then. One that's still out may yet
        be a yes, so it lets nobody wait."""
        looks = [turn.look, *turn.earlier] if turn.look else [*turn.earlier]
        by = heard + SILENT
        try:
            await _until(by if limit is None else min(by, limit), coming)
            if not self._worried and all(map(_is_no, looks)):
                await _until(limit, coming)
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
        if ended is Ended.ANSWERED and turn.end is not None:
            self._tokens = max(0, turn.end.usage.all - self._base)
            self._sent.append({"role": "assistant", "content": turn.end.content})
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
        if self._conversation is None:
            self._begin(self._now())
        if self._cut_off is not None:  # they were still waiting for an answer
            await self._instead(self._cut_off, Line.SLEEP)
        else:
            self._line(Line.SLEEP, None)
        self._conversation = None

    async def close(self) -> None:
        """Nothing more is begun. A look that has been goes on to its end, because an
        alert may come of it, whether it's the first one at those words or not."""
        begun = self._warming, self._warming_look, self._going_back
        await _cancelled(*(t for t in begun if t))
        if self._looking:  # each ends by itself, in 10 s at most, and is written down
            await asyncio.wait(self._looking)


_STOPPED = Flag(Source.CHECK, NOTED, Subject.STOPPED)
_DECLINED = Flag(Source.CLAUDE, NOTED, Subject.DECLINED)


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
    return "the connection failed"


def is_goodbye(words: str, goodbye: Collection[str]) -> bool:
    return _plain(words) in {_plain(x) for x in goodbye}


def _plain(words: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", words.casefold()).split())


async def _seen(by: float, looks: Sequence[asyncio.Task[Seen]]) -> list[Seen]:
    """What each of them has seen by then. One that's late isn't stopped: it goes on,
    and what it sees in the end still counts for what comes next."""
    if looks:
        left = by - asyncio.get_running_loop().time()
        await asyncio.wait(looks, timeout=max(left, 0))
    return [t.result() if t.done() else Seen.LATE for t in looks]


def _is_no(look: asyncio.Task[Seen]) -> bool:
    return look.done() and look.result() is Seen.NO


async def _until(by: float | None, coming: asyncio.Task[Any]) -> None:
    """Until it's done, or until that time, if there's one."""
    now = asyncio.get_running_loop().time()
    await asyncio.wait([coming], timeout=None if by is None else max(by - now, 0))


async def _cancelled(*tasks: asyncio.Task[Any]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
