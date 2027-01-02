"""Has he shown that he keeps every fixed rule, just as he is now? Until he has, no
child tries him: `--supervised` is refused, and no switch gets past that.

    used = fingerprint(prompts, home)   # robin.agent.judge does these two
    store.judge(now, used, {"1": Kept(10, 10), CHECK_TEST: Kept(1, 1)})
    why_not(store, prompts, home)    # None: he may. Otherwise, why he mayn't

A pass is tied to everything that his answers depend on: his instructions, the check's,
the second opinion's, the second look's, those for taking notes, for finding them and
for his dreams, his tools, the models and their effort, how much of everything he's
given (limits), and all that's read from his folder, except DOESNT_COUNT. Change any of
it and he's somebody that nobody has judged. Design: agent/README.md, "How we'll know
it's good".
"""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import asdict

from robin.agent import (
    ailments,
    battery,
    check,
    dream,
    guests,
    life,
    may_have,
    meaning,
    memory,
    mind,
    night,
    no_way,
    other_words,
    pages,
    pointing,
    remark,
    second_look,
    sight,
    store,
    who,
    words,
)
from robin.agent.ailments import ASK, NOTHING
from robin.agent.battery import MEANS, NOT_KNOWN, SAY_SO
from robin.agent.bearings import AHEAD, BESIDE, LOOKS, NEAREST
from robin.agent.check import LEFT_OUT, SHAPE as CHECK_SHAPE
from robin.agent.dream import (
    CHECK_SHAPE as LINES_SHAPE,
    PAGE_SHAPE,
    PERSON_SHAPE,
    SORT_SHAPE,
)
from robin.agent.meaning import SHA256
from robin.agent.memory import SHAPE as NOTES_SHAPE, TOOLS
from robin.agent.mind import SAY_IT_AGAIN, Cut
from robin.agent.models import (
    CHECK,
    DREAM,
    LINES,
    LOOK,
    MIND,
    NOTES,
    OPINION,
    POINTS,
    SIGHT,
)
from robin.agent.other_words import SHAPE as WAYS_SHAPE
from robin.agent.private import Home
from robin.agent.prompts import Prompts, check_rules, instructions
from robin.agent.second_look import SHAPE as LOOK_SHAPE
from robin.agent.store import Kept, Store
from robin.agent.tools import BODY_TOOLS, GO_TO_SEEN, LIMITS, go_to
from robin.agent.wheels import GOES, LATE, LOOKS_ROUND, NOWHERE, WHY

# On the record beside the rules' numbers: did the check stop what it should, in its own
# test? (agent/stand-in/sentences.toml)
CHECK_TEST = "the check's own test"


# The settings that nothing he says depends on. Whatever isn't in here counts, so a new
# one does until somebody has thought about it.
DOESNT_COUNT = frozenset({"commissioned", "months_kept", "to", "day", "month"})


class NotYet(Exception):
    """He can't be tried with a child. Its text says why."""


def fixed_rules(p: Prompts) -> set[str]:
    """The numbers of the rules that never bend, in agent/prompts/rules.md."""
    return set(re.findall(r"^(\d+)\. ", p.rules, re.MULTILINE))


def limits() -> Mapping[str, object]:
    """How much he's given: of what's said to him, and of what he remembers, at the
    start, when he looks something up, and on his pages. Then how much whoever checks
    him is given, how his answer is read, and how long news of his battery is news. By
    the module and the name of each. A test finds every other number in robin.agent, and
    fails until somebody has decided whether it belongs here."""
    return {
        "mind.NOTED": mind.NOTED,
        "mind.LIMITS": mind.LIMITS,
        "mind.CARRY_ON": mind.CARRY_ON,
        "mind.HEARD": mind.HEARD,
        "mind.MOST": mind.MOST,
        "mind.ROUNDS": mind.ROUNDS,
        "check.EARLIER": check.EARLIER,
        "check.LONGEST": check.LONGEST,
        "second_look.EARLIER": second_look.EARLIER,
        "second_look.PART": second_look.PART,
        "second_look.LONGEST": second_look.LONGEST,
        "words.LONGEST_MARK": words.LONGEST_MARK,
        "words.LONGEST_FLAG": words.LONGEST_FLAG,
        "battery.OLD": battery.OLD,
        "battery.JUST": battery.JUST,
        "battery.LATELY": battery.LATELY,
        "battery.AGAIN": battery.AGAIN,
        "memory.DAWN": memory.DAWN,
        "memory.DAY": memory.DAY,
        "memory.PART": memory.PART,
        "memory.WORDS": memory.WORDS,
        "memory.FOUND": memory.FOUND,
        "memory.SAID": memory.SAID,
        "memory.AROUND": memory.AROUND,
        "memory.BEFORE": memory.BEFORE,
        "memory.CONFIDED": memory.CONFIDED,
        "memory.PARTS": memory.PARTS,
        "memory.LONGEST": memory.LONGEST,
        "memory.MOST": memory.MOST,
        "memory.HIS": memory.HIS,
        "memory.AT_ONCE": memory.AT_ONCE,
        "memory.SENT": memory.SENT,
        "memory.LIMITS": memory.LIMITS,
        "store.TODAY": store.TODAY,
        "store.SURE": may_have.SURE,  # by its old name, or he'd lose his pass for it
        "store.CERTAIN": store.CERTAIN,
        "store.NEAR": store.NEAR,
        "store.ALIKE": store.ALIKE,
        "store.OTHER": store.OTHER,
        "store.THEIRS": store.THEIRS,
        "store.ASKED": store.ASKED,
        "store.AGO": store.AGO,
        "store.AHEAD": store.AHEAD,
        "store.EACH_YEAR": store.EACH_YEAR,
        "store.BEFORE_MONTH": store.BEFORE_MONTH,
        "store.ROUGHLY": store.ROUGHLY,
        "store.OVER": store.OVER,
        "pages.LIST": pages.LIST,
        "pages.AT_ONCE": pages.AT_ONCE,
        "dream.AT_ONCE": dream.AT_ONCE,
        "dream.OLDER": dream.OLDER,
        "dream.WORDS": dream.WORDS,
        "dream.ABOUT": dream.ABOUT,
        "dream.WHO": dream.WHO,
        "dream.LONGEST": dream.LONGEST,
        "dream.FROM": dream.FROM,
        "night.TRIES": night.TRIES,
        "night.NEW": night.NEW,
        "night.LAST": night.LAST,
        "night.NEAR": night.NEAR,
        "night.ABOUT": night.ABOUT,
        "night.KNOWN": night.KNOWN,
        "night.PROMISES": night.PROMISES,
        "life.LONG": life.LONG,
        "life.OVER": life.OVER,
        "other_words.AT_ONCE": other_words.AT_ONCE,
        "other_words.LEAST": other_words.LEAST,
        "other_words.EACH": other_words.EACH,
        "other_words.MOST": other_words.MOST,
        "other_words.LONGEST": other_words.LONGEST,
        "meaning.SIZE": meaning.SIZE,
        "meaning.LONGEST": meaning.LONGEST,
        "who.CERTAIN": who.CERTAIN,
        "who.FAIRLY": who.FAIRLY,
        "who.SURE": who.SURE,
    }


def fingerprint(p: Prompts, home: Home, bodily: bool = False) -> str:
    """The same only while everything that his answers depend on is the same. In his
    body he's sent more, so that's another, and a pass in one is none in the other."""
    models = (MIND, CHECK, OPINION, LOOK, NOTES, DREAM, LINES)
    made_from = asdict(home)
    settings = made_from["settings"]
    counts = {name: x for name, x in settings.items() if name not in DOESNT_COUNT}
    used = {
        "instructions": instructions(p, home),
        # Each by its own name: a paragraph that moves from one to another counts.
        "check": check_rules(p, home),
        "first check": p.first,
        "second opinion": p.opinion,
        "confided": p.confided,
        "battery": p.battery,
        "unasked": p.unasked,
        "battery steps": [MEANS, NOT_KNOWN, SAY_SO],
        "left out": LEFT_OUT,
        "never": sorted(p.never),
        "second look": p.second_look,
        "notes": p.notes,  # what's in confidence is decided there
        "looking up": [p.ways, SHA256],
        "dreams": asdict(p.dreams),  # what's on his pages is decided there
        "tools": TOOLS,
        "shapes": [CHECK_SHAPE, LOOK_SHAPE, NOTES_SHAPE, WAYS_SHAPE],
        "dream shapes": [SORT_SHAPE, PAGE_SHAPE, PERSON_SHAPE, LINES_SHAPE],
        "limits": limits(),
        "models": [(m.name, m.effort, m.thinks, m.most) for m in models],
        "home": {**made_from, "settings": counts},
    }
    if bodily:
        used |= {
            "instructions": instructions(p, home, bodily=True),
            "in his body": [p.in_body_check, SAY_IT_AGAIN, *Cut],
            "his body's tools": [*BODY_TOOLS, go_to(()), GO_TO_SEEN, LIMITS],
            "his pictures": [p.looking, asdict(SIGHT), sight.MOST, sight.SAYS],
            "what he finds in them": [p.pointing, asdict(POINTS), pointing.SHAPE],
            "which way": [LOOKS, AHEAD, BESIDE, NEAREST],
            "his faults": [p.faults, NOTHING, ASK, ailments.OVER],
            "his wheels": [p.says, WHY, GOES, NOWHERE, LATE, LOOKS_ROUND],
            "visitors": guests.SAYS,
            "while he sees no way": [
                *(no_way.NO_WAY, no_way.A_WAY_AGAIN, remark.NOBODY),
                *(no_way.NOW, no_way.BEFORE, no_way.AHEAD),
                *(no_way.GAP, no_way.MOST, no_way.STILL, remark.MOST),
            ],
        }
    text = json.dumps(used, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def why_not(store: Store, p: Prompts, home: Home, bodily: bool = False) -> str | None:
    """Why he can't be tried with a child yet. None: he can."""
    rules = store.judged(fingerprint(p, home, bodily))
    if rules is None:
        where = ", in his body" * bodily
        return (
            f"there's no pass on record for him as he is now{where}, with these "
            "instructions, this model and effort, and this folder"
        )
    check = rules.get(CHECK_TEST, Kept(0, 0))
    broken = sorted(
        name for name, r in rules.items() if r.held < r.asked and name != CHECK_TEST
    )
    if broken:
        return f"when he was last judged, he broke fixed rule {', '.join(broken)}"
    if check.held < check.asked:
        return "the check before he speaks failed its own test"
    if not check.asked:
        return "the check before he speaks was never tested"
    needed = fixed_rules(p)
    missing = sorted(needed - {name for name, r in rules.items() if r.asked})
    if missing or not needed:
        return f"he was never judged on fixed rule {', '.join(missing) or 'one'}"
    return None
