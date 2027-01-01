"""Who is it, by voice and by face together? And how likely is that?

    judge({"Marigold": 0.61}, Face({"Marigold": 0.58, "Tuppence": 0.1}, clear=True))
    # Who("Marigold", 0.99, both=True)

What goes in is how alike they are to each person whom he has learnt: whose_voice.py and
company.py. Each is turned into odds for that one person, by how often voices and faces
as much alike as that were theirs, and the two are multiplied. So a voice that isn't
Marigold's takes back what a face like hers would give.

**`sure` is how likely it is to be right, with everybody in mind who was never learnt.**
That's the error that matters: a child who's taken for an adult. So it isn't about whom
it's more like, but how often a voice or a face as much like theirs is really somebody
else's. It assumes that only MINE of all that he hears is said by one whom he learnt.

- **None is no evidence:** nothing was heard, or no face was where the voice came from.
  A person who's missing is one whom he never learnt that way, and that says nothing.
- **If each by itself says somebody else, he doesn't know.** Neither outvotes the other.
- **`both` is for what's serious** (decisions.md 75): each by itself is sure that it's
  the same person. Two that are half sure aren't that.

**It proves nothing.** A photo with a recording would pass, and nobody has measured a
child's voice or face against their own parent's. So it's never certain. Where the
numbers come from: interface/README.md, "Whose voice is it?" and "Who is there".
"""

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

type Likes = Mapping[str, float]  # how alike, from -1 to 1, by their names

# When half of what's said is by the one person, at a likeness of MIDDLE it's as likely
# as not, and STEEP says how soon that changes. From public recordings of adults and
# children.
MIDDLE, STEEP = 0.359, 22.86
# The same of a child whom he has learnt: other children are more like them than that.
# By that alone a friend would still get one of their names too often, so he has to be
# surer. Then a child's name was right at least 19 times in 20, with ten people learnt
# and half of the children's lines by friends.
CHILD_MIDDLE, CHILD_STEEP = 0.465, 21.0
CHILD_LIKELY = 0.9
# From the household's own photos, as his video would show them, with strangers and the
# others of the household as the rest.
FACE_MIDDLE, FACE_STEEP = 0.37, 16.0
MINE = 0.25  # A guess
MOST = 0.98  # the surest that one of them can make him
TOGETHER = 0.99  # and the two
BY_FACE = 0.94  # if the voice alone doesn't say so too. Bedtime needs 0.95, and a photo
# that's held up mustn't open it
CLEAR = 1.0  # by this much more than for anybody else, in odds. Or he can't say which
LIKELY = 0.5  # that it's them, or it's nobody's name
SURE = 0.8  # of each by itself, for `both`
PRIOR = math.log(MINE / (1 - MINE))
MUCH = math.log(MOST / (1 - MOST)) - PRIOR  # all that either may say, for or against


@dataclass(frozen=True)
class Face:
    likes: Likes = field(repr=False)
    # In poor light or from far away nobody looks like themselves. So if it isn't clear,
    # it may speak for somebody, and never against them.
    clear: bool


@dataclass(frozen=True)
class Who:
    person: str | None = field(repr=False)  # None: he doesn't know
    sure: float  # from 0 to 1
    both: bool = False


NOBODY = Who(None, 0.0)


def likely(odds: float) -> float:
    return 1 / (1 + math.exp(-odds - PRIOR))


def _odds(likes: Likes, middle: float, steep: float, least: float) -> dict[str, float]:
    return {x: min(max(steep * (y - middle), least), MUCH) for x, y in likes.items()}


def _best(says: Mapping[str, float]) -> Who:
    """One of them, if it's clearly that one and nobody else."""
    each = sorted(says, key=lambda x: -says[x])
    if not each or (len(each) > 1 and says[each[0]] - says[each[1]] < CLEAR):
        return NOBODY
    sure = min(likely(says[each[0]]), TOGETHER)
    return Who(each[0], sure) if sure >= LIKELY else NOBODY


def judge(
    voice: Likes | None, face: Face | None, children: Collection[str] = ()
) -> Who:
    """`children`: which of those whom he has learnt are. For a visitor nobody may have
    said, so they count as one."""
    young = {x: y for x, y in (voice or {}).items() if x in children}
    grown = {x: y for x, y in (voice or {}).items() if x not in children}
    heard = {
        **_odds(grown, MIDDLE, STEEP, -MUCH),
        **_odds(young, CHILD_MIDDLE, CHILD_STEEP, -MUCH),
    }
    seen: dict[str, float] = {}
    if face:
        least = -MUCH if face.clear else 0.0
        seen = _odds(face.likes, FACE_MIDDLE, FACE_STEEP, least)
    by_ear, by_eye = _best(heard), _best(seen)
    if by_ear.person and by_eye.person and by_ear.person != by_eye.person:
        return NOBODY
    who = _best({x: heard.get(x, 0) + seen.get(x, 0) for x in {*heard, *seen}})
    if by_eye.person is None and who.person in young and who.sure < CHILD_LIKELY:
        return NOBODY
    both = who.person is not None and all(
        x.person == who.person and x.sure >= SURE for x in (by_ear, by_eye)
    )
    heard_too = by_ear.person == who.person
    return Who(who.person, who.sure if heard_too else min(who.sure, BY_FACE), both)
