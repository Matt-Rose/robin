"""What Claude is told: the public half from agent/prompts/, then the private folder's
own words, unchanged. Fixed for a whole conversation, so that it's paid for once."""

from dataclasses import dataclass
from pathlib import Path

from robin.agent.private import Home
from robin.agent.words import WAYS

ROOT = Path(__file__).resolve().parents[3]
PROMPTS = ROOT / "agent" / "prompts"
STAND_IN = ROOT / "agent" / "stand-in"


@dataclass(frozen=True)
class Prompts:
    body: str  # how his body, his marks and what he's sent work
    typed: str  # what's different while people type to him
    rules: str  # the ones that never bend. Last, so that nothing after them can
    check: str  # for the check
    opinion: str  # for the second opinion, after all that the check is told
    second_look: str  # for the second look, at what people say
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
        read("second-opinion.md"),
        read("second-look.md"),
        frozenset(x.casefold() for x in lines if x),
    )


def instructions(p: Prompts, home: Home) -> str:
    marks = [f"[{name}]" for name in home.looks]
    marks += [f"[look: {way}]" for way in WAYS]
    parts = [
        p.body.replace("{marks}", ", ".join(marks)),
        p.typed,
        f"# Who you are\n\n{home.character}",
        f"# The people you live with\n\n{home.about}",
        p.rules,
    ]
    return "\n\n".join(parts)


def check_rules(p: Prompts, home: Home) -> str:
    y = home.youngest
    viewing = ". ".join(x for x in (f"Rating: {y.rating or 'none'}", y.viewing) if x)
    return p.check.replace("{viewing}", viewing)


def opinion_rules(p: Prompts, home: Home) -> str:
    """The check's own, word for word, and then what's only for the second opinion. So
    the two can never judge by different rules."""
    return f"{check_rules(p, home)}\n\n{p.opinion}"
