"""The models that he speaks with. All of them run here, with no network.

    sounds = load_sounds({"Xanthe": "ˈzænθi"})
    voice = load_voice(HIS, sounds)     # from the files of `pixi run interface-fetch`

`voice.py` decides what happens to the sound, and never imports this file, so its tests
need no models. What each is, and its licence: interface/README.md, "His voice".
"""

import ctypes
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from threading import Lock
from typing import Any

import espeakng_loader
import numpy as np
from numpy.typing import NDArray

from robin.interface.kokoro import FRAME, MOST, RATE, How, Kokoro, Speech, blend, voice
from robin.interface.sounds import PAUSES, Entry, Sounds
from robin.interface.voice import CHEST, VOICE, Choice, Recipe, Samples, Voice

# A sentence comes in pieces, so that people don't wait for all of it.
CUT = 0.9, 2.1  # s: the first piece ends at the quietest moment between these
MORE = 4.0, 7.0  # s: and how long each of the others is. Each is ready long before then
OVER = 0.2  # s more than it needs is made of each, and then thrown away
SEAM = 0.01  # s in which one becomes the other


# ---- how a word is said ----


class Guess:
    """What espeak-ng makes of a word that isn't in the dictionary. It always has an
    answer, and it isn't always right."""

    IPA = 2

    def __init__(self) -> None:
        c = ctypes
        lib = c.CDLL(espeakng_loader.get_library_path())
        lib.espeak_Initialize.argtypes = [c.c_int, c.c_int, c.c_char_p, c.c_int]
        lib.espeak_SetVoiceByName.argtypes = [c.c_char_p]
        lib.espeak_TextToPhonemes.restype = c.c_char_p
        lib.espeak_TextToPhonemes.argtypes = [c.POINTER(c.c_char_p), c.c_int, c.c_int]
        folder = str(Path(espeakng_loader.get_data_path()).parent).encode()
        if lib.espeak_Initialize(2, 0, folder, 0) < 0 or lib.espeak_SetVoiceByName(
            b"gmw/en-GB-x-rp"
        ):
            raise RuntimeError("espeak-ng won't start")
        self._lib, self._one = lib, Lock()

    def __call__(self, word: str) -> str:
        text = ctypes.c_char_p(word.encode())
        out: list[str] = []
        with self._one:  # it has one state for the whole program
            while text.value:
                some = self._lib.espeak_TextToPhonemes(ctypes.byref(text), 1, self.IPA)
                out.append((some or b"").decode())
        # "(hi)" says that it's gone over to Hindi.
        return re.sub(r"\([a-z-]+\)", "", " ".join(out))


def load_sounds(names: Mapping[str, str], folder: Path = VOICE) -> Sounds:
    """`names` are any words whose sounds an adult has given."""
    known: dict[str, Entry] = {}
    for name in ("gb_silver.json", "gb_gold.json"):  # the second is the better one
        path = folder.expanduser() / name
        known |= json.loads(path.read_text(encoding="utf-8"))
    return Sounds(known, Guess(), names)


# ---- the voices ----


def split(sounds: str, most: int) -> list[str]:
    """In parts that the model can take, at a pause if there's one, or between words."""
    out: list[str] = []
    while len(sounds) > most:
        start = sounds[:most]
        pause = max(start.rfind(f"{x} ") for x in PAUSES)
        at = (pause if pause > most // 3 else start.rfind(" ")) + 1 or most
        out.append(sounds[:at].strip())
        sounds = sounds[at:].strip()
    return [*out, sounds]


def cuts(loud: NDArray[Any]) -> list[int]:
    """Where to cut it, in frames: where that's heard least, in a pause if there's one.
    `loud` has two numbers for each frame."""
    each = np.convolve(loud.reshape(-1, 2).mean(axis=1), np.ones(3) / 3, "same")
    out: list[int] = []
    at, (soonest, latest) = 0, CUT
    while True:
        first, last = (at + round(s * RATE / FRAME) for s in (soonest, latest))
        if last + round(CUT[0] * RATE / FRAME) >= len(each):
            return out
        at = first + int(np.argmin(each[first:last]))
        out.append(at)
        soonest, latest = MORE


class KokoroVoice:
    rate = RATE

    def __init__(self, model: Kokoro, recipe: Recipe, folder: Path) -> None:
        self._model, self._recipe = model, recipe
        self.voice = blend([(voice(folder / f"{n}.pt"), x) for n, x in recipe.of])

    def how(self, steady: float) -> How:
        return How(self._recipe.speed, self._recipe.higher, steady)

    def make(self, sounds: str, steady: float) -> Iterator[Samples]:
        for part in split(sounds, MOST):
            yield from self._made(self._model.plan(part, self.voice, self.how(steady)))

    def _made(self, speech: Speech) -> Iterator[Samples]:
        ends = [*cuts(speech.loud), len(speech.text)]
        over, seam = round(OVER * RATE / FRAME), round(SEAM * RATE)
        fade = np.linspace(0, 1, seam, dtype=np.float32)
        before = np.zeros(0, np.float32)  # how the last piece would have gone on
        start = 0
        for end in ends:
            early = min(start, over)
            sound = self._model.sound(speech, start - early, end + over)
            sound = sound[early * FRAME :]
            if start:
                sound[:seam] = sound[:seam] * fade + before[:seam] * (1 - fade)
            here = (end - start) * FRAME
            yield sound[:here]
            before, start = sound[here:], end


def load_voice(
    choice: Choice,
    sounds: Sounds,
    folder: Path = VOICE,
    model: Kokoro | None = None,
    after: Samples | None = None,
) -> Voice:
    """The first few words after this are slow, because the graphics chip has to get
    ready. So he says something to himself."""
    folder = folder.expanduser()
    recipe = choice.recipe
    maker = KokoroVoice(model or Kokoro(folder), recipe, folder)
    after = CHEST.care() if after is None else after
    made = Voice(sounds, maker, choice.effect, recipe.gain, after)
    for words in ("Ready.", "He says this to himself, so that nobody has to wait."):
        for _ in made.say(words).pieces:
            pass
    return made
