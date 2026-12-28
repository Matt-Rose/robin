"""Who's there, and what that's worth. The interface says whom it sounds or looks like,
and how likely that is to be right (Speaker, in between.py). This file alone decides
what the mind makes of it.

A name tells him whom he's probably talking to, and he judges what he may repeat by it.
Only a name that's at least fairly sure lets anybody count as having been there when a
confidence was told. And only one that's sure lets somebody hear again what they told
him that the adults were told to look at. It unlocks nothing else: only whoever starts
him can say that it's an adult. Design: agent/README.md, "Who is there".
"""

import re
from collections.abc import Collection, Iterable, Mapping

from robin.between import ADULT, CERTAIN, CHILD, PERSON, Speaker

FAIRLY = 0.8  # from here up, a label is fairly sure. A guess, until order 57 measures
SURE = 0.95  # and from here he needn't say their name, to see if they put him right
NOT_KNOWN = "not known, so it may be a child"  # what Claude is told of most people
A_CHILD = "a child, and nobody can say which"


def is_adult(who: Speaker) -> bool:
    """Only if somebody has said so. A label that was worked out, however sure, never
    makes anybody an adult: orders 42 and 57 decide if it may."""
    return who.label == ADULT and who.sure >= CERTAIN


def name(who: Speaker) -> str | None:
    """Theirs, however sure it is."""
    return None if who.label in (ADULT, CHILD, PERSON) else who.label


def as_told(who: Speaker) -> Mapping[str, str]:
    """What Claude is told of whoever is speaking."""
    if (its := name(who)) is not None:
        return {"who": its, "how_sure": _how_sure(who)}
    if is_adult(who):
        return {"who": "an adult"}
    return {"who": A_CHILD if who.label == CHILD else NOT_KNOWN}


def also_there(others: Iterable[Speaker]) -> Mapping[str, object]:
    """And of the others, if the interface has said that there are any."""
    told = [dict(as_told(x)) for x in others]
    return {"also_there": told} if told else {}


def _how_sure(who: Speaker) -> str:
    if who.sure >= SURE:
        return "sure"
    return "fairly sure" if who.sure >= FAIRLY else "only a guess"


type Spoke = tuple[Speaker, Collection[Speaker]]  # whoever did, and who else was there


def all_one(
    before: Collection[Spoke], who: Speaker, there: Collection[Speaker]
) -> bool:
    """Is it at least fairly sure that whoever speaks now has said all of it so far, and
    that nobody else is there? Yes too if there has never been a name for anybody, as
    when he's typed to: nobody can tell then, so there's nothing to say about it."""
    speakers = [who, *(said for said, _ in before)]
    others = [x for _, by in (*before, (who, there)) for x in by]
    if not before or not any(map(name, [*speakers, *others])):
        return True
    names = {name(x) if x.sure >= FAIRLY else None for x in speakers}
    return not there and len(names) == 1 and None not in names


def surely_alone(who: Speaker, there: Collection[Speaker]) -> str | None:
    """Their name, if the program is sure of it and has noticed nobody else, however
    vaguely. What the adults were told to look at is only for somebody like that."""
    return name(who) if who.sure >= SURE and not there else None


def were_there(labels: Iterable[Speaker]) -> set[str]:
    """Those of them who were there for certain enough to be told again what they
    heard. A wrong name here would let a secret out, so a guess doesn't count."""
    named = {name(x) for x in labels if x.sure >= FAIRLY}
    return {x for x in named if x is not None}


def was_said(name: str, words: Collection[str]) -> bool:
    """Did anybody say this name? Whoever takes the notes may say that somebody was
    there only because somebody said so, and this is what the program can check."""
    its = re.compile(rf"(?<!\w){re.escape(name.casefold())}(?!\w)")
    return any(its.search(x.casefold()) for x in words)
