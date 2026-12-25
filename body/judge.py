"""Is the wake word good enough? Counts how often it hears his name, and wakes wrongly.

    pixi run judge-wake FOLDER --model hello_robin.onnx

FOLDER is private, and never in this repository. In it, as WAV files of 16 bits at 16 or
48 kHz, recorded with the real microphones:

    adults/     one "Hello Robin" in each, from 3 m away
    children/   likewise
    ordinary/   ordinary days, in files of any length, without his name

It prints totals only: no name of a file, and nothing about any one recording.
The rule was fixed before anything was measured: body/README.md, "Hearing".
"""

import argparse
import sys
import wave
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import numpy as np

from robin.body.sound import Thinner
from robin.body.wake import LiveKit, Spotter
from robin.body.wire import PIECE, RATE

ROOT = Path(__file__).resolve().parent.parent
HEARD = 0.9  # of the times that they say it, adults and children each
WRONG = 1.0  # a day, at most
DAYS = 3.0  # of ordinary sound, at least
ENOUGH = 20  # recordings of each. Fewer say too little
LEVELS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98)  # how sure the program must be
APART = 1.0  # s. Two hits closer than this are one waking


class Unusable(Exception):
    pass


def pieces(path: Path) -> Iterator[bytes]:
    """The left channel, as the ears get it, and then a second of silence."""
    try:
        with wave.open(str(path)) as w:
            rate, channels = w.getframerate(), w.getnchannels()
            if w.getsampwidth() != 2 or rate % RATE:
                raise Unusable
            thinner, size = Thinner(rate), round(rate * PIECE)
            while len(data := w.readframes(size)) == 2 * channels * size:
                yield thinner.thin(np.frombuffer(data, "<i2")[::channels])
    except wave.Error, EOFError:
        raise Unusable from None
    for _ in range(round(1 / PIECE)):
        yield bytes(round(RATE * PIECE) * 2)


@dataclass
class Listened:
    seconds: float = 0
    best: float = 0
    hits: dict[float, int] = field(default_factory=lambda: dict.fromkeys(LEVELS, 0))


def listen(path: Path, spotter: Spotter) -> Listened:
    """How sure the program ever was, and how often it would have woken him."""
    found = Listened()
    last = dict.fromkeys(LEVELS, -APART)
    spotter.reset()
    for data in pieces(path):
        score = spotter.feed(data)
        found.best = max(found.best, score)
        for level in LEVELS:
            if score >= level:
                found.hits[level] += found.seconds - last[level] >= APART
                last[level] = found.seconds
        found.seconds += PIECE
    return found


def _with(model: Path, path: Path) -> Listened:
    return listen(path, LiveKit(model))


def judge(
    adults: list[Listened], children: list[Listened], ordinary: list[Listened]
) -> tuple[list[str], bool]:
    """The report, and whether it's accepted."""
    days = sum(x.seconds for x in ordinary) / 86400
    out = [f"{len(adults)} adults' and {len(children)} children's, {days:.2f} days"]
    out.append("sure   adults  children  wakes wrongly, a day")
    good: list[float] = []
    for level in LEVELS:
        a, c = (
            sum(x.best >= level for x in them) / len(them) if them else 0
            for them in (adults, children)
        )
        wrong = sum(x.hits[level] for x in ordinary)
        daily = wrong / days if days else float("inf")
        out.append(f"{level:.2f}   {a:6.0%}  {c:8.0%}  {daily:.1f}")
        if a >= HEARD and c >= HEARD and daily <= WRONG:
            good.append(level)
    enough = min(len(adults), len(children)) >= ENOUGH and days >= DAYS
    if not enough:
        out.append(f"Too little to judge by: {ENOUGH} of each, and {DAYS:.0f} days.")
    elif good:
        out.append(f"ACCEPTED, if it must be {good[0]:.2f} sure.")
    else:
        out.append("NOT ACCEPTED at any of these.")
    return out, enough and bool(good)


def main(
    argv: list[str] | None = None,
    one: Callable[[Path, Path], Listened] = _with,
) -> int:
    p = argparse.ArgumentParser(description="Judge the wake word.")
    p.add_argument("folder", type=Path)
    p.add_argument("--model", type=Path, required=True)
    a = p.parse_args(argv)
    if a.folder.resolve().is_relative_to(ROOT):
        p.error("recordings never go in this repository")
    if not a.model.is_file():
        p.error("there's no such model")
    kinds = [sorted((a.folder / k).glob("*.wav")) for k in KINDS]
    if not any(kinds):
        p.error(f"there's nothing in it, in {', '.join(KINDS)}")
    try:
        with ProcessPoolExecutor(4) as pool:
            work = partial(one, a.model)
            adults, children, ordinary = (list(pool.map(work, k)) for k in kinds)
    except Unusable:
        p.error("one of them isn't a WAV file of 16 bits at 16 or 48 kHz")
    lines, good = judge(adults, children, ordinary)
    print("\n".join(lines))
    return 0 if good else 1


KINDS = ("adults", "children", "ordinary")

if __name__ == "__main__":
    sys.exit(main())
