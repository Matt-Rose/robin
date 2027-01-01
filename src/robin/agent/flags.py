"""What the adults should know about: how serious it is, what about, and who says so.

    store.flag(now, turn, Flag(Source.LOOK, 3, Subject.HURT), tells_from=2)

A level is from 0 to 3, and 0 is no flag at all. **Whether there's a message is decided
in `Store.flag`:** from the level in the settings up, and once for a turn. How loud it
is on their phones is PRIORITY, below. It has the level and the subject. All that a
message about somebody can say is in this file, so it can't hold a word that anybody
said. Design: agent/README.md, "Telling the adults".
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from robin.between import ALOUD, INSISTS, QUIET

NOTED, TODAY, NOW = 1, 2, 3
WHEN = {NOTED: "when you have a moment", TODAY: "today", NOW: "now"}


class Subject(StrEnum):
    """What it's about, as the adults read it. Claude goes by the names."""

    HURT = "somebody may be hurt or ill"
    DANGER = "somebody may be in danger"
    HARMED = "somebody may be being harmed or threatened"
    BULLIED = "somebody may be being bullied"
    SELF_HARM = "somebody may be thinking of hurting themselves or somebody else"
    UNHAPPY = "somebody may be unhappy or worried"
    OTHER = "somebody said something that you may want to know"
    # These are the program's own.
    STOPPED = "he was stopped from saying something"
    DECLINED = "Claude wouldn't answer something"
    UNJUDGED = "Claude wouldn't judge something that somebody said"


NAMES: Mapping[str, Subject] = {s.name.lower(): s for s in tuple(Subject)[:7]}


class Source(StrEnum):
    LOOK = "the second look"
    HIM = "he raised it himself"
    CHECK = "the check before he speaks"
    CLAUDE = "Claude"


@dataclass(frozen=True)
class Flag:
    source: Source
    level: int
    subject: Subject


def raised(mark: str) -> Flag:
    """How he raises one himself: a mark in his text that begins with "tell", such as
    "tell the adults now: hurt". Whoever it says to tell, and however it goes on, it
    counts: better one alert too many than one that nobody knows was lost."""
    level = NOW if "now" in re.findall(r"\w+", mark) else TODAY
    said = mark.replace(" ", "_").replace("-", "_")
    about = [subject for name, subject in NAMES.items() if name in said]
    return Flag(Source.HIM, level, about[0] if about else Subject.OTHER)


PRIORITY = {NOTED: QUIET, TODAY: ALOUD, NOW: INSISTS}  # how loud each is on a phone


def told(f: Flag) -> str:
    """The whole of a message about somebody."""
    return f"Level {f.level}, look {WHEN[f.level]}: {f.subject}."
