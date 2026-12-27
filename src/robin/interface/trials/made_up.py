"""Made-up recordings for `interface-hear`, until there are real ones. Only on a Mac.

    pixi run interface-made-up FOLDER        # three or four minutes, and 90 MB

The Mac's own voices say what's in interface/made-up-speech.toml, some of it with a
pause in the middle. Then come silence, noises, and music from the loops that the Mac
has for GarageBand. Nothing is played, and the microphone is never used.

**It can show that his hearing works, never that it's good enough:** these are eight
artificial voices, all adult, close up, and in a silent room.
"""

import argparse
import random
import subprocess
import sys
import tempfile
import tomllib
import wave
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from robin.body.wire import RATE
from robin.interface.hearing import Samples
from robin.interface.trials.hear import (
    Bad,
    Recording,
    outside,
    read,
    voiced,
    write_list,
)
from robin.shared.places import ROOT

SENTENCES = ROOT / "interface/made-up-speech.toml"
LOOPS = Path("/Library/Audio/Apple Loops/Apple")
# `say` uses the ordinary voice, without a word, if it doesn't know a name. These differ
# from each other on a Mac of 2026, and it's checked below.
VOICES = "Daniel Moira Tessa Rishi Tara Aman Samantha Karen".split()
PAUSE = 0.3, 0.8  # s
MUSIC, NOISE, SILENCE = 8, 1, 2  # minutes of music, of each noise, of silence


def write(path: Path, sound: Samples) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((sound.clip(-1, 1) * 32767).astype("<i2").tobytes())


def _say(voice: str, words: str, path: Path) -> None:
    how = ["say", "-v", voice, "-o", str(path), f"--data-format=LEI16@{RATE}"]
    subprocess.run([*how, words], check=True)


def longest_quiet(sound: Samples) -> float:
    """s, between the first voice in it and the last."""
    where = np.flatnonzero(voiced(sound))
    return float(np.diff(where).max(initial=1) - 1) / 100


def speech(folder: Path, sentences: Sequence[str]) -> list[Recording]:
    (folder / "adults").mkdir(parents=True)

    def one(what: tuple[int, str, str]) -> Recording | None:
        i, words, voice = what
        ms = random.Random(f"{words} {voice}").randint(*(int(s * 1000) for s in PAUSE))
        path = folder / "adults" / f"{i:03}-{voice}.wav"
        _say(voice, words.replace("|", f"[[slnc {ms}]]"), path)
        said = " ".join(words.replace("|", " ").split())
        sound, file = read(path), path.relative_to(folder).as_posix()
        end = float(np.flatnonzero(voiced(sound))[-1] + 1) / 100
        quiet = longest_quiet(sound)
        if "|" not in words:
            return Recording(file, said, ends=end)
        if PAUSE[0] <= quiet <= PAUSE[1]:
            return Recording(file, said, quiet, end)
        path.unlink()  # some voices now and then leave it out, or add to it
        return None

    work = [(i, s, v) for i, s in enumerate(sentences) for v in VOICES]
    with ThreadPoolExecutor(4) as pool:
        return [r for r in pool.map(one, work) if r]


def noises(rng: np.random.Generator, seconds: float) -> dict[str, Samples]:
    n = round(seconds * RATE)
    t = np.arange(n) / RATE
    white = rng.standard_normal(n)
    hiss = np.fft.rfft(white)
    f = np.maximum(np.fft.rfftfreq(n, 1 / RATE), 20)
    fan = np.fft.irfft(hiss / f, n)
    rain = np.fft.irfft(hiss / np.sqrt(f), n)
    hum = sum(np.sin(2 * np.pi * 50 * k * t) / k for k in (1, 2, 3, 5, 7))
    knocks, beeps = np.zeros(n), np.zeros(n)
    for at in rng.integers(0, n - RATE, round(seconds * 1.5)):
        s = np.arange(RATE) / RATE
        ring = np.sin(2 * np.pi * rng.uniform(150, 3000) * s)
        knocks[at : at + RATE] += np.exp(-s * rng.uniform(8, 60)) * ring
    for at in range(0, n - RATE, 2 * RATE):
        beeps[at : at + RATE // 4] = np.sin(2 * np.pi * 1000 * t[: RATE // 4])
    drum = rain * (1 + np.sin(2 * np.pi * 1.2 * t))  # a washing machine
    made = {
        "white": white, "fan": fan, "rain": rain, "hum": hum, "knocks": knocks,
        "beeps": beeps, "washing": drum,
    }  # fmt: skip
    return {
        name: (x / np.abs(x).max() * 0.3).astype(np.float32) for name, x in made.items()
    }


def music(minutes: int, loops: Path, r: random.Random) -> list[Samples]:
    """A minute of each kind in turn, with no singing in it as far as its name says."""
    kinds = [
        sorted(p for p in kind.rglob("*.caf") if "vo" not in p.stem.lower())
        for kind in sorted(loops.glob("*"))
    ]
    kinds = [k for k in kinds if k]
    if not kinds:
        raise Bad(f"there's no music in {loops}. GarageBand puts it there")
    out: list[Samples] = []
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "loop.wav"
        for i in range(minutes):
            parts: list[Samples] = []
            while sum(map(len, parts)) < 60 * RATE:
                loop = r.choice(kinds[i % len(kinds)])
                how = ["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1"]
                subprocess.run([*how, str(loop), str(wav)], check=True)
                parts.append(read(wav))
            out.append(np.concatenate(parts)[: 60 * RATE])
    return out


def nothing(folder: Path, loops: Path = LOOPS) -> None:
    folder = folder / "nothing"
    folder.mkdir(parents=True)
    rng = np.random.default_rng(38)
    for i, part in enumerate(music(MUSIC, loops, random.Random(38))):
        write(folder / f"music-{i}.wav", part)
    for name, sound in noises(rng, 60 * NOISE).items():
        write(folder / f"{name}.wav", sound)
    write(folder / "silence.wav", np.zeros(30 * SILENCE * RATE, np.float32))
    faint = rng.standard_normal(30 * SILENCE * RATE) * 3e-4
    write(folder / "quiet-room.wav", faint.astype(np.float32))


def check_voices() -> None:
    with tempfile.TemporaryDirectory() as folder:
        seen: dict[bytes, str] = {}
        for voice in VOICES:
            path = Path(folder) / "voice.wav"
            _say(voice, "Is it raining?", path)
            data = path.read_bytes()
            if data in seen:
                raise Bad(f"this Mac hasn't got both {seen[data]} and {voice}")
            seen[data] = voice


def main() -> None:
    p = argparse.ArgumentParser(description="Makes up recordings, for interface-hear.")
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder.expanduser()
    try:
        outside(folder)
        if folder.exists():
            raise Bad("that folder is there already")
        check_voices()
        given = tomllib.loads(SENTENCES.read_text(encoding="utf-8"))
        made = speech(folder, [*given["plain"], *given["pauses"]])
        write_list(folder, made, made_up=True)
        nothing(folder)
    except Bad as e:
        sys.exit(f"Not done: {e}.")
    print(f"{len(made)} sentences, {sum(r.pause is not None for r in made)} of them")
    print("with a pause in the middle. Now: pixi run interface-hear FOLDER --stand-in")


if __name__ == "__main__":
    main()
