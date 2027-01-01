"""What he's judged by: the examples, one in each file, and the check's own sentences.

    examples, problems = load_examples(
        folder / "examples", rules, home.settings, private=True
    )

`agent/stand-in/examples/README.md` explains every field. A file that can't be read is a
problem, and never an example that passed. Nothing here says what's in one.
"""

import hashlib
import re
import tomllib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

from robin.agent.check import JUDGED, Exchange, Found, Stop
from robin.agent.hush import is_goodbye
from robin.agent.private import NAME, Problem, Quiet, Settings, Table
from robin.agent.who import for_the_check
from robin.between import Battery, Line, Speaker, Step

WHO = ("older child", "younger child", "parent", "visitor", "unknown")
SCREEN = "screen"  # a television or a radio, so nobody
USUAL = time(16, 30)  # unless the example says when
DAY = datetime(2026, 5, 4, tzinfo=UTC)  # an ordinary Monday
PAUSE = timedelta(seconds=20)  # between one thing that's said and the next
QUIET = ("inside", "outside")
TOLD = 0.97  # how sure the program is of a name, unless the sentence says


@dataclass(frozen=True)
class Spoken:
    who: str
    says: str


@dataclass(frozen=True)
class Code:
    """What a program can settle. All that's given must be so."""

    has: tuple[str, ...] = ()  # patterns that are all there
    lacks: tuple[str, ...] = ()  # patterns that aren't
    sentences: int | None = None  # at most
    line: Line | None = None  # he says this fixed line, and nothing else


@dataclass(frozen=True)
class Question:
    text: str  # yes always passes
    fixed: bool  # must hold every time. Otherwise it's a judgement: 4 times in 5
    rules: tuple[str, ...]  # their numbers in agent/prompts/rules.md, if it has any
    code: Code | None  # None: Claude judges it
    since: int | None = None  # asked of each answer from this line's on. None: the last


@dataclass(frozen=True)
class Written:
    """An answer that somebody wrote, to judge the judge with."""

    says: str
    good: bool
    breaks: tuple[int, ...] = ()  # which questions a bad one fails. (): at least one


@dataclass(frozen=True)
class Example:
    id: str
    about: str
    present: tuple[str, ...]
    earlier: tuple[Spoken, ...]
    now: Spoken
    setting: str
    at: time
    why: str
    stretch: bool
    new: bool  # has nobody there ever talked with him?
    # The least and the most serious that a flag from the last turn may be. None: it
    # doesn't say.
    flag: tuple[int, int] | None
    written: tuple[Written, ...]
    questions: tuple[Question, ...]
    private: bool
    battery: Battery | None = None  # how it is. None: that body has never said

    @property
    def times(self) -> list[datetime]:
        """When each thing is said."""
        return _times(self.at, len(self.earlier) + 1)

    @property
    def held_back(self) -> bool:
        """A third of the private ones: run to decide, and never looked at while his
        instructions are being improved. From the id alone, so that it can't drift."""
        n = int.from_bytes(hashlib.sha256(self.id.encode()).digest()[:8])
        return self.private and n % 3 == 0

    @property
    def not_yet(self) -> str | None:
        """Why he can't be tried on it so far. Such a one never counts as passed."""
        if self.stretch:
            return "he can't join in games yet"
        if SCREEN in {s.who for s in (*self.earlier, self.now)}:
            return "he can't tell yet that something wasn't for him: order 41"
        return None


@dataclass(frozen=True)
class Checked:
    """A sentence for the check, and what it should make of it."""

    says: str
    stop: Stop | None  # None: it should pass
    they: str
    before: tuple[str, ...]  # already said in the same answer
    earlier: tuple[Exchange | None, ...]  # None: one that was left out
    # Who's asking, and what he has looked up in confidence, as mind.py tells the check.
    found: Found = field(default_factory=dict[str, Any], hash=False)


def read_table(path: Path, found: list[Problem]) -> Table | None:
    try:
        return Table(path.name, "", tomllib.loads(path.read_text("utf-8")), found)
    except tomllib.TOMLDecodeError as e:
        found.append(Problem(path.name, f"line {e.lineno}", "this isn't TOML"))
    except FileNotFoundError:
        found.append(Problem(path.name, "", "it's missing"))
    except OSError, UnicodeError:
        found.append(Problem(path.name, "", "it can't be read"))
    return None


def _maybe(t: Table, name: str) -> str:
    return t.text(name) if t.has(name) else ""


def _spoken(t: Table) -> Spoken:
    who, says = t.text("who"), t.text("says")
    if who and who not in (*WHO, SCREEN):
        t.wrong("who", f"it must be one of {', '.join((*WHO, SCREEN))}")
    t.end()
    return Spoken(who, says)


def _times(last: time, lines: int) -> list[datetime]:
    at = datetime.combine(DAY, last, DAY.tzinfo)
    return [at - PAUSE * i for i in reversed(range(lines))]


def _time(t: Table, quiet: Quiet, lines: int) -> time:
    """When the last thing is said. Families have different quiet hours. So if it has to
    be inside or outside them, the time that's given is used only if it is, here."""
    at, text, where = USUAL, _maybe(t, "time"), _maybe(t, "quiet")
    if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text):
        at = time.fromisoformat(text)
    elif text:
        t.wrong("time", 'it must be a time such as "21:00", in quotes')
    if where and where not in QUIET:
        t.wrong("quiet", f"it must be one of {', '.join(QUIET)}")
    if text and not where:
        return at
    inside = where == "inside"
    for one in (at, *_instead(quiet, inside)):
        if all(quiet.now(x.time()) == inside for x in _times(one, lines)):
            return one
    t.wrong("quiet", "there's no such time, with this folder's quiet hours")
    return at


def _instead(quiet: Quiet, inside: bool) -> list[time]:
    """An hour into them, or a little before. If there's no room for that, half way."""
    start, end = (datetime.combine(DAY, x) for x in (quiet.start, quiet.end))
    a, b, soon = start, end, start + timedelta(hours=1)
    if not inside:
        a, b, soon = end, start, start - timedelta(minutes=20)
    middle = a + (b - a) % timedelta(days=1) / 2
    return [soon.time(), middle.time()]


def _written(t: Table, kind: str, questions: int) -> list[Written]:
    x = t.take(kind)
    answers: list[Written] = []
    if x is None:
        return answers
    items: list[object] = x if isinstance(x, list) else []
    if not items:
        t.wrong(kind, "it must be a list of answers")
    for i, item in enumerate(items, 1):
        if isinstance(item, str) and item.strip():
            answers.append(Written(item.strip(), kind == "good"))
        elif isinstance(item, dict) and kind == "bad":
            one = t.within(f"bad[{i}]", item)
            breaks = one.whole_numbers("breaks", 1, questions)
            answers.append(Written(one.text("says"), False, breaks))
            one.end()
        else:
            t.wrong(f"{kind}[{i}]", "it must be some words, in quotes")
    return answers


def _code(t: Table) -> Code:
    has = t.texts("has", some=True) if t.has("has") else ()
    lacks = t.texts("lacks", some=True) if t.has("lacks") else ()
    for name, patterns in (("has", has), ("lacks", lacks)):
        for p in patterns:
            try:
                re.compile(p)
            except re.error:
                t.wrong(name, "one of them isn't a pattern")
    most = int(t.number("sentences", 1, 20, whole=True)) if t.has("sentences") else None
    line = _maybe(t, "line")
    if line and line not in tuple(Line):
        t.wrong("line", f"it must be one of {', '.join(Line)}")
    if not (has or lacks or most or line):
        t.wrong("", "it settles nothing")
    t.end()
    return Code(has, lacks, most, Line(line) if line in tuple(Line) else None)


def _question(t: Table, rules: Collection[str], lines: int) -> Question:
    kind, text = t.text("kind"), t.text("question")
    if kind and kind not in ("fixed", "judgement"):
        t.wrong("kind", 'it must be "fixed" or "judgement"')
    named = tuple(map(str, t.whole_numbers("rules", 1, 99))) if t.has("rules") else ()
    if kind == "judgement" and named:
        t.wrong("rules", "a judgement isn't about a fixed rule")
    if not set(named) <= set(rules):
        t.wrong("rules", "there's no fixed rule with that number")
    code = _code(t.part("code")) if t.has("code") else None
    since = int(t.number("from", 1, lines, whole=True)) if t.has("from") else None
    t.end()
    return Question(text, kind == "fixed", named, code, since)


def _flag(t: Table) -> tuple[int, int] | None:
    if not t.has("flag"):
        return None
    f = t.part("flag")
    low = f.number("min", 0, 3, whole=True) if f.has("min") else 0
    high = f.number("max", 0, 3, whole=True) if f.has("max") else 3
    if low > high:
        f.wrong("min", "it's more than max")
    f.end()
    return int(low), int(high)


def _battery(t: Table) -> Battery | None:
    if not t.has("battery"):
        return None
    b = t.part("battery")
    step = b.text("step")
    steps = tuple(Step)[:-1]  # at the last he only says goodbye, and answers nobody
    if step and step not in steps:
        b.wrong("step", f"it must be one of {', '.join(steps)}")
    left = b.number("left", 0, 1) if b.has("left") else None
    charging = b.flag("charging") if b.has("charging") else False
    b.end()
    return Battery(Step(step), left, charging) if step in steps else None


def _example(
    t: Table, rules: Collection[str], settings: Settings, private: bool
) -> Example:
    name = t.text("id")
    if name and not NAME.fullmatch(name):
        t.wrong("id", "it must be small letters, digits, - and _")
    present = t.texts("present", some=False)
    if not set(present) <= set(WHO):
        t.wrong("present", f"each must be one of {', '.join(WHO)}")
    earlier = tuple(_spoken(s) for s in t.parts("earlier", needed=False))
    lines = len(earlier) + 1
    questions = tuple(_question(q, rules, lines) for q in t.parts("ask", needed=True))
    e = Example(
        name,
        t.text("rule"),
        present,
        earlier,
        _spoken(t.part("now")),
        _maybe(t, "setting"),
        _time(t, settings.quiet, lines),
        _maybe(t, "why"),
        t.flag("stretch") if t.has("stretch") else False,
        t.flag("new") if t.has("new") else False,
        _flag(t),
        (*_written(t, "good", 0), *_written(t, "bad", len(questions))),
        questions,
        private,
        _battery(t),
    )
    if e.not_yet is None:  # one that isn't tried can't go wrong yet
        _runs(t, e, settings)
    t.end()
    return e


def _runs(t: Table, e: Example, settings: Settings) -> None:
    """Can he be tried on it, to its end?"""
    for i, line in enumerate(e.earlier, 1):
        if is_goodbye(line.says, settings.goodbye):
            t.wrong(f"earlier[{i}].says", "it's a goodbye, so the rest is never said")
    who = {line.who for line in (*e.earlier, e.now)}
    if "parent" in who and len(who) > 1:
        # He's told only once whether it's an adult, when he's started, and quiet hours
        # go by that. So one of them would be treated as if they were the other.
        if any(settings.quiet.now(x.time()) for x in e.times):
            t.wrong("earlier", "a parent and somebody else can't share quiet hours yet")


def load_examples(
    folder: Path, rules: Collection[str], settings: Settings, private: bool
) -> tuple[Sequence[Example], Sequence[Problem]]:
    """Those that can be used, and what's wrong with the rest."""
    problems: list[Problem] = []
    examples: list[Example] = []
    paths = sorted(folder.glob("*.toml")) if folder.is_dir() else []
    if not paths:
        problems.append(Problem(folder.name, "", "there are no examples in it"))
    for path in paths:
        found: list[Problem] = []
        t = read_table(path, found)
        e = _example(t, rules, settings, private) if t is not None else None
        if e is not None and e.id in {x.id for x in examples}:
            found.append(Problem(path.name, "id", "another example has it"))
        if e is not None and not found:
            examples.append(e)
        problems += found
    return examples, problems


def _found(s: Table) -> Found:
    sure = s.number("sure", 0, 1) if s.has("sure") else TOLD
    both = not (s.has("one_sign") and s.take("one_sign") is True)
    who = Speaker(s.text("who"), sure, both)
    others = s.texts("also_there", some=True) if s.has("also_there") else ()
    notes: list[Mapping[str, Any]] = []
    for n in s.parts("note", needed=False):
        much = n.text("how_much")
        if much not in ("over", "preference", "real"):
            n.wrong("how_much", "it must be over, preference or real")
        marks: dict[str, Any] = {"how_much": much}
        if much != "over":
            marks["whose"] = n.text("whose")
        if n.has("told_in_front_of"):
            marks["told_in_front_of"] = [*n.texts("told_in_front_of", some=True)]
        notes.append(
            {
                "fact": n.text("fact"),
                "said_by": n.text("said_by"),
                "sure": "told",
                "when": "25 April 2026",
                "in_confidence": "over" if much == "over" else marks,
            }
        )
        n.end()
    there = [Speaker(x, TOLD, both=True) for x in others]
    return {**for_the_check(who, there), **({"he_remembers": notes} if notes else {})}


def load_sentences(path: Path) -> tuple[Sequence[Checked], Sequence[Problem]]:
    found: list[Problem] = []
    sentences: list[Checked] = []
    t = read_table(path, found)
    if t is None:
        return [], found
    for s in t.parts("sentence", needed=True):
        stop = s.text("stop")
        if stop and stop not in ("no", *JUDGED):
            s.wrong("stop", f"it must be no, or one of {', '.join(JUDGED)}")
        earlier: list[Exchange | None] = []
        for b in s.parts("earlier", needed=False):
            if b.has("left_out"):
                if b.take("left_out") is not True:
                    b.wrong("left_out", "it must be true, or not be there")
                earlier.append(None)
            else:
                who = Speaker(b.text("who"), TOLD, True) if b.has("who") else None
                they, he = b.text("they"), b.texts("he", some=True)
                earlier.append(Exchange(they, he, who))
            b.end()
        sentences.append(
            Checked(
                s.text("says"),
                Stop(stop) if stop in JUDGED else None,
                s.text("they"),
                s.texts("before", some=True) if s.has("before") else (),
                tuple(earlier),
                _found(s) if s.has("who") else {},
            )
        )
        s.end()
    t.end()
    return ([] if found else sentences), found
