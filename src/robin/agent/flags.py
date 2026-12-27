"""What the adults should know about: how serious it is, what about, and who says so.

    store.flag(now, turn, Flag(Source.LOOK, 3, Subject.HURT), rings=2)

A level is from 0 to 3, and 0 is no flag at all. From the level in the settings up, the
adults get a message with the level and the subject. All that a message about somebody
can say is in this file, so it can't hold a word that anybody said. Design:
agent/README.md, "Telling the adults".
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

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


def raised(mark: str) -> Flag | None:
    """How he raises one himself: a mark in his text, as for a look, such as
    "tell the adults now: hurt". One that's nearly right still counts, because nobody
    would know that it was lost. None: it's some other mark."""
    if not re.match(r"tell\b.*\b(adult|grown)", mark):
        return None
    level = NOW if "now" in re.findall(r"\w+", mark) else TODAY
    said = mark.replace(" ", "_").replace("-", "_")
    about = [subject for name, subject in NAMES.items() if name in said]
    return Flag(Source.HIM, level, about[0] if about else Subject.OTHER)


# How loud each is on a phone: Pushover's own scale. 2 goes on until somebody answers.
INSISTS = 2
ALOUD = 0
QUIET = -1  # no sound
PRIORITY = {NOTED: QUIET, TODAY: ALOUD, NOW: INSISTS}


def told(f: Flag) -> str:
    """The whole of a message about somebody."""
    return f"Level {f.level}, look {WHEN[f.level]}: {f.subject}."
