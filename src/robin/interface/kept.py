"""His updates, his faults and his battery: what the interface keeps beside his
record."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Lock

from robin.body.battery_log import BatteryLog
from robin.body.faults import Faults
from robin.body.versions import Versions
from robin.body.whole import Write, write_whole


class Writer:
    """Saves files in a thread of its own, one after another, so that a slow disk never
    holds up his legs or his connection. If a file is still waiting, only its newest
    text counts."""

    def __init__(self, write: Write = write_whole) -> None:
        self._write, self._pool = write, ThreadPoolExecutor(1)
        self._lock, self._waiting = Lock(), dict[Path, str]()
        self._failed: Exception | None = None

    def __call__(self, file: Path, text: str) -> None:
        """If one couldn't be saved, whoever wants to save the next hears of it."""
        self._say()
        with self._lock:
            waits = file in self._waiting
            self._waiting[file] = text
        if not waits:
            self._pool.submit(self._save, file)

    def _save(self, file: Path) -> None:
        with self._lock:
            text = self._waiting.pop(file)
        try:
            self._write(file, text)
        except Exception as e:
            self._failed = e

    def _say(self) -> None:
        failed, self._failed = self._failed, None
        if failed:
            raise failed

    def close(self) -> None:
        """Waits until all of it is on the disk."""
        self._pool.submit(lambda: None).result()
        self._say()


@dataclass
class Kept:
    """A list of versions that can't be read is left as
    it is, and no update is answered: an empty one would let in again what stopped him.
    Of the others only a history is lost."""

    versions: Versions | None
    faults: Faults
    battery: BatteryLog
    lost: list[tuple[str, str]]  # what couldn't be read: its name, and a message
    writer: Writer  # the list of versions does without: it's saved before it answers


def open_kept(
    folder: Path, now: Callable[[], datetime], write: Write = write_whole
) -> Kept:
    def clock() -> float:
        return now().timestamp()

    lost: list[tuple[str, str]] = []
    writer = Writer(write)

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
            lambda p: Faults(p, clock, writer),
            "Robin's list of past faults couldn't be read, so he has begun a new one. "
            "What's wrong with him now is still known.",
        ),
        again(
            "battery.json",
            lambda p: BatteryLog(p, writer),
            "Robin's notes about his battery couldn't be read. He has to be charged "
            "before he knows how much is left.",
        ),
        lost,
        writer,
    )
