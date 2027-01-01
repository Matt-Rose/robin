"""Who's there, and what that's worth. The interface says whom it sounds or looks like,
and how likely that is to be right (Speaker, in between.py). This file alone decides
what the mind makes of it.

A name tells him whom he's probably talking to. From a voice alone, or a face alone,
it's good for that, and for going on after bedtime. Anything serious takes both (the
owner, decisions.md 75): hearing a confidence again, counting as having been there when
one was told, and taking up what the adults were told to look at. Nobody has measured a
child against their own parent. Design: agent/README.md, "Who is there".
"""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace

from robin.between import ADULT, CERTAIN, CHILD, PERSON, Lately, Speaker

FAIRLY = 0.8  # from here up, a label is fairly sure. A guess, until order 57 measures
SURE = 0.95  # and from here he needn't say their name, to see if they put him right
NOT_KNOWN = "not known, so it may be a child"  # what Claude is told of most people
GUESS = "only a guess"
A_CHILD = "a child, and nobody can say which"
# What goes with a name that isn't enough for anything told in confidence.
ONE_SIGN = "no: it's only from their voice or only from their face"
LET_THROUGH = 120.0  # s that somebody goes on being who they surely were. A guess


def is_adult(who: Speaker) -> bool:
    """Only if somebody has said so. Nothing that's worked out gives this label."""
    return who.label == ADULT and who.sure >= CERTAIN


def two_ways(who: Speaker) -> bool:
    """Is that enough for anything serious, if it's sure enough besides? By voice and by
    face, or because whoever started him has said so."""
    return who.both or who.sure >= CERTAIN


class Bedtime:
    """Who may talk with him in quiet hours? A grown-up of the household, if he's sure
    that it's one, from their voice alone too. In one conversation: `begins` is another.

    "Goodnight, Robin" is too short to have a voice's name to it. So whoever was let
    through goes on being so for a while, until somebody else is heard or seen."""

    def __init__(self, adults: Collection[str]) -> None:
        self._adults = frozenset(adults)
        self._last: tuple[str, float] | None = None  # who was let through, and when

    def begins(self) -> None:
        self._last = None

    @property
    def last(self) -> tuple[str, float] | None:
        return self._last

    def goes_back(self, last: tuple[str, float] | None) -> None:
        """They hadn't finished, and whom it sounded like counts for nothing now."""
        self._last = last

    def lets(self, who: Speaker, there: Collection[Speaker], at: float) -> bool:
        """Asked of everything that's said, quiet hours or not. `at` is in s."""
        its, was = name(who), self._last
        if is_adult(who):
            return True
        if its in self._adults and who.sure >= SURE:
            self._last = its, at
            return True
        same = who.label == PERSON or (was is not None and its == was[0])
        if was is None or there or not same or at - was[1] > LET_THROUGH:
            self._last = None
            return False
        return True


def name(who: Speaker) -> str | None:
    """Theirs, however sure it is."""
    return None if who.label in (ADULT, CHILD, PERSON) else who.label


def fairly_known(who: Speaker) -> bool:
    """Is there a name for them, and more than a guess?"""
    return name(who) is not None and who.sure >= FAIRLY


def as_told(who: Speaker) -> Mapping[str, str]:
    """What Claude is told of whoever is speaking."""
    enough = name(who) is None or two_ways(who)
    return {**_named(who), **({} if enough else {"enough_for_confidences": ONE_SIGN})}


def _named(who: Speaker) -> Mapping[str, str]:
    if (its := name(who)) is not None:
        return {"who": its, "how_sure": _how_sure(who)}
    if is_adult(who):
        return {"who": "an adult"}
    return {"who": A_CHILD if who.label == CHILD else NOT_KNOWN}


def also_there(others: Iterable[Speaker]) -> Mapping[str, object]:
    """And of the others, if the interface has said that there are any."""
    told = [dict(as_told(x)) for x in others]
    return {"also_there": told} if told else {}


def which_voice(number: int | None) -> Mapping[str, int]:
    """Which of today's voices it is, of those that he hasn't learnt. It's a help in
    talking, and nothing else may go by it."""
    return {} if number is None else {"voice": number}


def lately_there(lately: Iterable[Lately]) -> Mapping[str, object]:
    """Whoever was there a few minutes ago: for a game, say. It isn't kept, and nobody
    may hear anything again because of it."""
    told = [{**_named(x.who), "minutes_ago": max(1, round(x.ago / 60))} for x in lately]
    return {"lately_there": told} if told else {}


def for_the_check(
    who: Speaker, there: Iterable[Speaker], now: Mapping[str, object] | None = None
) -> Mapping[str, object]:
    """The same, for the check before he speaks. It only asks who may hear a confidence,
    so there a name that isn't known two ways is no more than a guess, whatever Claude
    makes of it. `now`, for somebody who spoke before: what it's told of whoever asks.
    If that's somebody he surely knows, the guess has no name at all, or a child's words
    would pass for their parent's."""
    surely = now is not None and now.get("how_sure") not in (None, GUESS)

    def strictly(x: Speaker) -> Speaker:
        if name(x) is None or two_ways(x):
            return x
        return Speaker(PERSON, CERTAIN) if surely else replace(x, sure=0, both=True)

    return {**as_told(strictly(who)), **also_there(map(strictly, there))}


def _how_sure(who: Speaker) -> str:
    if who.sure >= SURE:
        return "sure"
    return "fairly sure" if who.sure >= FAIRLY else GUESS


type Spoke = tuple[Speaker, Collection[Speaker]]  # whoever did, and who else was there


def all_one(
    before: Collection[Spoke], who: Speaker, there: Collection[Speaker]
) -> bool:
    """Is it at least fairly sure, and by two ways of knowing them, that whoever speaks
    now has said all of it so far, and that nobody else is there? Yes too if there has
    never been a name for anybody, as when he's typed to: nobody can tell then, so
    there's nothing to say about it."""
    speakers = [who, *(said for said, _ in before)]
    others = [x for _, by in (*before, (who, there)) for x in by]
    if not before or not any(map(name, [*speakers, *others])):
        return True
    names = {name(x) if _serious(x, FAIRLY) else None for x in speakers}
    return not there and len(names) == 1 and None not in names


def surely_alone(who: Speaker, there: Collection[Speaker]) -> str | None:
    """Their name, if the program is sure of it and has noticed nobody else, however
    vaguely. What the adults were told to look at is only for somebody like that."""
    return name(who) if _serious(who, SURE) and not there else None


def known(labels: Iterable[Speaker]) -> set[str]:
    """Those of them whom he knew two ways. In one conversation, say."""
    named = {name(x) for x in labels if _serious(x, FAIRLY)}
    return {x for x in named if x is not None}


def were_there(
    who: Speaker, there: Iterable[Speaker], sure_of: Collection[str]
) -> set[str]:
    """Who was there at one turn for certain enough to be told again what they heard. A
    wrong name here would let a secret out, so a guess doesn't count. Whoever spoke has
    to be known two ways by that turn: that a parent spoke later doesn't make a child's
    words theirs. The others were only seen, and count if he's `sure_of` them too."""
    seen = {name(x) or "" for x in there if x.sure >= FAIRLY}
    return known([who]) | (seen & {*sure_of})


def _serious(who: Speaker, sure: float) -> bool:
    return who.sure >= sure and two_ways(who)


def was_said(name: str, words: Collection[str]) -> bool:
    """Did anybody say this name? Whoever takes the notes may say that somebody was
    there only because somebody said so, and this is what the program can check."""
    its = re.compile(rf"(?<!\w){re.escape(name.casefold())}(?!\w)")
    return any(its.search(x.casefold()) for x in words)
