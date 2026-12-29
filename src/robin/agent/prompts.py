"""What Claude is told: the public half from agent/prompts/, then the private folder's
own words, unchanged. Fixed for a whole conversation, so that it's paid for once."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from robin.agent.flags import NAMES
from robin.agent.night import Prompts as Dreams
from robin.agent.private import Home
from robin.between import WAYS, Step
from robin.shared.places import ROOT

PROMPTS = ROOT / "agent" / "prompts"
STAND_IN = ROOT / "agent" / "stand-in"


@dataclass(frozen=True)
class Prompts:
    body: str  # how his body, his marks and what he's sent work
    typed: str  # what's different while people type to him
    rules: str  # the ones that never bend. Last, so that nothing after them can
    check: str  # for the check
    first: str  # for the check alone, after the rules that it shares
    opinion: str  # for the second opinion, after those same rules
    confided: str  # for both, last of all, once he has looked up a confidence
    battery: str  # for both too, while he's told how his battery is
    unasked: Mapping[Step, str]  # what he says of it by himself, at each step
    second_look: str  # for the second look, at what people say
    notes: str  # for whoever writes down what he should remember
    ways: str  # and for whoever writes down how somebody might ask about it
    dreams: Dreams  # for whoever sorts those at night, and writes and checks his pages
    never: frozenset[str]  # words that he never says, in small letters


def load_prompts(folder: Path = PROMPTS) -> Prompts:
    def read(name: str) -> str:
        return (folder / name).read_text(encoding="utf-8").strip()

    lines = [x.split("#")[0].strip() for x in read("never-say.txt").splitlines()]
    return Prompts(
        read("body.md"),
        read("typed.md"),
        read("rules.md"),
        read("check.md"),
        read("first-check.md"),
        read("second-opinion.md"),
        read("confided.md"),
        read("battery-check.md"),
        _unasked(read("unasked.toml")),
        read("second-look.md"),
        read("notes.md"),
        read("other-words.md"),
        Dreams(
            read("dream-sort.md"),
            read("dream-page.md"),
            read("dream-person.md"),
            read("dream-check.md"),
        ),
        frozenset(x.casefold() for x in lines if x),
    )


def _unasked(text: str) -> Mapping[Step, str]:
    lines = tomllib.loads(text)
    steps = tuple(Step)[1:]
    if lines.keys() != {*steps} or not all(map(str.strip, lines.values())):
        raise ValueError(f"unasked.toml needs a line for each of {', '.join(steps)}")
    return {step: lines[step] for step in steps}


def instructions(p: Prompts, home: Home) -> str:
    marks = [f"[{name}]" for name in home.looks]
    marks += [f"[look: {way}]" for way in WAYS]
    parts = [
        p.body.replace("{marks}", ", ".join(marks)).replace(
            "{subjects}", ", ".join(NAMES)
        ),
        p.typed,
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


def first_rules(p: Prompts, home: Home) -> str:
    """The rules, and then what's only for the check: when in doubt, it's a no."""
    return f"{check_rules(p, home)}\n\n{p.first}"


def opinion_rules(p: Prompts, home: Home) -> str:
    """The same rules, word for word, and then what's only for the second opinion. That
    page may allow something that the check never hears of (order 34)."""
    return f"{check_rules(p, home)}\n\n{p.opinion}"
