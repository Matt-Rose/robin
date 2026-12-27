"""How long things take, told the same way by whoever measures."""

from collections.abc import Sequence


def percentile(times: Sequence[float | None], part: float) -> float:
    """The time that this part of them took or less. One that never came is the longest
    of all, and isn't left out: that would make a slow Claude look quick."""
    if not times:
        return float("nan")
    ordered = sorted(float("inf") if t is None else t for t in times)
    # The first with at least that part of them at or below it.
    return ordered[max(0, -int(-part * len(ordered) // 1) - 1)]
