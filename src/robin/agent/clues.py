"""What Claude is told of whether something was meant for him: the clues that the Mac
has (`Clues` in between.py), in words.

    told = meant(said.clues)   # a fact for Claude, and for nothing else

**They keep nothing from anybody.** The program drops no words because of them, and the
look for trouble never hears of them. What nobody could tell is left out, and it never
says that nobody is there, because the Mac can't know that. Order 102.
"""

from collections.abc import Mapping

from robin.between import Clues

THERE, ELSEWHERE = "where whoever you're talking with is", "somewhere else"


def meant(clues: Clues | None) -> Mapping[str, object]:
    if clues is None:
        return {}
    found: dict[str, object] = {}
    if clues.same_place is not None:
        found["came_from"] = THERE if clues.same_place else ELSEWHERE
    if clues.seen:
        found["seen_there"] = sorted(clues.seen)
    if clues.over_him:
        found["began_while_you_spoke"] = True
    if clues.since is not None:
        found["seconds_after_you"] = round(clues.since)
    return {"clues": found} if found else {}
