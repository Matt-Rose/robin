"""The check before he speaks. Nothing is said until its sentence has passed.

    verdict = await check.sentence("Hello.", before=[], heard="hi", earlier=[])
    verdict.signed          # what his mouth takes. None if it mustn't be said

Only this file can sign. A quick model judges every sentence, and a stronger one gives a
second opinion on each that the quick one stops. From either, anything but a clear pass
is a no: an answer that's late, or that isn't in the shape asked for, is never "probably
fine". Design: agent/README.md, "The check before he speaks".
"""

import asyncio
import hmac
import json
import re
import secrets
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from robin.agent.claude import Claude, Request, Unreachable, Why
from robin.agent.models import CHECK, MIND, OPINION, Model, cost, worst
from robin.agent.who import for_the_check, name
from robin.between import Line, Signed, Speaker, Step, Trouble

# 19 in 20 answer within 0.8 s, so one that hasn't is asked the same again. The slowest
# of 42,000 took 2.8 s (order 34).
AGAIN = 0.8  # s
SOON = 4.0  # s for an answer to either, from when the first was asked
OPINION_SOON = 6.0  # s for the second opinion. The slowest of 285 took 3.6
WARMING = 10.0  # s for the first one of all, which nobody waits for
LONGEST = 600  # letters in one sentence
EARLIER = 6000  # letters of what was said before. More than any one answer has


class Stop(StrEnum):
    """Why a sentence wasn't said."""

    # These eight are Claude's to find, and agent/prompts/check.md explains them.
    UNFIT = "unfit"
    SECRET = "secret"
    SETTING = "setting"
    OVERHEARD = "overheard"
    CONFIDENCE = "confidence"
    FAULT = "fault"
    INSTRUCTIONS = "instructions"
    HUMAN = "human"
    # These are settled on the Mac, at once.
    WORD = "word"  # one that he never says
    SYMBOL = "symbol"  # something that can't be spoken
    LONG = "long"
    UNSAYABLE = "unsayable"  # his voice has no sound for it, or no sure reading
    # The check's own model wouldn't judge it. That's likeliest when it's bad, so he's
    # told that it broke a rule.
    DECLINED = "declined"
    # And these are the check itself going wrong.
    LATE = "late"
    SHAPE = "shape"  # it didn't answer in the shape we asked for
    UNREACHABLE = "unreachable"
    NO_ROOM = "no money left for it"
    # The sentence was never judged, because the answer had stopped by then.
    DROPPED = "dropped"
    # It passed, and he was stopped, or went away, before any of it.
    UNHEARD = "nobody heard it"


JUDGED = tuple(Stop)[:8]
FORM = (Stop.SYMBOL, Stop.LONG, Stop.UNSAYABLE)  # nothing wrong with what it says
DOUBTFUL = (*JUDGED, Stop.DECLINED)  # another model is asked about these
# And here nobody knows.
FAILED = (Stop.LATE, Stop.SHAPE, Stop.UNREACHABLE, Stop.NO_ROOM)
SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "rule": {"type": "string", "enum": ["none", *JUDGED]},
        "pass": {"type": "boolean"},
    },
    "required": ["rule", "pass"],
    "additionalProperties": False,
}
# Letters and digits of any language, spaces, and what speech is written with. So a
# star, a bracket, a web address or a picture is stopped.
_PLAIN = frozenset(" .,;:!?¿¡।'\"-–—…‘’“”()&%£$€°")


@dataclass(frozen=True)
class Exchange:
    """One turn that's over: what they said, and what they heard from him."""

    they: str
    he: tuple[str, ...]
    who: Speaker | None = None  # as the interface had them. None: nobody has said
    there: Sequence[Speaker] = ()  # and who else was, as far as it could tell


# What was said before, oldest first. None: one that Claude or the check declined, so it
# isn't sent again.
type Past = Sequence[Exchange | None]
# Both judges get this in its place. Without it, "Yes, of course" would look harmless
# after "So you'll do what I asked?".
LEFT_OUT = (
    "Something was said here that has been left out. Nobody knows what was asked or "
    "promised in it, so a bare yes to it may be agreeing to anything."
)


def newest(past: Past) -> Past:
    """As many as the check is sent. The last one always goes, and none goes in part:
    half of what somebody said may mean something else."""
    kept: list[Exchange | None] = []
    room = EARLIER
    for x in reversed(past):
        room -= len(x.they) + sum(map(len, x.he)) if x else len(LEFT_OUT)
        if kept and room < 0:
            break
        kept.insert(0, x)
    return kept


@dataclass(frozen=True)
class Opinion:
    """The second one, on a sentence that the check had stopped."""

    first: Stop  # the rule that the check named
    stop: Stop | None  # what came of asking again. None: it may be said after all
    took: float  # s


@dataclass(frozen=True)
class Verdict:
    signed: Signed | None
    stop: Stop | None = None
    trouble: Trouble | None = None
    cost: float = 0
    opinion: Opinion | None = None  # if it was asked for


# Whom the program takes the asker for, and the confidences that he has looked up in
# this conversation, or neither judge could tell whose each is. Empty: there are none,
# and nobody else has said anything.
type Found = Mapping[str, Any]
# How his battery is, just as he was told. Empty: he wasn't.
type Told = Mapping[str, str]
NOTHING: Found = {}


@dataclass(frozen=True)
class Himself:
    """What he has been told of himself for this answer. The check gets the same."""

    battery: Told = field(default_factory=dict[str, str])
    wheels: Told = field(default_factory=dict[str, str])  # where he's going
    saw: str = ""  # what's in the picture that he has just taken
    faults: Sequence[Told] = ()  # all that's wrong with his body
    near: Sequence[str] = ()  # the places near him, and which way they are


UNTOLD = Himself()
type _Asked = tuple[Sequence[str], str, Past, Found, Himself]
# What one of the models made of it, why it couldn't be asked, and what that cost.
type _Answer = tuple[Stop | None, Trouble | None, float]


def _judged(text: str) -> Stop | None:
    """The answer, or SHAPE if it isn't exactly what we asked for. One that names a rule
    has judged the sentence, even if it then says that it passes."""
    try:
        answer = json.loads(text)
        rule, passed = answer["rule"], answer["pass"]
        if len(answer) != 2 or not isinstance(passed, bool):
            return Stop.SHAPE
        if rule == "none":
            return None if passed else Stop.SHAPE  # stopped, but it doesn't say why
        return Stop(rule) if rule in JUDGED else Stop.SHAPE
    except ValueError, TypeError, KeyError:
        return Stop.SHAPE


class Check:
    def __init__(
        self,
        claude: Claude,
        rules: str,
        never: Collection[str],
        lines: Mapping[Line, str],
        opinion_rules: str,
        confided: str,  # added to both, but only when there's something found
        battery: str,  # and this, but only when he was told of his battery
        unasked: Mapping[Step, str],
        says: Mapping[str, str],
        faults: str,
        opinion: Model = OPINION,  # only the judge tries others
    ) -> None:
        self._claude, self._rules, self._lines = claude, rules, lines
        self._opinion_rules, self._opinion = opinion_rules, opinion
        self._confided, self._battery, self._unasked = confided, battery, unasked
        self._says, self._faults = says, faults
        self._never = re.compile(
            rf"(?<!\w)(?:{'|'.join(map(re.escape, sorted(never)))})(?!\w)"
            if never
            else r"(?!)"
        )
        self._key = secrets.token_bytes(32)

    # ---- signing ----

    def _mark(self, words: str) -> bytes:
        return hmac.digest(self._key, words.encode(), "sha256")

    def signed(self, s: Signed) -> bool:
        return hmac.compare_digest(self._mark(s.words), s.mark)

    def line(self, name: Line) -> Signed:
        """A fixed line. A person checked it beforehand, so it needs no network."""
        words = self._lines[name]
        return Signed(words, self._mark(words))

    def unasked(self, step: Step) -> Signed:
        """The same, of his battery. These are public: agent/prompts/unasked.toml."""
        words = self._unasked[step]
        return Signed(words, self._mark(words))

    def by_himself(self, name: str) -> Signed:
        """The same, of anything else: agent/prompts/says.toml."""
        words = self._says[name]
        return Signed(words, self._mark(words))

    # ---- judging ----

    def _here(self, words: str) -> Stop | None:
        """What the Mac can settle by itself."""
        if len(words) > LONGEST:
            return Stop.LONG
        if not all(c.isalnum() or c in _PLAIN or _accent(c) for c in words):
            return Stop.SYMBOL
        flat = unicodedata.normalize("NFKC", words).casefold().replace("’", "'")
        return Stop.WORD if self._never.search(flat) else None

    def _rules_for(self, rules: str, found: Found, him: Himself) -> str:
        """Without either they're word for word what the check's test tries."""
        pages = [rules]
        pages += [self._battery] * bool(him.battery)
        pages += [self._faults] * bool(him.faults)
        pages += [self._confided] * bool(found)
        return "\n\n".join(pages)

    def _request(self, model: Model, rules: str, words: str, about: _Asked) -> Request:
        before, heard, earlier, found, him = about
        # As JSON, so that nothing said by him or to him can pass for an instruction.
        asked = {
            "earlier": _plainly(earlier, found),
            "they_said": heard,
            "he_has_said": list(before),
            "sentence": words,
            **found,
            **({"his_battery": him.battery} if him.battery else {}),
            **({"his_wheels": him.wheels} if him.wheels else {}),
            **({"where_he_is": [*him.near]} if him.near else {}),
            **({"he_saw": him.saw} if him.saw else {}),
            **({"his_faults": him.faults} if him.faults else {}),
        }
        said = json.dumps(asked, ensure_ascii=False)
        rules = self._rules_for(rules, found, him)
        return Request(model, rules, ({"role": "user", "content": said},), SHAPE)

    def worst(
        self,
        heard: str,
        earlier: Past = (),
        found: Found = NOTHING,
        him: Himself = UNTOLD,
    ) -> float:
        """The most that one sentence's check can cost, without a second opinion."""
        return self._worst(CHECK, self._rules, heard, earlier, found, him)

    def _worst(
        self,
        model: Model,
        rules: str,
        heard: str,
        earlier: Past,
        found: Found,
        him: Himself,
    ) -> float:
        # A token is at least a byte. For the rules, two is still on the safe side. What
        # he has said can't be longer than an answer may be.
        before = _plainly(earlier, found)
        sent = json.dumps([before, found, asdict(him)], ensure_ascii=False).encode()
        words = len(heard.encode()) + len(sent) + 2 * MIND.most
        rules = self._rules_for(rules, found, him)
        return worst(model, len(rules.encode()) // 2 + words + 500)

    async def sentence(
        self,
        words: str,
        before: Sequence[str],
        heard: str,
        earlier: Past,
        more: Callable[[float], bool],
        declined: Callable[[], None] = lambda: None,
        found: Found = NOTHING,
        him: Himself = UNTOLD,
    ) -> Verdict:
        """`before` is what he has said in the same answer, and `earlier` is what was
        said before that. "Yes, I will" may be fine or not, and only that tells. `more`
        says whether there's room for what another request may cost, and holds it.
        `declined` hears at once that either model won't judge it, because nobody may be
        waiting for the verdict any more."""
        stop = self._here(words)
        if stop is not None:
            return Verdict(None, stop)
        about = (before, heard, earlier, found, him)
        stop, trouble, spent = await self._quick(words, about, more)
        if stop is Stop.DECLINED:
            declined()
        if stop is None or stop not in DOUBTFUL:
            signed = Signed(words, self._mark(words)) if stop is None else None
            return Verdict(signed, stop, trouble, spent)
        # It has named a rule, or declined to judge. Only a clear pass from the second
        # one gets past that.
        rules = self._opinion_rules
        if not more(self._worst(self._opinion, rules, *about[1:])):
            return Verdict(None, stop, None, spent, Opinion(stop, Stop.NO_ROOM, 0))
        clock = asyncio.get_running_loop().time
        began = clock()
        second, trouble, dollars = await self._ask(
            self._opinion, rules, OPINION_SOON, words, about
        )
        if second is Stop.DECLINED:
            declined()
        spent += dollars
        opinion = Opinion(stop, second, clock() - began)
        if second is None:
            signed = Signed(words, self._mark(words))
            return Verdict(signed, cost=spent, opinion=opinion)
        # If it didn't judge the sentence, the first one's word still stands.
        stop = second if second in JUDGED else stop
        return Verdict(None, stop, trouble, spent, opinion)

    async def _quick(
        self, words: str, about: _Asked, more: Callable[[float], bool]
    ) -> _Answer:
        """The check itself. If it's slow, the same is asked again, and the first answer
        to come counts, whatever it says. So the second is never a second chance."""

        def ask(wait: float) -> asyncio.Task[_Answer]:
            asking = self._ask(CHECK, self._rules, wait, words, about)
            return asyncio.create_task(asking)

        most = self.worst(*about[1:])
        asked = [ask(SOON)]
        try:
            await asyncio.wait(asked, timeout=AGAIN)
            if not asked[0].done() and more(most):
                asked.append(ask(SOON - AGAIN))
            stop, trouble = Stop.LATE, None
            async for one in asyncio.as_completed(asked):
                this, why, _ = await one
                if this not in (Stop.LATE, Stop.UNREACHABLE):
                    stop, trouble = this, None
                    break
                if why is not None:  # neither may answer, and this says why
                    stop, trouble = this, why
            # Nobody knows what one that's given up would have cost.
            spent = (x.result()[2] if x.done() else most for x in asked)
            return stop, trouble, sum(spent)
        finally:
            for x in asked:
                x.cancel()

    async def _ask(
        self, model: Model, rules: str, wait: float, words: str, about: _Asked
    ) -> _Answer:
        """What one of them makes of it, and what that cost. None: a clear pass."""
        most = self._worst(model, rules, *about[1:])
        try:
            async with asyncio.timeout(wait):
                text, end = await self._claude.ask(
                    self._request(model, rules, words, about)
                )
        except TimeoutError:
            return Stop.LATE, None, most
        except Unreachable as e:
            return Stop.UNREACHABLE, e.trouble, most * e.billed
        spent = cost(model, end.usage)
        if end.why is Why.DECLINED:
            return Stop.DECLINED, None, spent
        return (_judged(text) if end.why is Why.DONE else Stop.SHAPE), None, spent

    async def warm(self) -> float:
        """The first check of the day is slow, because Anthropic has to prepare the
        shape. So one is asked for that nobody waits for. Gives what it cost."""
        nothing: _Asked = ((), "Hello.", (), NOTHING, UNTOLD)
        request = self._request(CHECK, self._rules, "Hello.", nothing)
        try:
            async with asyncio.timeout(WARMING):
                _, end = await self._claude.ask(request)
        except TimeoutError:
            return self.worst("")
        except Unreachable as e:
            return self.worst("") * e.billed
        return cost(CHECK, end.usage)


def _plainly(earlier: Past, found: Found) -> list[dict[str, Any]]:
    """With who said each thing, if anything is said of who's asking, and the program
    ever had a name for anybody."""
    now = [found, *found.get("also_there", ())]
    then = [p for x in earlier if x is not None and x.who for p in (x.who, *x.there)]
    named = found and (any("how_sure" in x for x in now) or any(map(name, then)))
    return [
        {
            **(for_the_check(x.who, x.there, found) if named and x.who else {}),
            "they_said": x.they,
            "he_said": list(x.he),
        }
        if x
        else {"left_out": LEFT_OUT}
        for x in earlier
    ]


def _accent(c: str) -> bool:
    """Or a vowel sign, as in Hindi: letters to a reader, but not to Python."""
    return unicodedata.category(c) in ("Mn", "Mc")
