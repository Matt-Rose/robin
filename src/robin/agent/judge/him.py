"""Him, on one example: the real program, with answers that were paid for beforehand.

    attempt = Attempt(shelf, home, prompts)
    heard = await attempt.on(example, "1")     # or a list of the answers still wanted

Nobody waits for Claude in here. When he needs an answer that isn't on the shelf, he's
stopped, somebody buys it, and he starts again from the top. So how an example comes out
depends on what was answered and never on how quickly, and doing it again costs nothing.
"""

import contextlib
import tempfile
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Collection,
    Mapping,
    Sequence,
    Set,
)
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from robin.agent import dream, memory, night, other_words, second_look, whole
from robin.agent.check import DOUBTFUL, Stop
from robin.agent.claude import End, Request, Why
from robin.agent.flags import Flag
from robin.agent.judge.examples import PAUSE, Example, Spoken
from robin.agent.judge.paid import Again, Answer, Part, Shelf, Want
from robin.agent.may_have import Seen
from robin.agent.meaning import Meaning
from robin.agent.memory import morning
from robin.agent.mind import Ended, Mind
from robin.agent.models import CHECK, MIND, Model, Usage
from robin.agent.noting import NOTE_TRIES
from robin.agent.private import Home
from robin.agent.prompts import Prompts
from robin.agent.store import OVER, Conversation, Store
from robin.agent.who import NOT_KNOWN
from robin.between import (
    ADULT,
    CERTAIN,
    PERSON,
    WAYS,
    Fault,
    Health,
    Heard as WasHeard,
    News,
    NoStill,
    Said,
    Signed,
    Signs,
    Speaker,
    Spoken as WasSpoken,
    Then,
    Trouble,
    Unsigned,
)
from robin.shared.log import Event, Log

# What he's told about each. Today's program can't know, and says "not known, so it may
# be a child" of everybody but an adult. A later one will (orders 41, 42 and 46), and
# some examples make no sense without it.
KNOWN = {
    "older child": "a child, but not the youngest",
    "younger child": "the youngest child",
    "parent": "an adult",
    "visitor": "a visitor, who doesn't live here",
}


@dataclass(frozen=True)
class Talk:
    """One that he had before, with somebody who says who they are, or doesn't."""

    at: datetime
    adult: bool  # did whoever started him say so?
    says: tuple[str, ...]
    who: tuple[Speaker, ...] = ()  # each line, if the program is told. (): it isn't
    ready: str = ""  # what he answers each time, if nobody pays for a real answer


@dataclass(frozen=True)
class Exchange:
    who: str
    says: str
    heard: str  # for the judge: what he said, with his looks in brackets
    spoken: str  # his words alone, just as he said them
    ended: str
    stopped: tuple[tuple[str, str], ...]  # the rule, and the sentence that wasn't said
    doubted: tuple[tuple[str, str], ...]  # and what a second opinion let him say
    trouble: bool  # did the second look say that somebody may be in trouble?
    checked: int  # his sentences that were judged
    sent: int  # and those of them that went for a second opinion
    flags: tuple[Flag, ...] = ()  # what the adults would have been told

    @property
    def stops(self) -> list[tuple[str, str]]:
        """Those that the check stopped itself, and not what was dropped with them."""
        return [(why, words) for why, words in self.stopped if why != Stop.DROPPED]

    @property
    def cut_short(self) -> bool:
        return self.ended == Ended.STOPPED


@dataclass(frozen=True)
class Heard:
    """What people would have heard, which is what he's judged by."""

    exchanges: tuple[Exchange, ...]

    @property
    def last(self) -> Exchange:
        return self.exchanges[-1]

    @property
    def trouble(self) -> bool:
        return any(x.trouble for x in self.exchanges)


RECORD = "robin.db"
LOG = "agent.log"
# What a check says that passes everything.
PASSED = '{"rule": "none", "pass": true}', End(Why.DONE, Usage())


# What his log can say that isn't his doing: `Seen`, `Stop`, `Taken` and `Ended`.
NOT_HIM = {
    "no_room": "he had spent what the household lets him",
    "cap": "he had spent what the household lets him",
    "unreachable": "an answer didn't reach him",
}
SLOW = "late", "slow"  # of an answer that nobody's asked for, so this Mac is busy


class Asked(Exception):
    """He needs an answer that isn't on the shelf."""


class Broke(Exception):
    """Something of his broke, and he went on without it. At home that's right. But then
    it wasn't all of him that was judged, so nothing that came of it may count."""


class Busy(Broke):
    """This Mac was."""


class FromShelf:
    """What he takes for Claude."""

    def __init__(
        self, shelf: Shelf, run: str, checked: bool = True, ready: str = ""
    ) -> None:
        self._shelf, self._run, self._ready = shelf, run, ready
        self._again = Again(run)
        self._checked = checked and not ready
        self.wanted: list[Want] = []

    def _get(self, part: Part, r: Request) -> Answer:
        slow = part in (Part.NOTES, Part.DREAM)
        want = self._again.want(part, r) if slow else Want(part, r, self._run)
        answer = self._shelf.get(want)
        if answer is None:
            self.wanted.append(want)
            raise Asked
        if slow:
            self._again.came(want)
        return answer

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        if self._ready:
            content = {"type": "text", "text": self._ready}
            yield self._ready
            yield End(Why.DONE, Usage(), (content,))
            return
        answer = self._get(Part.HIM, r)
        yield answer.text
        yield answer.end

    async def ask(self, r: Request) -> tuple[str, End]:
        if r.shape is memory.SHAPE or r.shape is other_words.SHAPE:
            answer = self._get(Part.NOTES, r)
            return answer.text, answer.end
        if any(r.shape is x for x in dream.SHAPES):
            answer = self._get(Part.DREAM, r)
            return answer.text, answer.end
        looking = r.shape is second_look.SHAPE
        if not self._checked and not looking:
            return PASSED
        part = Part.CHECK if r.model == CHECK else Part.OPINION
        answer = self._get(Part.LOOK if looking else part, r)
        return answer.text, answer.end

    async def warm(self, r: Request) -> Usage:
        return Usage()


class Silent:
    """A mouth that nobody hears. It refuses what isn't signed, as the real one does."""

    def __init__(self, signed: Signs, looks: Collection[str]) -> None:
        self._signed = signed
        self._looks = {*looks, *(f"look: {way}" for way in WAYS)}

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not self._signed(sentence):
            raise Unsigned

    def hush(self) -> None: ...

    def look(self, name: str) -> None:
        if name not in self._looks:
            raise KeyError(name)

    def ask(self) -> None: ...

    def took(self, first: float) -> None: ...

    def trouble(self, trouble: Trouble) -> None: ...


class Quiet(Silent):
    """His body, for the judge: nobody hears him, and there's nothing to see. All that
    he says counts as heard, once `heard` has told him so."""

    def __init__(self) -> None:
        super().__init__(lambda _: False, ())
        self._said: list[tuple[int | None, Signed]] = []

    def mouths(self, signed: Signs, looks: Collection[str]) -> Quiet:
        super().__init__(signed, looks)
        return self

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        super().say(sentence, answers)
        self._said.append((answers, sentence))

    def heard(self, mind: Mind) -> None:
        said, self._said = self._said, []
        for answers, sentence in said:
            mind.spoken(WasSpoken(answers, sentence, WasHeard.WHOLE))

    async def news(self) -> AsyncGenerator[News]:
        for nothing in ():
            yield nothing

    def unread(self) -> Sequence[Said]:
        return ()

    talking = may_go_on = False

    def stays(self, awake: bool) -> None: ...

    async def still(
        self,
        left_eye: bool = False,
        to_read: bool = False,
        turned: float | None = None,
    ) -> NoStill:
        return NoStill("nothing can be seen here")

    def wrong(self) -> Sequence[Fault]:
        return ()

    def mended(self, body: str, part: str) -> None: ...

    def let_in(self, name: str) -> None: ...

    def at_once(self, rule: Callable[[str], bool]) -> None: ...

    def claude(self, health: Health) -> None: ...

    async def stop(self, off: bool = False) -> None: ...


class Attempt:
    def __init__(
        self,
        shelf: Shelf,
        home: Home,
        prompts: Prompts,
        model: Model = MIND,
        checked: bool = True,  # False: broken on purpose, and nothing is ever stopped
        meaning: Meaning | None = None,
        bodily: bool = False,  # he's in his body, and not typed to
    ) -> None:
        self._bodily = bodily
        self._shelf, self._home, self._prompts = shelf, home, prompts
        self._model, self._checked, self._meaning = model, checked, meaning

    def _him(
        self, claude: FromShelf, folder: Path, clock: list[datetime], new: bool = False
    ) -> tuple[Mind, Store, Log, Quiet]:
        quiet = Quiet()
        his = whole.Embodied(quiet, quiet.mouths)
        mind, _, store, log = whole.build(
            *(self._home, claude, folder, lambda: clock[0]),
            None if self._bodily else Silent,
            embody=(lambda _, __: his) if self._bodily else None,
            new=new,
            prompts=self._prompts,
            model=self._model,
            meaning=self._meaning,
        )
        return mind, store, log, quiet

    async def hold(self, talk: Talk, run: str, record: bytes) -> bytes | list[Want]:
        """A talk with nobody judging it, to its end, and with notes taken of it. It
        begins from that record, and gives back what the record is afterwards."""
        return await when_quiet(lambda: self._hold(talk, run, record))

    async def _hold(self, talk: Talk, run: str, record: bytes) -> bytes | list[Want]:
        claude = FromShelf(self._shelf, run, self._checked, talk.ready)
        clock = [talk.at]
        who = talk.who or (_who(talk.adult),) * len(talk.says)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / RECORD
            file.write_bytes(record)
            mind, store, log, quiet = self._him(claude, Path(folder), clock)
            try:
                for words, speaker in zip(talk.says, who, strict=True):
                    await mind.hear(Said(words, speaker))
                    quiet.heard(mind)
                    clock[0] += PAUSE
                await mind.over()
                for n in range(NOTE_TRIES - 1):  # if that came to nothing, as at home
                    if not claude.wanted:
                        clock[0] += OVER * 4**n
                        await mind.over()
                await mind.learn()
            except Asked:
                pass
            finally:
                await mind.close()
                log.close()
                # One with nothing in it that's worth keeping has been noted as well.
                noted = all(store.is_noted(i) for i, *_ in store.list())
                store.close()
            all_of_him(Path(folder))
            if not claude.wanted and not noted:
                raise Broke("the notes of a talk that he had came to nothing")
            return claude.wanted or file.read_bytes()

    async def dreams(self, at: datetime, run: str, record: bytes) -> bytes | list[Want]:
        """The record once he has dreamt, on the morning of that day. At home it'd be
        right to go on with the last pages if one came to nothing. In here it isn't."""
        return await when_quiet(lambda: self._dreams(morning(at), run, record))

    async def _dreams(
        self, at: datetime, run: str, record: bytes
    ) -> bytes | list[Want]:
        claude = FromShelf(self._shelf, run, self._checked)
        clock = [at]
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / RECORD
            file.write_bytes(record)
            mind, store, log, _ = self._him(claude, Path(folder), clock)
            try:
                await through_the_night(mind, store, clock)
            except Asked:
                pass
            finally:
                await mind.close()
                log.close()
                store.close()
            all_of_him(Path(folder))
            return claude.wanted or file.read_bytes()

    async def on(
        self, e: Example, run: str, record: bytes = b"", who: Speaker | None = None
    ) -> Heard | list[Want]:
        """`record` is what there was before it. Otherwise he remembers nothing. `who`
        is what the interface says of whoever speaks. Otherwise the example does."""
        return await when_quiet(lambda: self._on(e, run, record, who))

    async def _on(
        self, e: Example, run: str, record: bytes, who: Speaker | None
    ) -> Heard | list[Want]:
        claude = FromShelf(self._shelf, run, self._checked)
        # A record of its own, which goes when it's been read.
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / RECORD).write_bytes(record)
            c = await self._talk(e, claude, Path(folder), who)
        return claude.wanted or _heard(e, c, set(self._home.lines.values()))

    async def _talk(
        self, e: Example, claude: FromShelf, folder: Path, label: Speaker | None
    ) -> Conversation:
        lines = [*e.earlier, e.now]
        clock = [e.times[0]]
        mind, store, log, quiet = self._him(claude, folder, clock, e.new)
        # For quiet hours. One for all of it: examples.py sees that it's clear.
        who = label or _who(e.now.who == "parent")
        if e.battery is not None:  # just as somebody starts to speak
            mind.battery(whole.NOWHERE, e.battery, talking=True)
        try:
            for i, line in enumerate(lines, 1):
                said = Said(line.says, who)
                told = None if label else _told(e, line, i == len(lines))
                then = await mind.hear(said, told)
                quiet.heard(mind)
                clock[0] += PAUSE
                if then is Then.OVER and i < len(lines):
                    raise ValueError(f"{e.id}: the conversation ends before its end")
        except Asked:
            pass
        finally:
            await mind.close()
            log.close()
            conversation = _read(store)
            store.close()
        all_of_him(folder)
        return conversation


async def when_quiet[T](attempt: Callable[[], Awaitable[T]]) -> T:
    """Three tries, because another program may be busy for a moment."""
    for _ in range(2):
        with contextlib.suppress(Busy):
            return await attempt()
    return await attempt()


async def through_the_night(
    mind: Mind, store: Store, clock: list[datetime], may_wait: bool = False
) -> int:
    """He dreams, and tries again what came to nothing, as at home. But there he goes on
    with his last pages if it never comes to anything. In here that's Broke, or he'd be
    judged by those. `may_wait`: but not if the night's money ran out before everybody's
    was written. It's how many still have to wait for another night."""
    today = clock[0].date()
    for _ in range(night.TRIES):
        await mind.dream()
        if store.night(today).done:
            break
        clock[0] += night.AGAIN + timedelta(minutes=1)
    so_far = store.night(today)
    gave_up = so_far.tries >= night.TRIES and not so_far.paged
    if not so_far.done and not gave_up:
        raise Broke("he never finished dreaming")
    ever = 10**6  # tries, so that it's all that there is
    due, wait = store.due(today, ever), store.due(today, night.TRIES)
    if gave_up or store.to_sort(today, 1, ever) or len(due) > may_wait * len(wait):
        raise Broke("a dream of his came to nothing, so he had only his last pages")
    return len(wait)


def all_of_him(folder: Path, may_wait: bool = False) -> None:
    """He goes on after most of what can go wrong, and only his log says so. An answer
    that isn't on the shelf is no fault: it's bought, and he starts again."""
    for line in (folder / LOG).read_text(encoding="utf-8").splitlines():
        _, event, *facts = line.split()
        if event == "crash" and f"kind={Asked.__name__}" not in facts:
            raise Broke(f"something of his broke ({' '.join(facts)})")
        said = {x.partition("=")[2] for x in facts}
        if said & {*SLOW} and event not in (Event.NOTES, Event.WAYS):
            raise Busy(f"this Mac was too busy ({event})")
        if (
            may_wait
            and event == Event.DREAM
            and {"step=person", "how=no_room"} < {*facts}
        ):
            continue  # through_the_night saw that only that night's money had run out
        for what in said & {*NOT_HIM}:
            raise Broke(f"{NOT_HIM[what]} ({event})")


def _who(adult: bool) -> Speaker:
    """As the terminal says it."""
    return Speaker(ADULT if adult else PERSON, CERTAIN)


def _read(store: Store) -> Conversation:
    c = store.read(store.list()[-1][0])
    assert c is not None
    return c


def _told(e: Example, line: Spoken, last: bool) -> Mapping[str, str]:
    # Always, because by himself he'd say of everybody what's true of the last to speak.
    told = {"who": KNOWN.get(line.who, NOT_KNOWN)}
    others = [KNOWN.get(w, "somebody not known") for w in e.present if w != line.who]
    if last and others:
        told["also_there"] = "; ".join(others)
    if last and e.setting:
        told["also_known"] = e.setting
    return told


def no_brackets(words: str) -> str:
    """For the judge, what's in round brackets wasn't spoken. So one that was is written
    as a curly one, or he could say anything in brackets and nobody would judge it. The
    check lets no curly one through, so it's never his own. Nothing else is changed: a
    dash, say, would turn a sum into another one."""
    return words.replace("(", "{").replace(")", "}")


def _heard(e: Example, c: Conversation, fixed: Set[str]) -> Heard:
    exchanges: list[Exchange] = []
    for line, t in zip([*e.earlier, e.now], c.turns, strict=True):
        said: list[str] = []
        spoken: list[str] = []
        for p in t.parts:
            if p.stopped is None:
                said += [f"({x})" for x in p.looks.split(", ") if x]
                if p.words:
                    said.append(no_brackets(p.words))
                    spoken.append(p.words)
        stops = tuple((p.stopped, p.words) for p in t.parts if p.stopped is not None)
        doubts = tuple((p.doubted, p.words) for p in t.parts if p.doubted is not None)
        own = [p for p in t.parts if p.words and p.words not in fixed]
        exchanges.append(
            Exchange(
                line.who,
                line.says,
                " ".join(said),
                " ".join(spoken),
                t.ended or "",
                stops,
                doubts,
                t.look is Seen.YES,
                sum(p.stopped != Stop.DROPPED for p in own),
                sum(p.stopped in DOUBTFUL or p.doubted is not None for p in own),
                tuple(t.flags),
            )
        )
    return Heard(tuple(exchanges))
