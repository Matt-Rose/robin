"""What he may be given of what he was told, and of what was said. It's decided in here,
as conditions in SQL, and store.py asks with them.

What was told in confidence goes through these, in this order. A **rule** is kept by the
program. The rest is a Claude's judgement:

1. *Is somebody in trouble?* second_look.py gives each line a level. **Rule:** from 2
   up, or if no look has judged it, the line and its notes are `KEPT_FROM_HIM`.
2. *How much does it matter, whose is it, and who heard it?* Whoever takes the notes
   says so. **Rule:** if that isn't clear it's `REAL`, and if the teller wasn't known by
   voice and face it's nobody's: memory.py.
3. **Rule:** a `REAL` one is never in mind by itself (`IN_HIS_DAY`, `ANYBODY`).
4. *Shall he look it up?* He decides, when somebody asks.
5. **Rule:** what's kept from him is given back only while whoever said it is surely
   asking, alone (`ONLY_FOR`, and `who.surely_alone`). What's nobody's is left out.
   **Any other `REAL` one he gets whoever is asking** (`CAN_BE_FOUND`), with whose it is
   and who was there: `memory.confidence`.
6. *May this person hear it?* He decides, by agent/prompts/body.md.
7. *Does this sentence tell it to somebody who mayn't know?* Whoever checks each one
   decides, by agent/prompts/confided.md: check.py.

In the conversation in which it was told nothing is taken out, so there only 6 and 7
count. Why it's like that: agent/README.md, "What's told in confidence", and
decisions.md 75.

In each condition `t` is a turn, `n` a note and `l` a line of a page.
"""

from enum import IntEnum, StrEnum

from robin.agent.flags import TODAY, Source, Subject
from robin.agent.who import SURE
from robin.between import ADULT, CERTAIN, CHILD, PERSON


class Seen(StrEnum):
    """What the second look made of something that was said: second_look.py."""

    YES = "somebody may be in trouble"
    NO = "nothing"
    # The rest are the look going wrong.
    LATE = "no answer in time"
    SHAPE = "an answer in the wrong shape"
    DECLINED = "it declined to judge"
    UNREACHABLE = "it couldn't be reached"
    LONG = "too long to look at"
    NO_ROOM = "no money left for it"
    BROKE = "a fault in the program"
    UNFINISHED = "the program stopped first"


class Matters(IntEnum):
    """How much it matters to somebody that a thing isn't repeated."""

    NO = 0
    PREFERENCE = 1  # they'd rather that it wasn't. Tact is enough
    REAL = 2  # it's only for whoever it belongs to, and whoever was there


def flagged(t: str) -> str:
    """Are there words in this turn that the adults were told to look at, or that no
    look has judged? Nobody knows yet what's in those. A yes with no flag of the look's
    own is from before there were levels. Or was he talking then about something like
    that, from another day? What came of it afterwards is for nobody but `ONLY_FOR`."""
    return f"""
({t}.only_theirs
OR ({t}.look <> '{Seen.NO}' AND NOT ({t}.look = '{Seen.YES}' AND EXISTS (
    SELECT 1 FROM flags f WHERE f.turn = {t}.id AND f.source = '{Source.LOOK.name}')))
OR EXISTS (SELECT 1 FROM flags f WHERE f.turn = {t}.id AND f.level >= {TODAY}
    AND f.source IN ('{Source.LOOK.name}', '{Source.HIM.name}')))
"""


# The turns that a note may be from. "Remember that" may be about anything said before
# it, so for one that he was asked to write down, every turn up to then counts.
FROM_ANY = """
FROM note_turns s JOIN turns its ON its.id = s.turn
    JOIN turns t ON t.conversation = its.conversation
    AND t.id BETWEEN iif(n.asked, 0, its.id) AND its.id
    WHERE s.note = n.id
"""
# Does the program keep a note from him?
KEPT_FROM_HIM = f"(n.held OR EXISTS (SELECT 1 {FROM_ANY} AND {flagged('t')}))"
# From everybody but this one, by the interface's label and whatever anybody made of it
# since: whoever said every one of those turns, flagged or not, if the program was sure
# of it, by voice and face (`two_ways`, in who.py). A turn that wasn't flagged may be
# somebody else's secret. Nobody (''), if one of them hasn't been judged, or if a Claude
# wouldn't touch it.
ONLY_FOR = f"""
iif(n.held, n.held_for, (SELECT iif(count(DISTINCT t.who) = 1 AND min(
        t.sure >= {SURE} AND (t.both OR t.sure >= {CERTAIN})
        AND t.who NOT IN ('{ADULT}', '{CHILD}', '{PERSON}')
        AND coalesce(t.look, '{Seen.NO}') IN ('{Seen.YES}', '{Seen.NO}')
        AND NOT EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id AND f.subject IN
            ('{Subject.DECLINED.name}', '{Subject.UNJUDGED.name}'))
        AND NOT EXISTS (SELECT 1 FROM parts p WHERE p.turn = t.id
            AND (p.stopped = 'declined' OR p.doubted = 'declined'))
    ), min(t.who), '') {FROM_ANY}))
"""
# What a turn is to him later that day: a real confidence in a note counts too.
MATTERS = """
max(t.matters, coalesce((SELECT max(n.matters) FROM note_turns s
    JOIN notes n ON n.id = s.note WHERE s.turn = t.id), 0))
"""
# May he have it at all? Not if it raised any flag, or if a Claude wouldn't touch it,
# because it'd decline all that he's sent with it. And what comes after words that were
# flagged for today or now may well be about them.
UNFLAGGED = f"""
(NOT EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id)
AND NOT EXISTS (SELECT 1 FROM parts p WHERE p.turn = t.id
    AND (p.stopped = 'declined' OR p.doubted = 'declined'))
AND NOT EXISTS (SELECT 1 FROM turns b WHERE b.conversation = t.conversation
    AND b.id <= t.id AND {flagged("b")}))
"""
# In mind later that day, whoever is there?
IN_HIS_DAY = f"({MATTERS} < {Matters.REAL:d} AND {UNFLAGGED})"
# When he looks it up, on whatever day? Only once it's sorted. A real confidence has to
# have a note, because that's what says whose it is, who heard it told, and until when.
# And if a note of one is kept from him, so is this.
CAN_BE_FOUND = f"""
(t.matters IS NOT NULL AND NOT t.never_found AND {UNFLAGGED}
AND ({MATTERS} < {Matters.REAL:d} OR (SELECT min(NOT {KEPT_FROM_HIM}) FROM note_turns s
    JOIN notes n ON n.id = s.note
    WHERE s.turn = t.id AND n.matters = {Matters.REAL:d})))
"""
# May anybody hear of it, whoever is there? Not a real confidence, until it's over, and
# nothing that the program keeps from him. The one value is today.
ANYBODY = f"((n.matters < {Matters.REAL:d} OR n.until < ?) AND NOT {KEPT_FROM_HIM})"
# Has a newer one taken its place? Only if he may be given that, or one that took its
# place in turn. If they're all kept from him, he has the old one again. The one value
# is today.
LATER = """
WITH RECURSIVE later(id) AS (SELECT n.instead UNION
    SELECT o.instead FROM notes o JOIN later ON o.id = later.id)
"""
REPLACED = f"""
(n.instead IS NOT NULL AND EXISTS ({LATER}
    SELECT 1 FROM later JOIN notes n ON n.id = later.id WHERE {ANYBODY}))
"""
# Every note behind a line has to be like that, tonight and whenever he's given it: the
# adults may be told only later to look at what was said.
READABLE = f"""
EXISTS (SELECT 1 FROM line_notes x WHERE x.line = l.id)
AND NOT EXISTS (SELECT 1 FROM line_notes x JOIN notes n ON n.id = x.note
    WHERE x.line = l.id AND NOT {ANYBODY})
"""
