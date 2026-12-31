"""His updates, his faults and his battery: what the interface keeps beside his
record."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from robin.body.battery_log import BatteryLog
from robin.body.faults import Faults
from robin.body.versions import Versions


@dataclass
class Kept:
    """A list of versions that can't be read is left as
    it is, and no update is answered: an empty one would let in again what stopped him.
    Of the others only a history is lost."""

    versions: Versions | None
    faults: Faults
    battery: BatteryLog
    lost: list[tuple[str, str]]  # what couldn't be read: its name, and a message


def open_kept(folder: Path, now: Callable[[], datetime]) -> Kept:
    def clock() -> float:
        return now().timestamp()

    lost: list[tuple[str, str]] = []

    def again[T](file: str, make: Callable[[Path], T], what: str) -> T:
        path = folder / file
        try:
            return make(path)
        except Exception:  # whatever is in it, it's no use
            stamp = f"{now():%Y-%m-%d-%H%M%S}"
            path.replace(path.with_name(f"{file}.unreadable-{stamp}"))
            lost.append((f"{file} unreadable {stamp}", what))
            return make(path)

    try:
        versions = Versions(folder / "versions.json", clock)
    except Exception:
        versions = None
        lost.append(
            (
                f"versions.json unreadable {now():%Y-%m-%d}",
                "Robin's list of updates can't be read, so none are installed until "
                "somebody has looked at versions.json beside his record.",
            )
        )
    return Kept(
        versions,
        again(
            "faults.json",
            lambda p: Faults(p, clock),
            "Robin's list of past faults couldn't be read, so he has begun a new one. "
            "What's wrong with him now is still known.",
        ),
        again(
            "battery.json",
            BatteryLog,
            "Robin's notes about his battery couldn't be read. He has to be charged "
            "before he knows how much is left.",
        ),
        lost,
    )
