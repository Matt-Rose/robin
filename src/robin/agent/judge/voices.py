"""Which voice? agent/README.md, "His voice".

    pixi run agent-voices                       # plays the ten sentences in each voice
    pixi run agent-voices kind --voice george --effect light --chest   # one
    pixi run agent-voices --files               # makes files of them, for a phone
    pixi run agent-voices --try                 # which qualify? Minutes. Plays nothing
    pixi run agent-voices kind --voice george --effect light --chest  # one

It says what's in agent/voice-sentences.toml, which is all invented. `--chest` puts it
through a filter that stands for his own small speaker.

To qualify, a voice starts within 0.3 s, 19 times in 20, and every word of 50 sentences
is heard back, both plain and through that filter with its effect on. `--try` needs the
models that listen: `pixi run agent-fetch --trial`.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import wave
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path

import numpy as np

from robin.agent.fetch import TRIAL
from robin.agent.figures import in_words
from robin.agent.hearing import MODELS, Samples
from robin.agent.judge.clock import percentile
from robin.agent.judge.hear import plain, read
from robin.agent.prompts import ROOT
from robin.agent.sounds import PAUSES, Sounds, Unsayable
from robin.agent.voice import (
    CHEST,
    EFFECTS,
    LIGHT,
    PLAIN,
    STRONG,
    VOICE,
    VOICES,
    Choice,
    Voice,
    ringing,
)
from robin.body.wire import RATE, VOICE_RATE

SENTENCES = ROOT / "agent/voice-sentences.toml"
FILES = Path("~/Library/Application Support/robin/voices")  # for the owner's phone
INDEX = "index.json"

# What the owner is offered: about 10 minutes, both ways of each.
OFFERED = (
    Choice("arthur", LIGHT),
    Choice("arthur", PLAIN),
    Choice("arthur", STRONG),
    Choice("george", LIGHT),
    Choice("clara", LIGHT),
    Choice("edith", LIGHT),
)

SOON, PART = 0.3, 0.95  # s to the first sound, and how often. The order's own bar
LOUD = -20.0  # LUFS, for all of them


@dataclass(frozen=True)
class Sentences:
    hear: Mapping[str, str]  # by name, in the order that they're played
    test: Sequence[str]
    names: Mapping[str, str]  # how they're said


def sentences(path: Path = SENTENCES) -> Sentences:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    hear = {x["name"]: x["words"] for x in data["hear"]}
    return Sentences(hear, data["test"]["sentences"], data["test"]["names"])


# ---- how loud ----


@cache
def _as_ears_do() -> Samples:
    """ITU-R BS.1770: a lift for what's high, and less of what's very low."""
    lift = ringing(
        (1.53512485958697, -2.69169618940638, 1.19839281085285),
        (1, -1.69065929318241, 0.73248077421585),
        0.02,
    )
    cut = ringing((1, -2, 1), (1, -1.99004745483398, 0.99007225036621), 0.3)
    return np.convolve(lift, cut).astype(np.float32)


def loudness(sound: Samples) -> float:
    """LUFS of sound at VOICE_RATE. What's quiet between the words doesn't count."""
    click = _as_ears_do()
    size = 1 << (len(sound) + len(click)).bit_length()
    heard = np.fft.irfft(np.fft.rfft(sound, size) * np.fft.rfft(click, size), size)
    power = np.concatenate([[0], np.cumsum(heard[: len(sound)] ** 2)])
    block, step = round(0.4 * VOICE_RATE), round(0.1 * VOICE_RATE)
    ends = np.arange(block, max(len(sound), block) + 1, step).clip(max=len(sound))
    each = (power[ends] - power[(ends - block).clip(0)]) / block

    def level(x: float) -> float:
        return -0.691 + 10 * float(np.log10(max(x, 1e-12)))

    each = each[each > 10 ** ((-70 + 0.691) / 10)]
    if not len(each):
        return -120.0
    each = each[each > each.mean() / 10]
    return level(float(each.mean()))


# ---- does every word come back? ----

type Listener = Callable[[Samples], str]  # what was said, in words
type Phonetic = Callable[[Samples], Sequence[str]]  # and in sounds


def _sounds(words: Sequence[str], sounds: Sounds) -> str:
    try:
        return re.sub(r"[ˈˌː\s,.]", "", sounds.of(" ".join(words)).sounds)
    except Unsayable:
        return ""


def _in_words(heard: str) -> str:
    try:
        return in_words(heard)
    except Unsayable:
        return heard


def lost(said: str, heard: str, sounds: Sounds) -> set[int]:
    """Which of its words, by number, never came back. "Tuppens" is Tuppence: nobody
    can know how a name is spelt, so what counts is how it's said."""
    a, b = plain(in_words(said)), plain(_in_words(heard))
    out: set[int] = set()
    for how, i, j, k, m in SequenceMatcher(None, a, b, False).get_opcodes():
        if how == "equal" or "".join(a[i:j]) == "".join(b[k:m]):
            continue
        if how == "replace" and (one := _sounds(a[i:j], sounds)):
            if one == _sounds(b[k:m], sounds):
                continue
        # One that was added counts against the word before it.
        out |= set(range(i, j)) or {max(i - 1, 0)}
    return out


@dataclass(frozen=True)
class Heard:
    said: str
    by_words: frozenset[str]  # that the first listener didn't hear
    lost: frozenset[str]  # and nor did the second


@dataclass(frozen=True)
class Ears:
    """The first writes down words, as his own ears do. It misses some that were said
    well, most of all names. So whatever it misses, a second one listens for. That one
    knows only sounds, and no words."""

    words: Listener
    sounds: Phonetic
    known: Sounds

    def hear(self, said: str, sound: Samples) -> Heard:
        from robin.agent.judge.phones import missed

        sound = np.pad(sound, (RATE // 4, RATE // 2))
        # "Can't" and "papier-mache" are each two words to the first, and one to say.
        whole = [x for x in in_words(said).split() if plain(x)]
        which = [i for i, x in enumerate(whole) for _ in plain(x)]
        first = {which[i] for i in lost(said, self.words(sound), self.known)}
        second: set[int] = set()
        if first:
            each = [self.known.of(x).sounds for x in whole]
            second = first & set(missed(each, self.sounds(sound)))
        return Heard(
            said,
            frozenset(whole[i].strip(PAUSES) for i in first),
            frozenset(whole[i].strip(PAUSES) for i in second),
        )


# ---- the trial ----


@dataclass(frozen=True)
class Timed:
    first: float  # s until the first piece of sound
    whole: float  # s until the last
    long: float  # s of sound


def timed(voice: Voice, words: str) -> tuple[Timed, Samples]:
    began = time.perf_counter()
    pieces: list[bytes] = []
    first = 0.0
    for piece in voice.say(words).pieces:
        first = first or time.perf_counter() - began
        pieces.append(piece)
    whole = time.perf_counter() - began
    data = np.frombuffer(b"".join(pieces), "<i2")
    long = len(data) / VOICE_RATE
    return Timed(first, whole, long), (data / 32768).astype(np.float32)


def in_time(times: Sequence[Timed]) -> bool:
    return percentile([x.first for x in times], PART) <= SOON


def summary(name: str, times: Sequence[Timed], heard: Sequence[Heard]) -> list[str]:
    out = [name]
    if times:
        firsts = [x.first for x in times]
        speed = sum(x.long for x in times) / sum(x.whole for x in times)
        out.append(
            f"    starts in {percentile(firsts, 0.5):.2f} s typically, "
            f"{percentile(firsts, PART):.2f} s or less 19 times in 20, "
            f"{max(firsts):.2f} s at most. {speed:.0f} times as fast as he talks"
        )
    wrong = [x for x in heard if x.lost]
    out.append(
        f"    {len(heard) - len(wrong)} of {len(heard)} sentences came back whole. "
        f"The first listener alone: {sum(not x.by_words for x in heard)}"
    )
    out += [f"        {', '.join(sorted(x.lost))}: {x.said}" for x in wrong]
    return out


# ---- playing them, and files ----


def write(path: Path, sound: Samples) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(VOICE_RATE)
        w.writeframes((sound.clip(-1, 1) * 32767).astype("<i2").tobytes())


def _play(path: Path) -> None:
    subprocess.run(["afplay", str(path)], check=True)


def _shrink(wav: Path, out: Path) -> None:
    how = ["afconvert", "-f", "m4af", "-d", "aac", "-b", "96000"]
    subprocess.run([*how, str(wav), str(out)], check=True)


type Maker = Callable[[Choice, bool], Mapping[str, Samples]]
FILTERS = {False: "plain", True: "chest"}


def files(
    folder: Path,
    offered: Sequence[Choice],
    make: Maker,
    words: Mapping[str, str],
    shrink: Callable[[Path, Path], None] = _shrink,
) -> list[dict[str, str]]:
    """All of them, and the index, which is written last. What an earlier run made goes,
    and nothing else that's in the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / INDEX
    if index.exists():
        for old in json.loads(index.read_text(encoding="utf-8")):
            (folder / Path(old["file"]).name).unlink(missing_ok=True)
        index.unlink()
    out: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory() as scratch:
        wav = Path(scratch) / "one.wav"
        for i, choice in enumerate(offered, 1):
            both = {through: make(choice, through) for through in FILTERS}
            for name, said in words.items():
                for through, way in FILTERS.items():
                    what = choice.voice, choice.effect.name, name, way
                    file = "-".join([f"{i:02}", *what]).replace(" ", "_") + ".m4a"
                    write(wav, both[through][name])
                    shrink(wav, folder / file)
                    out.append(
                        {
                            "voice": choice.voice,
                            "effect": choice.effect.name,
                            "filter": way,
                            "sentence": name,
                            "words": said,
                            "file": file,
                        }
                    )
    text = json.dumps(out, indent=1, ensure_ascii=False)
    index.write_text(text + "\n", encoding="utf-8")
    return out


def evenly(
    make: Callable[[str], Samples], words: Mapping[str, str]
) -> dict[str, Samples]:
    """Each of them as loud as he says it, and all of them together at LOUD."""
    made = {name: make(said) for name, said in words.items()}
    gain = 10 ** ((LOUD - loudness(np.concatenate(list(made.values())))) / 20)
    return {name: (x * gain).clip(-0.99, 0.99) for name, x in made.items()}


# ---- the program ----


def _voices(names: Mapping[str, str]) -> tuple[Sounds, Callable[[Choice, bool], Voice]]:
    from robin.agent import voice_models as models
    from robin.agent.kokoro import Kokoro

    sounds = models.load_sounds(names)
    model = Kokoro(VOICE.expanduser())

    @cache
    def one(choice: Choice, through: bool) -> Voice:
        after = CHEST.as_heard() if through else CHEST.care()
        return models.load_voice(choice, sounds, model=model, after=after)

    return sounds, one


def _down(sound: Samples) -> Samples:
    """At the rate that his ears take."""
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "one.wav"
        write(path, sound)
        return read(path)


def _ears(known: Sounds, names: Sequence[str]) -> Ears:
    from robin.agent.hearing_models import Text
    from robin.agent.judge.phones import Phones

    return Ears(Text(MODELS.expanduser(), names), Phones(TRIAL.expanduser()), known)


def _control(said: str) -> Samples:
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "one.wav"
        how = ["say", "-v", "Daniel", "-o", str(path), f"--data-format=LEI16@{RATE}"]
        subprocess.run([*how, said], check=True)
        return read(path)


def _try(chosen: Sequence[Choice], what: Sentences, control: bool) -> Iterator[str]:
    sounds, voice = _voices(what.names)
    times: dict[Choice, list[Timed]] = {}
    for choice in chosen:  # before the listeners are there to slow it down
        he = voice(choice, False)
        times[choice] = [timed(he, said)[0] for said in what.test]
    ears = _ears(sounds, list(what.names))
    if control:
        heard = [ears.hear(said, _control(said)) for said in what.test]
        yield from summary("the Mac's own Daniel, for comparison", [], heard)
    for choice in chosen:
        for one, through in ((replace(choice, effect=PLAIN), False), (choice, True)):
            he = voice(one, through)
            heard = [ears.hear(said, _down(timed(he, said)[1])) for said in what.test]
            name = f"{one.voice}, {one.effect.name}, {FILTERS[through]}"
            yield from summary(name, [] if not through else times[choice], heard)


def main() -> None:
    what = sentences()
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("sentence", nargs="*", choices=[[], *what.hear], default=[])
    p.add_argument("--voice", choices=VOICES)
    p.add_argument("--effect", choices=EFFECTS)
    p.add_argument("--chest", action="store_true")
    doing = p.add_mutually_exclusive_group()
    doing.add_argument("--files", action="store_true")
    doing.add_argument("--try", action="store_true", dest="trial")
    p.add_argument("--control", action="store_true")
    args = p.parse_args()

    chosen = [
        x
        for x in OFFERED
        if args.voice in (None, x.voice) and args.effect in (None, x.effect.name)
    ]
    if not chosen:  # a voice that isn't offered, asked for by name
        effect = EFFECTS[args.effect or PLAIN.name]
        chosen = [Choice(args.voice or OFFERED[0].voice, effect)]
    if args.trial:
        for line in _try(chosen, what, args.control):
            print(line, flush=True)
        return

    words = {
        k: v for k, v in what.hear.items() if k in args.sentence or not args.sentence
    }
    _, voice = _voices(what.names)

    def make(choice: Choice, through: bool) -> Mapping[str, Samples]:
        he = voice(choice, through)
        return evenly(lambda said: timed(he, said)[1], words)

    if args.files:
        folder = FILES.expanduser()
        made = files(folder, chosen, make, words)
        print(f"{len(made)} files and {INDEX} in {folder}")
        return
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "one.wav"
        for choice in chosen:
            for name, sound in make(choice, args.chest).items():
                print(f"{choice.voice}, {choice.effect.name}: {name}", flush=True)
                write(path, sound)
                _play(path)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as e:
        sys.exit(f"{e.filename} isn't there. Has `pixi run agent-fetch` been run?")
