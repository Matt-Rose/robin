"""What Claude is told: the public half from agent/prompts/, then the private folder's
own words, unchanged. Fixed for a whole conversation, so that it's paid for once."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from robin.agent.flags import NAMES
from robin.agent.guests import LINES
from robin.agent.night import Prompts as Dreams
from robin.agent.private import Home
from robin.agent.wheels import OFF, PART, SILENT, THERE
from robin.between import WAYS, Step, Why
from robin.shared.places import ROOT

PROMPTS = ROOT / "agent" / "prompts"
STAND_IN = ROOT / "agent" / "stand-in"
LOOK, HUM = "look", "hum"  # in says.toml, besides those for his wheels


@dataclass(frozen=True)
class Prompts:
    body: str  # how his body, his marks and what he's sent work
    typed: str  # what's different while people type to him
    in_body: str  # and what's there instead, once he has one
    rules: str  # the ones that never bend. Last, so that nothing after them can
    check: str  # for the check
    first: str  # for the check alone, after the rules that it shares
    opinion: str  # for the second opinion, after those same rules
    confided: str  # for both, last of all, once he has looked up a confidence
    battery: str  # for both too, while he's told how his battery is
    in_body_check: str  # for both, always, once he has a body
    unasked: Mapping[Step, str]  # what he says of it by himself, at each step
    says: Mapping[str, str]  # and what else he says by himself, in a body
    looking: str  # for whoever looks at a picture for him
    pointing: str  # and for whoever finds something in one
    faults: str  # for the check, while something is wrong with his body
    second_look: str  # for the second look, at what people say
    notes: str  # for whoever writes down what he should remember
    ways: str  # and for whoever writes down how somebody might ask about it
    dreams: Dreams  # for whoever sorts those at night, and writes and checks his pages
    never: frozenset[str]  # words that he never says, in small letters
    visitors: tuple[str, str]  # what's in `in_body` and `in_body_check` of them


def load_prompts(folder: Path = PROMPTS) -> Prompts:
    def read(name: str) -> str:
        return (folder / name).read_text(encoding="utf-8").strip()

    lines = [x.split("#")[0].strip() for x in read("never-say.txt").splitlines()]
    visitors, visitors_check = read("visitors.md"), read("visitors-check.md")
    return Prompts(
        read("body.md"),
        read("typed.md"),
        f"{read('in-his-body.md')}\n{visitors}",
        read("rules.md"),
        read("check.md"),
        read("first-check.md"),
        read("second-opinion.md"),
        read("confided.md"),
        read("battery-check.md"),
        f"{read('in-his-body-check.md')}\n\n{visitors_check}",
        _unasked(read("unasked.toml")),
        _says(read("says.toml")),
        read("looking.md"),
        read("pointing.md"),
        read("faults-check.md"),
        read("second-look.md"),
        read("notes.md"),
        read("other-words.md"),
        Dreams(
            read("dream-sort.md"),
            read("dream-page.md"),
            read("dream-person.md"),
            read("dream-himself.md"),
            read("dream-check.md"),
        ),
        frozenset(x.casefold() for x in lines if x),
        (visitors, visitors_check),
    )


def without_visitors(p: Prompts) -> Prompts:
    """If he can't learn any, he mustn't say that he can."""
    for_him, for_the_check = p.visitors
    return replace(
        p,
        in_body=p.in_body.replace(for_him, "").strip(),
        in_body_check=p.in_body_check.replace(for_the_check, "").strip(),
    )


def _unasked(text: str) -> Mapping[Step, str]:
    lines = tomllib.loads(text)
    steps = tuple(Step)[1:]
    if lines.keys() != {*steps} or not all(map(str.strip, lines.values())):
        raise ValueError(f"unasked.toml needs a line for each of {', '.join(steps)}")
    return {step: lines[step] for step in steps}


def _says(text: str) -> Mapping[str, str]:
    lines = tomllib.loads(text)
    goes = {OFF, THERE, PART, *(x.name.lower() for x in Why if x not in SILENT)}
    says = {LOOK, HUM, *goes, *LINES.values()}
    if lines.keys() != says or not all(map(str.strip, lines.values())):
        raise ValueError(f"says.toml needs a line for each of {', '.join(says)}")
    return lines


def instructions(p: Prompts, home: Home, bodily: bool = False) -> str:
    marks = [f"[{name}]" for name in home.looks]
    marks += [f"[look: {way}]" for way in WAYS]
    parts = [
        p.body.replace("{marks}", ", ".join(marks)).replace(
            "{subjects}", ", ".join(NAMES)
        ),
        p.in_body if bodily else p.typed,
        f"# Who you are\n\n{home.character}",
        f"# The people you live with\n\n{home.about}",
        p.rules,
    ]
    return "\n\n".join(parts)


def check_rules(p: Prompts, home: Home) -> str:
    """What a sentence may not do. The check and the second opinion share it."""
    y = home.youngest
    viewing = ". ".join(x for x in (f"Rating: {y.rating or 'none'}", y.viewing) if x)
    return p.check.replace("{viewing}", viewing)


def first_rules(p: Prompts, home: Home, bodily: bool = False) -> str:
    """The rules, and then what's only for the check: when in doubt, it's a no."""
    return _with_body(p, f"{check_rules(p, home)}\n\n{p.first}", bodily)


def opinion_rules(p: Prompts, home: Home, bodily: bool = False) -> str:
    """The same rules, word for word, and then what's only for the second opinion. That
    page may allow something that the check never hears of (order 34)."""
    return _with_body(p, f"{check_rules(p, home)}\n\n{p.opinion}", bodily)


def _with_body(p: Prompts, rules: str, bodily: bool) -> str:
    """Typed to, they're word for word what he was judged by."""
    return f"{rules}\n\n{p.in_body_check}" if bodily else rules
