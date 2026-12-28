"""Hears the sounds of speech, and not its words. So a name that it doesn't know can't
mislead it, and it doesn't mend one that was said wrongly.

It's Facebook's wav2vec2, taught to write down what it hears in the phonetic alphabet
(Apache 2.0), in MLX. `voices.py` says what it's for.
"""

import json
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np

from robin.interface.hearing import Samples
from robin.interface.kokoro import read

FILES = "phones.bin", "phones.json"  # in the folder. The second has the alphabet
STEPS = (5, 2, 2, 2, 2, 2, 2)
LAYERS, HEADS = 24, 16


def _norm(w: dict[str, mx.array], name: str, x: mx.array) -> mx.array:
    return mx.fast.layer_norm(x, w[f"{name}.weight"], w[f"{name}.bias"], 1e-5)


def _linear(w: dict[str, mx.array], name: str, x: mx.array) -> mx.array:
    return x @ w[f"{name}.weight"].T + w[f"{name}.bias"]


class Phones:
    def __init__(self, folder: Path) -> None:
        weights = read(folder / FILES[0])
        old = "wav2vec2.encoder.pos_conv_embed.conv.weight"
        way, size = weights.pop(f"{old}_v"), weights.pop(f"{old}_g")
        weights[old] = way * size / np.sqrt((way**2).sum(axis=(0, 1), keepdims=True))
        self._w = {
            k.removeprefix("wav2vec2."): mx.array(
                np.moveaxis(v, 1, 2) if ".conv.weight" in k else v
            )
            for k, v in weights.items()
        }
        alphabet = json.loads((folder / FILES[1]).read_text(encoding="utf-8"))
        self._alphabet = {i: x for x, i in alphabet.items()}

    def __call__(self, sound: Samples) -> list[str]:
        """What it hears in sound at 16 kHz, one after another."""
        w = self._w
        even = (sound - sound.mean()) / np.sqrt(sound.var() + 1e-7)
        x = mx.array(even.astype(np.float32))[None, :, None]
        for i, step in enumerate(STEPS):
            name = f"feature_extractor.conv_layers.{i}"
            x = mx.conv1d(x, w[f"{name}.conv.weight"], step) + w[f"{name}.conv.bias"]
            x = nn.gelu(_norm(w, f"{name}.layer_norm", x))
        x = _norm(w, "feature_projection.layer_norm", x)
        x = _linear(w, "feature_projection.projection", x)
        where = "encoder.pos_conv_embed.conv"
        near = mx.conv1d(x, w[f"{where}.weight"], padding=64, groups=16)
        x = x + nn.gelu(near + w[f"{where}.bias"])[:, :-1]
        for i in range(LAYERS):
            x = self._layer(f"encoder.layers.{i}", x)
        x = _linear(w, "lm_head", _norm(w, "encoder.layer_norm", x))
        best = np.array(mx.argmax(x[0], axis=-1)).tolist()
        heard = [b for a, b in zip([0, *best], best, strict=False) if a != b]
        found = [self._alphabet[i] for i in heard]
        return [x for x in found if not x.startswith("<")]

    def _layer(self, name: str, x: mx.array) -> mx.array:
        w = self._w
        y = _norm(w, f"{name}.layer_norm", x)
        q, k, v = (
            _linear(w, f"{name}.attention.{part}_proj", y)
            .reshape(1, y.shape[1], HEADS, -1)
            .transpose(0, 2, 1, 3)
            for part in "qkv"
        )
        y = mx.fast.scaled_dot_product_attention(q, k, v, scale=k.shape[-1] ** -0.5)
        y = y.transpose(0, 2, 1, 3).reshape(x.shape)
        x = x + _linear(w, f"{name}.attention.out_proj", y)
        y = _norm(w, f"{name}.final_layer_norm", x)
        y = nn.gelu(_linear(w, f"{name}.feed_forward.intermediate_dense", y))
        return x + _linear(w, f"{name}.feed_forward.output_dense", y)


# ---- did it hear this word? ----

# What it writes for each of the sounds in `sounds.py`. It has an American's ear, so an
# "o" may be an "ah". Read off 400 sentences in which the other listener heard the word.
_HEARS = {
    "A": "eɪ", "I": "aɪ", "W": "aʊ", "Q": "oʊ", "Y": "ɔɪ", "ʤ": "dʒ", "ʧ": "tʃ",
    "a": "æ a ɐ ɑː ʌ", "ɒ": "ɔ ɔː ʌ ɑː", "ɔː": "ɔː ɔ oʊ oː", "ɔ": "ɔ ɔː oʊ",
    "ɑː": "ɑː æ", "ə": "ə ɐ ɪ ɹ", "əː": "ɜː ə", "ᵊ": "ə", "ɜː": "ɜː ə", "ɛː": "ɛ ɛː eɪ",
    "i": "i iː ɪ", "iː": "iː i", "ɪ": "ɪ ə i iː", "ʊ": "ʊ ə uː u", "u": "u uː ʊ",
    "uː": "uː u", "ʌ": "ʌ ɐ ɑː", "t": "t ɾ", "d": "d ɾ",
}  # fmt: skip
_ONE = re.compile(r"[eaɔ]ɪ|[ao]ʊ|dʒ|tʃ|.ː?")
_OURS = re.compile(r".ː?")


def _is(ours: str, heard: str) -> bool:
    return heard in _HEARS.get(ours, ours).split()


def missed(words: Sequence[str], heard: Sequence[str]) -> list[int]:
    """`words` are the sounds of each, and `heard` is what came. Which of the words lack
    a sound, or have one that they shouldn't? The "r" that Americans say doesn't count,
    nor one sound between two words. Two do. Nor does ʔ, which is only a gap."""
    came = [
        x.replace("ɚ", "ə").replace("ᵻ", "ɪ")
        for phone in heard
        for x in _ONE.findall(phone)
    ]
    want = [
        (x, i)
        for i, word in enumerate(words)
        for x in _OURS.findall(re.sub(r"[^\wː]|[ˈˌʔ]", "", word))
    ]
    cost = np.zeros((len(want) + 1, len(came) + 1))
    cost[:, 0], cost[0] = np.arange(len(want) + 1), np.arange(len(came) + 1)
    for i, (x, _) in enumerate(want):
        for j, y in enumerate(came):
            cost[i + 1, j + 1] = min(
                cost[i, j] + (not _is(x, y)), cost[i, j + 1] + 1, cost[i + 1, j] + 1
            )
    bad: set[int] = set()
    extra: Counter[int] = Counter()  # between a word and the next one
    i, j = len(want), len(came)
    while i or j:
        here = cost[i, j]
        wrong = i > 0 and j > 0 and not _is(want[i - 1][0], came[j - 1])
        if i and j and here == cost[i - 1, j - 1] + wrong:
            i, j = i - 1, j - 1
            if wrong:
                bad.add(want[i][1])
        elif i and here == cost[i - 1, j] + 1:
            i -= 1
            bad.add(want[i][1])
        else:
            j -= 1
            before = want[i - 1][1] if i else -1
            after = want[i][1] if i < len(want) else len(words)
            if came[j] == "ɹ":
                continue
            if before == after:
                bad.add(before)
            else:
                extra[before] += 1
    bad |= {max(i, 0) for i, n in extra.items() if n > 1}
    return sorted(bad)
