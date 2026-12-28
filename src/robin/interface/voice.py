"""His voice: words in, and sound for the Pi out, a piece at a time.

    voice = load_voice(HIS, sounds)             # in voice_models.py
    saying = voice.say("Hello there.", before)  # Unsayable, before anything is spoken
    saying.named                                # for `Speak`: could it wake him?
    for piece in saying.pieces: ...             # bytes for `Voice` in robin.body.wire

It decides nothing about what may be said. `say.py` is the only way out, and order 40
joins the two. Design: interface/README.md, "His voice".
"""

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from robin.body.wire import VOICE_RATE
from robin.interface.sounds import CONSONANTS, VOWELS, Sounds, Unsayable

type Samples = NDArray[np.float32]  # from -1 to 1

VOICE = Path(
    "~/.cache/robin/voice"
)  # its models. `pixi run interface-fetch` puts them there
LOUDEST = 0.89  # of all that a sample can hold. Anything over is rounded off, softly
SOFT = 0.7  # from here on


# ---- his name ----

# What wakes him, as it's heard. It may run over from one sentence into the next.
_NAME = re.compile(r"\bhello\W*robin", re.IGNORECASE)
# And however it's spelt: "Hello, Robyn!" would wake him as well.
_SOUNDS_LIKE_IT = re.compile("h[əɛaʌ]lQɹ[ɒɑɔ]b[ɪiəɛ][nŋ]")


def _over(name: re.Pattern[str], before: str, now: str) -> bool:
    return any(m.end() > len(before) for m in name.finditer(before + now))


def named(words: str, before: str, sounds: Sounds) -> bool:
    """Is what wakes him in these words? `before` is what he said just before them.

    It's asked of everything that he says, fixed lines too, or he could wake himself."""

    def heard(text: str) -> str:
        try:
            said = sounds.of(text).sounds
        except Unsayable:
            return ""  # so it wasn't said
        return "".join(x for x in said if x in VOWELS | CONSONANTS)

    return _over(_NAME, f"{before} ", words) or _over(
        _SOUNDS_LIKE_IT, heard(before), heard(words)
    )


# ---- filters, each as what it does to one click ----


def _together(*clicks: Samples) -> Samples:
    out = clicks[0]
    for click in clicks[1:]:
        out = np.convolve(out, click)
    return out.astype(np.float32)


def ringing(b: Sequence[float], a: Sequence[float], seconds: float) -> Samples:
    """What a second-order filter does to a click, until that has died away."""
    n = round(seconds * VOICE_RATE)
    out = np.zeros(n)
    x = [1.0, 0.0, 0.0]
    y = [0.0, 0.0]
    for i in range(n):
        now = b[0] * x[0] + b[1] * x[1] + b[2] * x[2] - a[1] * y[0] - a[2] * y[1]
        out[i] = now / a[0]
        x, y = [0.0, x[0], x[1]], [out[i], y[0]]
    heard = np.flatnonzero(np.abs(out) > 1e-4 * np.abs(out).max())
    return out[: heard[-1] + 1].astype(np.float32)


def high_pass(hz: float, q: float) -> Samples:
    w = 2 * np.pi * hz / VOICE_RATE
    c, s = np.cos(w), np.sin(w) / (2 * q)
    return ringing(
        ((1 + c) / 2, -(1 + c), (1 + c) / 2), (1 + s, -2 * c, 1 - s), 12 / hz
    )


def lift(hz: float, q: float, db: float) -> Samples:
    w = 2 * np.pi * hz / VOICE_RATE
    c, s, a = np.cos(w), np.sin(w) / (2 * q), 10 ** (db / 40)
    return ringing(
        (1 + s * a, -2 * c, 1 - s * a), (1 + s / a, -2 * c, 1 - s / a), 12 / hz
    )


# ---- his chest ----


@dataclass(frozen=True)
class Chest:
    """What his speaker does to a voice, and what's done about it. All calculated by the
    hardware side: HARDWARE.md, "Sound and cameras". Measure it when he has a chest."""

    hz: float = 209  # below this it gets quieter
    q: float = 0.77
    lift_hz: float = 150  # so it's given this much more there. At most 6 dB
    lift_db: float = 4
    cut_hz: float = 100  # and nothing below this, which only moves the cone

    def care(self) -> Samples:
        """For the real speaker."""
        return _together(
            high_pass(self.cut_hz, 0.71), lift(self.lift_hz, 1, self.lift_db)
        )

    def as_heard(self) -> Samples:
        """For any other: he sounds as he would through his own."""
        return _together(self.care(), high_pass(self.hz, self.q))


CHEST = Chest()


# ---- how robotic ----


@dataclass(frozen=True)
class Effect:
    """A little machine, always the same amount of it. He speaks as if from inside a
    small case of brass and wood, at a pitch that's a bit steadier than a person's."""

    name: str
    case: float = 0.0  # how strongly it rings, beside the voice itself
    # 0: as the voice does by itself. 1: all on one note. Below 0 it rises and falls
    # more than by itself: at -0.3, by 30% more.
    steady: float = 0.0

    def click(self) -> Samples:
        return _case(self.case)


# Hz, how long it rings in ms, and how much. All short enough to colour the voice and
# not be an echo, and all between 300 and 3,000 Hz, where it blurs least.
_RINGS = (
    (450, 7.0, 1.0),
    (820, 6.0, 1.0),
    (1310, 5.0, 0.9),
    (1960, 4.0, 0.8),
    (2700, 3.0, 0.6),
)


def _case(amount: float) -> Samples:
    t = np.arange(round(0.04 * VOICE_RATE)) / VOICE_RATE
    out = np.zeros(len(t))
    for hz, ms, much in _RINGS:
        seconds = ms / 1000
        w = 2 * np.pi * hz
        # Nothing at the very bottom, where his speaker would only strain.
        ring = np.cos(w * t) - np.sin(w * t) / (w * seconds)
        out += much * np.exp(-t / seconds) * ring * 2 / (seconds * VOICE_RATE)
    out *= amount * np.minimum(1, (len(t) - np.arange(len(t))) / 480)
    out[0] += 1
    return out.astype(np.float32)


PLAIN = Effect("plain")
LIGHT = Effect("light", case=0.5, steady=0.2)
STRONG = Effect("stronger", case=1.2, steady=0.5)
LIVELY = Effect("livelier", steady=-0.3)  # no machine at all, and not so flat
EFFECTS = {x.name: x for x in (PLAIN, LIGHT, STRONG, LIVELY)}


# ---- a stream of sound ----


@cache
def _between(times: int) -> Samples:
    """Fills in the samples between two others, and adds nothing above what they had."""
    half = 16 * times
    n = np.arange(-half, half + 1)
    x = np.sinc(n / times * 0.96) * 0.96 * np.kaiser(len(n), 7)
    return (x / x.sum() * times).astype(np.float32)


class Stream:
    """Through one filter after another, piece by piece, with no seam between them."""

    def __init__(self, rate: int, clicks: Iterable[Samples], gain: float = 1) -> None:
        times, over = divmod(VOICE_RATE, rate)
        if over:
            raise ValueError(f"{VOICE_RATE} isn't a multiple of {rate}")
        self._times = times
        if times > 1:
            clicks = (_between(times), *clicks)
        self._click = gain * _together(np.ones(1, np.float32), *clicks)
        self._late = 16 * times if times > 1 else 0  # samples that the first one adds
        self._tail = np.zeros(len(self._click) - 1, np.float32)

    def put(self, sound: Samples) -> Samples:
        if self._times > 1:
            wide = np.zeros(len(sound) * self._times, np.float32)
            wide[:: self._times] = sound
            sound = wide
        n = len(sound) + len(self._click) - 1
        size = 1 << (n - 1).bit_length()
        both = np.fft.rfft(sound, size) * np.fft.rfft(self._click, size)
        out = np.fft.irfft(both, size)[:n].astype(np.float32)
        out[: len(self._tail)] += self._tail
        self._tail = out[len(sound) :].copy()
        return self._ready(out[: len(sound)])

    def end(self) -> Samples:
        """What's still ringing."""
        out, self._tail = self._tail, np.zeros_like(self._tail)
        return self._ready(out)

    def _ready(self, out: Samples) -> Samples:
        skip = min(self._late, len(out))
        self._late -= skip
        return _soft(out[skip:])


def _soft(sound: Samples) -> Samples:
    size = np.abs(sound)
    room = LOUDEST - SOFT
    over = SOFT + room * np.tanh((size - SOFT) / room)
    return np.where(size > SOFT, np.sign(sound) * over, sound).astype(np.float32)


def as_bytes(sound: Samples) -> bytes:
    return (sound.clip(-1, 1) * 32767).astype("<i2").tobytes()


# ---- the voice ----


class Maker(Protocol):
    """A model with one voice chosen."""

    @property
    def rate(self) -> int: ...
    def make(self, sounds: str, steady: float) -> Iterator[Samples]: ...


@dataclass(frozen=True)
class Saying:
    named: bool  # what wakes him is in it
    guessed: tuple[str, ...]  # nobody has checked how these are said. For the adults
    pieces: Iterator[bytes]  # 16 bits at VOICE_RATE. The first comes soonest


class Voice:
    def __init__(
        self,
        sounds: Sounds,
        maker: Maker,
        effect: Effect,
        gain: float = 1,  # so that every voice is as loud as the next
        after: Samples | None = None,  # his chest, or what's done about it
    ) -> None:
        self._sounds, self._maker = sounds, maker
        self._effect, self._gain = effect, gain
        self._clicks = [effect.click(), *([] if after is None else [after])]

    def say(self, words: str, before: str = "") -> Saying:
        """Its sounds are all known before this returns: no word is lost on the way.
        `before` is what he said just before this."""
        spelt = self._sounds.of(words)
        wakes = named(words, before, self._sounds)
        return Saying(wakes, spelt.guessed, self._pieces(spelt.sounds))

    def _pieces(self, sounds: str) -> Iterator[bytes]:
        stream = Stream(self._maker.rate, self._clicks, self._gain)
        for sound in self._maker.make(sounds, self._effect.steady):
            yield as_bytes(stream.put(sound))
        yield as_bytes(stream.end())


# ---- one voice, for all his bodies and for the fixed lines ----


@dataclass(frozen=True)
class Recipe:
    """Which of Kokoro's voices, and how much of each. A blended one is nobody's."""

    of: tuple[tuple[str, float], ...]
    gain: float = 1.0  # that makes it as loud as the others
    higher: float = 1.0  # than that voice speaks by itself
    speed: float = 1.0


VOICES: Mapping[str, Recipe] = {
    "arthur": Recipe((("bm_george", 1), ("bm_daniel", 1)), 1.36, higher=1.08),
    "george": Recipe((("bm_george", 1),), 1.34),
    "daniel": Recipe((("bm_daniel", 1),), 1.37, higher=1.14),
    "clara": Recipe(
        (("bf_isabella", 1), ("bf_lily", 1), ("bm_daniel", 1)), 1.31, 1.2, 0.95
    ),
    "edith": Recipe((("bf_isabella", 1), ("bm_daniel", 1)), 1.21, 1.15, 0.95),
}


@dataclass(frozen=True)
class Choice:
    voice: str  # one of VOICES
    effect: Effect

    @property
    def recipe(self) -> Recipe:
        return VOICES[self.voice]


# The owner chose him by ear, for now: README, "His voice". Changing this line is all
# that it takes: the fixed lines are made again when he next starts (lines.py).
HIS = Choice("george", LIVELY)
