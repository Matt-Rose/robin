"""Is his hearing good enough? agent/README.md, "Hearing".

    pixi run agent-hear FOLDER                 # with the names in the private folder
    pixi run agent-hear FOLDER --stand-in      # with the invented ones
    pixi run agent-hear FOLDER --ask           # you say which of the rest mean the same
    pixi run agent-hear FOLDER --some 40 --live   # as slowly as they were said

FOLDER is never in this repository. In it, as WAV files of 16 bits at 16 or 48 kHz:

    adults/ children/   one sentence in each, with 0.3 s of the room before it
    nothing/            music, noise and quiet, where nobody speaks
    said.toml           what was said, a [[sentences]] table for each: `file`, such as
                        "adults/12.wav", and `said`
    ruled.jsonl         made by --ask: what a person said about each that differs

A sentence keeps its meaning if its words are the same but for spelling, or if a person
has said so. Until somebody has, one that differs counts as lost. It's a pass only if
everything was tried: --some never is. It prints totals only.
--show and --ask show words, on this screen and nowhere else.
"""

import argparse
import json
import random
import re
import sys
import time
import tomllib
import wave
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from robin.agent.hearing import MODELS, Hearing, Models, Samples, Utterance
from robin.agent.private import Refused, load
from robin.agent.prompts import STAND_IN
from robin.body.wire import PIECE, RATE, Sound
from robin.shared.config import BadConfig, load_config
from robin.shared.places import ROOT
from robin.shared.times import percentile

KINDS = ("adults", "children")
# The bar, fixed on 25 Dec 2026, before anything was measured. Work order 38
KEPT = 0.9  # of the sentences keep their meaning, adults' and children's each
CUTS = 0.1  # at most, are cut in on: of those with a pause made in them, or else of all
SLOW = 0.6  # s from the end of a sentence to its text, 19 times in 20
ENOUGH = 50  # sentences of each kind. Fewer say too little
NOTHING = 600  # s with nobody speaking. Less says too little
TAIL = 2.0  # s of quiet after each recording. Longer than he ever waits
SIZE = round(PIECE * RATE)


class Bad(Exception):
    """It can't be used. Its text is for whoever started the program."""


# ---- recordings ----


@dataclass(frozen=True)
class Recording:
    file: str
    said: str
    pause: float | None = None  # s, somewhere in the middle, if it was made with one
    ends: float | None = None  # s from the start, if that's known exactly


def outside(folder: Path) -> None:
    if folder.resolve().is_relative_to(ROOT):
        raise Bad("recordings never go in this repository")


def read(path: Path) -> Samples:
    """The left channel, at RATE."""
    try:
        with wave.open(str(path)) as w:
            rate, channels = w.getframerate(), w.getnchannels()
            if w.getsampwidth() != 2 or rate not in (RATE, 3 * RATE):
                raise Bad(f"{path.name} isn't 16 bits at 16 or 48 kHz")
            data = w.readframes(w.getnframes())
    except wave.Error, EOFError, OSError:
        raise Bad(f"{path.name} isn't a WAV file that can be read") from None
    x = (np.frombuffer(data, "<i2")[::channels] / 32768).astype(np.float32)
    if rate == RATE:
        return x
    n = np.arange(-48, 49)  # keep what's below 7.5 kHz, and then every third
    keep = np.sinc(n * 7500 * 2 / rate) * np.hamming(len(n))
    return np.convolve(x, keep / keep.sum(), "same")[::3].astype(np.float32)


def _levels(sound: Samples) -> Samples:
    n = len(sound) // (RATE // 100)
    return np.abs(sound[: n * (RATE // 100)]).reshape(n, -1).max(axis=1)


def voiced(sound: Samples) -> Any:
    """Each 10 ms of a made-up voice: is it saying anything? There's no room in it."""
    return _levels(sound) > 0.0015


def ends(sound: Samples) -> float:
    """When the last sound louder than the room itself ended, in s."""
    levels = _levels(sound)
    room = float(np.median(levels[:30]))
    loud = np.flatnonzero(levels > max(3 * room, 0.0015))
    if not len(loud):
        raise Bad("there's nothing but the room in one of them")
    return float(loud[-1] + 1) / 100


def write_list(folder: Path, made: Sequence[Recording], made_up: bool) -> None:
    out = [f"made_up = {json.dumps(made_up)}"]
    for r in made:
        out.append(f"\n[[sentences]]\nfile = {json.dumps(r.file)}")
        out.append(f"said = {json.dumps(r.said, ensure_ascii=False)}")
        out += [f"pause = {r.pause}"] if r.pause is not None else []
        out += [f"ends = {r.ends}"] if r.ends is not None else []
    (folder / "said.toml").write_text("\n".join(out) + "\n", encoding="utf-8")


def read_list(folder: Path) -> tuple[list[Recording], bool]:
    """And whether they're made up."""
    try:
        data = tomllib.loads((folder / "said.toml").read_text(encoding="utf-8"))
        made_up = data.pop("made_up", False)
        found = [Recording(**x) for x in data.pop("sentences", [])]
    except OSError, UnicodeError, tomllib.TOMLDecodeError, TypeError:
        raise Bad("its said.toml is missing or wrong") from None
    for r in found:
        kind, _, name = r.file.partition("/")
        if kind not in KINDS or not name or "/" in name or not r.said.strip():
            raise Bad(f"its said.toml is wrong about {r.file}")
        if not (folder / r.file).is_file():
            raise Bad(f"{r.file} is in its said.toml, but not there")
    listed = {r.file for r in found}
    for kind in KINDS:
        for path in sorted((folder / kind).glob("*.wav")):
            if f"{kind}/{path.name}" not in listed:
                raise Bad(f"{kind}/{path.name} isn't in its said.toml")
    if data or type(made_up) is not bool:
        raise Bad("its said.toml has something in it that isn't known")
    return found, made_up


# ---- is it the same? ----

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
# The same word, for somebody who's listening. Parakeet spells as Americans do.
SPELT = {
    "favourite": "favorite", "colour": "color", "neighbour": "neighbor",
    "grey": "gray", "practise": "practice", "metre": "meter", "centre": "center",
    "realise": "realize", "ok": "okay", "goodnight": "good night", "mum": "mom",
}  # fmt: skip


# Said slowly or quickly, they're the same words.
SHORT = {
    "can't": "can not", "won't": "will not", "n't": " not", "'re": " are",
    "'m": " am", "'ve": " have", "'ll": " will",
}  # fmt: skip


def number(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10 - 2] + (f" {ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        rest = f" and {number(n % 100)}" if n % 100 else ""
        return f"{ONES[n // 100]} hundred{rest}"
    return str(n)


def plain(words: str) -> list[str]:
    """Only what's heard: no punctuation, no "um", numbers as words, one spelling."""
    words = words.lower().replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")
    for short, long in SHORT.items():
        words = re.sub(rf"{short}(?!\w)", long, words)
    words = re.sub(r"\d+", lambda m: f" {number(int(m[0]))} ", words)
    found = re.findall(r"[^\W_]+(?:'[^\W_]+)*", words)
    found = [x for x in found if x not in ("um", "uh", "er", "erm", "ah")]
    return " ".join(SPELT.get(x, x) for x in found).split()


def same(a: str, b: str) -> bool:
    """Do they sound the same? A flowerpot is a flower pot."""
    return "".join(plain(a)) == "".join(plain(b))


# ---- listening ----


@dataclass(frozen=True)
class Heard:
    recording: Recording
    words: str
    cut: bool  # it came in two, so he'd have answered half of it
    early: bool  # half of it was given out, and taken back when the rest came
    delay: float  # s from the end of the sentence to the last of its words


def pieces(sound: Samples) -> Iterator[Sound]:
    data = (sound.clip(-1, 1) * 32767).astype("<i2")
    for i in range(0, len(data) - SIZE + 1, SIZE):
        yield Sound(data[i : i + SIZE].tobytes(), i / RATE)


def listen(
    hearing: Hearing, sound: Samples, live: bool = False
) -> list[tuple[Utterance, float]]:
    """What he heard, and when he had it, in s from the start of the sound. TAIL comes
    after it, so that he can tell that it's over.

    Unless it's `live`, the sound comes as fast as he can take it. The clock is then
    what it would have shown: no piece is taken before it was said, or before he had
    finished with the one before."""
    hearing.forget()
    found: list[tuple[Utterance, float]] = []
    began, now = time.perf_counter(), 0.0
    quiet = np.zeros(round(TAIL * RATE), np.float32)
    for piece in pieces(np.concatenate([sound, quiet])):
        said_by = piece.taken + PIECE
        if live:
            time.sleep(max(0, began + said_by - time.perf_counter()))
        now, started = max(now, said_by), time.perf_counter()
        said = hearing.hear(piece)
        after = time.perf_counter()
        now = after - began if live else now + after - started
        found += [(x, now) for x in said]
    return found


def one(hearing: Hearing, folder: Path, r: Recording, live: bool = False) -> Heard:
    sound = read(folder / r.file)
    end = ends(sound) if r.ends is None else r.ends
    said = listen(hearing, sound, live)
    whole: list[str] = []
    for x, _ in said:
        whole = [*(whole[:-1] if x.again else whole), x.words]
    return Heard(
        r,
        " ".join(whole),
        len(whole) > 1,
        any(when < end for _, when in said),
        said[-1][1] - end if said else float("inf"),
    )


# ---- what it comes to ----


@dataclass
class Rulings:
    """What a person has said about sentences that came out differently."""

    path: Path

    def __post_init__(self) -> None:
        self._kept: dict[tuple[str, str], bool] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                x = json.loads(line)
                self._kept[x["said"], x["heard"]] = x["kept"]

    def of(self, h: Heard) -> bool | None:
        if same(h.words, h.recording.said):
            return True
        return self._kept.get((h.recording.said, h.words))

    def rule(self, h: Heard, kept: bool) -> None:
        self._kept[h.recording.said, h.words] = kept
        line = {"said": h.recording.said, "heard": h.words, "kept": kept}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")


def _count(name: str, words: str) -> int:
    whole = f" {' '.join(plain(words))} "
    return whole.count(f" {' '.join(plain(name))} ")


def _of(some: int, every: int) -> str:
    return f"{some} of {every}" + (f" ({some / every:.1%})" if every else "")


def report(
    heard: Sequence[Heard],
    nothing: tuple[float, int],  # s of it, and how often he heard words in it
    names: Sequence[str],
    rulings: Rulings,
    made_up: bool,
    some: bool = False,  # of the sentences only, by lot
) -> tuple[list[str], bool]:
    """And whether it's a pass: all of it was tried, and all of it is good enough."""
    out: list[str] = []
    good = True
    untried = ["the rest of the sentences"] if some else []
    for kind in KINDS:
        these = [h for h in heard if h.recording.file.startswith(f"{kind}/")]
        # No voice that can be made up is a child's.
        if len(these) < ENOUGH and not (made_up and kind == "children"):
            untried.append(f"{ENOUGH} sentences in {kind}/")
        if not these:
            continue
        ruled = [rulings.of(h) for h in these]
        kept = sum(x is True for x in ruled)
        good &= kept >= KEPT * len(these)
        out.append(f"{kind}: {len(these)} sentences")
        out.append(f"  kept their meaning: {_of(kept, len(these))}")
        if unsure := sum(x is None for x in ruled):
            out.append(f"  of the others, nobody has ruled on {unsure}: --ask")
    if heard:
        said = right = wrong = 0
        for name in names:
            for h in heard:
                a, b = _count(name, h.recording.said), _count(name, h.words)
                said, right, wrong = said + a, right + min(a, b), wrong + max(0, b - a)
        out.append(f"names right: {_of(right, said)}, and {wrong} that nobody said")
        paused = [h for h in heard if h.recording.pause is not None]
        # Nobody notes the pauses in real speech, so then it's all of them.
        judged = paused or heard
        cuts = sum(h.cut for h in judged)
        good &= cuts <= CUTS * len(judged)
        out.append(f"cut in on: {_of(sum(h.cut for h in heard), len(heard))}")
        if paused:
            out.append(f"  with a pause made in the middle: {_of(cuts, len(paused))}")
        early = sum(h.early for h in judged)
        out.append(f"  begun too soon, and taken back: {_of(early, len(judged))}")
        delays = [h.delay for h in heard if not h.cut]
        slow = percentile(delays, 0.95)
        good &= slow <= SLOW
        out.append(
            f"from the end of a sentence to its text: half within "
            f"{percentile(delays, 0.5):.2f} s, 19 in 20 within {slow:.2f} s"
        )
    seconds, words = nothing
    if seconds:
        good &= not words
        out.append(f"with nobody speaking: {seconds / 60:.1f} minutes, {words} heard")
    if seconds < NOTHING:
        untried.append(f"{NOTHING // 60} minutes of nothing/")
    if made_up:
        out.append("Made-up speech: it shows that he can hear, not that it's enough.")
    if untried:
        out.append(f"Not tried: {', '.join(untried)}. So it isn't a pass.")
    limits = "within the limits."
    if not good:
        out.append(f"NOT {limits}")
    elif not untried:
        out.append(f"All of it is {limits}")
    elif heard or seconds:
        out.append(f"What was tried is {limits}")
    return out, good and not untried


def people(stand_in: bool) -> Any:
    try:
        return load(STAND_IN if stand_in else load_config().folder).people
    except BadConfig as e:
        raise Bad(f"{e}. Or use --stand-in") from None
    except Refused:
        raise Bad("the private folder has mistakes in it: agent-folder") from None


def _models(names: Sequence[str]) -> Models:
    from robin.agent.hearing_models import load as load_models  # it takes a while

    if not (MODELS.expanduser() / "encoder.int8.onnx").exists():
        raise Bad("the models aren't here yet: pixi run agent-fetch")
    return load_models(names)


def main(
    argv: list[str] | None = None,
    models: Callable[[Sequence[str]], Models] = _models,
    ask: Callable[[str], str] = input,
) -> int:
    p = argparse.ArgumentParser(description="Judges his hearing.")
    p.add_argument("folder", type=Path)
    p.add_argument("--stand-in", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--some", type=int, help="only this many sentences, by lot")
    p.add_argument("--show", action="store_true", help="those that differ, in words")
    p.add_argument("--ask", action="store_true", help="and ask about each")
    a = p.parse_args(argv)
    folder: Path = a.folder.expanduser()
    try:
        outside(folder)
        recordings, made_up = read_list(folder)
        if a.some is not None:
            some = min(a.some, len(recordings))
            recordings = random.Random(38).sample(recordings, some)
        everybody = people(a.stand_in)
        names = [x.name for x in everybody]
        hearing = Hearing(models(names), everybody)
        heard = [one(hearing, folder, r, a.live) for r in recordings]
        rulings = Rulings(folder / "ruled.jsonl")
        for h in heard:
            if (a.show or a.ask) and rulings.of(h) is None:
                print(f"said:  {h.recording.said}\nheard: {h.words}")
                if a.ask:
                    yes = ask("Is the meaning the same? y or n: ").strip().lower()
                    rulings.rule(h, yes.startswith("y"))
        seconds, words = 0.0, 0
        for path in (
            sorted((folder / "nothing").glob("*.wav")) if a.some is None else []
        ):
            sound = read(path)
            got = listen(hearing, sound, a.live)
            seconds, words = seconds + len(sound) / RATE, words + len(got)
            if a.show and got:
                print(f"{path.name}: {[u.words for u, _ in got]}")
    except Bad as e:
        p.error(str(e))
    lines, good = report(
        heard, (seconds, words), names, rulings, made_up, a.some is not None
    )
    print("\n".join(lines))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
