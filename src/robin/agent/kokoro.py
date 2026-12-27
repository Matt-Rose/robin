"""Kokoro: sounds in, a voice out. An open model by hexgrad, run by MLX on the Mac's
graphics chip. Its own library brings PyTorch and needs an older Python.

    kokoro = Kokoro(folder)
    speech = kokoro.plan(sounds, voice, how)    # how long each sound is, and its pitch
    kokoro.sound(speech)                        # 24 kHz

This follows its makers' program, Apache 2.0, step by step: github.com/hexgrad/kokoro,
kokoro/model.py. The names in quotes are those in its file of weights. An integration
test compares the two, as far as chance allows.
"""

import io
import json
import math
import pickle
import zipfile
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, partial
from pathlib import Path
from typing import Any

import mlx.core as mx
import numpy as np
from numpy.typing import NDArray

RATE = 24000
FRAME = 600  # samples: how finely it decides how long a sound is, 1/40 s
MOST = 510  # sounds at once
VOICED = 10  # Hz. Below this it isn't a pitch, but a whisper or a hiss
# Bytes of memory that MLX may keep for next time. Without a limit it kept 11 GB, since
# each sentence is another length. It's no slower with this.
SPARE = 512 << 20


type Array = NDArray[Any]  # of float32
type Weights = Mapping[str, mx.array]


# ---- its files ----


class _Tensors(pickle.Unpickler):
    """PyTorch's files, without PyTorch. Only lists of numbers are let in: otherwise a
    pickle could run anything."""

    KINDS = {"FloatStorage": np.dtype("<f4")}

    def __init__(self, file: zipfile.ZipFile) -> None:
        [index] = [n for n in file.namelist() if n.endswith("/data.pkl")]
        super().__init__(io.BytesIO(file.read(index)))
        self._file, self._folder = file, index.removesuffix("data.pkl")

    def find_class(self, module_name: str, global_name: str, /) -> Any:
        match module_name, global_name:
            case "collections", "OrderedDict":
                return OrderedDict
            case "torch._utils", "_rebuild_tensor_v2":
                return self._tensor
            case "torch", kind if kind in self.KINDS:
                return kind
            case _:
                raise pickle.UnpicklingError(f"{module_name}.{global_name}")

    def persistent_load(self, pid: Any) -> Any:
        _, kind, key, _, size = pid
        data = self._file.read(f"{self._folder}data/{key}")
        return np.frombuffer(data, self.KINDS[kind], size)

    @staticmethod
    def _tensor(data: Any, start: int, shape: Any, steps: Any, *_: Any) -> Array:
        strides = [4 * x for x in steps]
        return np.lib.stride_tricks.as_strided(data[start:], shape, strides).copy()


def read(path: Path) -> Any:
    with zipfile.ZipFile(path) as file:
        return _Tensors(file).load()


def _flat(parts: Mapping[str, Mapping[str, Array]]) -> dict[str, Array]:
    return {
        f"{part}.{name.removeprefix('module.')}": x
        for part, all_of_it in parts.items()
        for name, x in all_of_it.items()
    }


def _joined(weights: Mapping[str, Array]) -> dict[str, Array]:
    """Its convolutions are kept as a direction and a size. Here they're one."""
    out: dict[str, Array] = {}
    for name, x in weights.items():
        if name.endswith(".weight_g"):
            continue
        if name.endswith(".weight_v"):
            size = np.sqrt((x**2).sum(axis=(1, 2), keepdims=True))
            name = name.removesuffix("_v")
            x = x * weights[f"{name}_g"] / size
        out[name] = x
    return out


# ---- on the processor: one step after another, where a graphics chip is no help ----


def _sigmoid(x: Array) -> Array:
    return 1 / (1 + np.exp(-x))


class _Lstm:
    """Both ways along, at once."""

    def __init__(self, w: Mapping[str, Array], name: str) -> None:
        both = ("l0", "l0_reverse")
        self._in = [w[f"{name}.weight_ih_{x}"].T.copy() for x in both]
        self._own = np.stack([w[f"{name}.weight_hh_{x}"].T for x in both])
        self._bias = [w[f"{name}.bias_ih_{x}"] + w[f"{name}.bias_hh_{x}"] for x in both]
        self._size = self._own.shape[1]

    def __call__(self, x: Array) -> Array:
        """x is (steps, features)."""
        given = np.stack(
            [
                x @ self._in[0] + self._bias[0],
                (x @ self._in[1] + self._bias[1])[::-1],
            ],
            axis=1,
        )[:, :, None]
        n = self._size
        out = np.empty((len(x), 2, n), np.float32)
        said = np.zeros((2, 1, n), np.float32)
        cell = np.zeros((2, 1, n), np.float32)
        for i, now in enumerate(given):
            now = now + said @ self._own
            gates = _sigmoid(now)
            cell = gates[..., n : 2 * n] * cell
            cell += gates[..., :n] * np.tanh(now[..., 2 * n : 3 * n])
            said = gates[..., 3 * n :] * np.tanh(cell)
            out[i] = said[:, 0]
        out[:, 1] = out[::-1, 1].copy()
        return out.reshape(len(x), 2 * n)


# ---- on the graphics chip. Everything is (1, time, features) ----


def _back(x: mx.array) -> Array:
    return np.array(x)


def _linear(w: Weights, name: str, x: mx.array) -> mx.array:
    return mx.addmm(w[f"{name}.bias"], x, w[f"{name}.weight"].T)


def _conv(
    w: Weights, name: str, x: mx.array, step: int = 1, spread: int = 1, pad: int = -1
) -> mx.array:
    """Without a `pad`, what comes out is as long as what went in."""
    weight = w[f"{name}.weight"]
    if pad < 0:
        pad = (weight.shape[1] - 1) * spread // 2
    x = mx.conv1d(x, weight, step, pad, spread)
    bias = w.get(f"{name}.bias")
    return x if bias is None else x + bias


def _wider(
    w: Weights, name: str, x: mx.array, step: int, pad: int, more: int = 0
) -> mx.array:
    """A convolution backwards: `step` times as long."""
    weight = w[f"{name}.weight"]
    edge = weight.shape[1] - 1 - pad
    x = mx.conv_general(
        x,
        weight,
        padding=([edge], [edge + more]),
        input_dilation=step,
        groups=x.shape[2] // weight.shape[2],
        flip=True,
    )
    return x + w[f"{name}.bias"]


def _norm(x: mx.array, weight: Any = None, bias: Any = None, eps: float = 1e-5) -> Any:
    return mx.fast.layer_norm(x, weight, bias, eps)


def _styled(w: Weights, name: str, x: mx.array, style: mx.array) -> mx.array:
    """The same evenness for all, and then this voice's own."""
    more, plus = mx.split(_linear(w, f"{name}.fc", style), 2, axis=-1)
    return _dressed(x, more, plus)


# These three are put together into one step each, for any length. All of it as one
# would be quicker still, but only for a length that it has met before: a new one takes
# 2 s.
_together = partial(mx.compile, shapeless=True)


@_together
def _dressed(x: mx.array, more: mx.array, plus: mx.array) -> mx.array:
    mean = x.mean(axis=1, keepdims=True)
    x = (x - mean) / mx.sqrt(x.var(axis=1, keepdims=True) + 1e-5)
    return (1 + more) * x + plus


@_together
def _leaky(x: mx.array, slope: mx.array | float) -> mx.array:
    return mx.maximum(x, slope * x)


@_together
def _snake(x: mx.array, a: mx.array) -> mx.array:
    return x + mx.sin(a * x) ** 2 / a


def _block(
    w: Weights, name: str, x: mx.array, style: mx.array, wider: bool = False
) -> mx.array:
    y = _leaky(_styled(w, f"{name}.norm1", x, style), 0.2)
    if wider:
        y = _wider(w, f"{name}.pool", y, 2, 1, 1)
        x = mx.repeat(x, 2, axis=1)
    y = _conv(w, f"{name}.conv1", y)
    y = _leaky(_styled(w, f"{name}.norm2", y, style), 0.2)
    y = _conv(w, f"{name}.conv2", y)
    if f"{name}.conv1x1.weight" in w:
        x = _conv(w, f"{name}.conv1x1", x)
    return (y + x) / math.sqrt(2)


def _rings(w: Weights, name: str, x: mx.array, style: mx.array) -> mx.array:
    for i, spread in enumerate((1, 3, 5)):
        y = _styled(w, f"{name}.adain1.{i}", x, style)
        y = _conv(
            w, f"{name}.convs1.{i}", _snake(y, w[f"{name}.alpha1.{i}"]), 1, spread
        )
        y = _styled(w, f"{name}.adain2.{i}", y, style)
        x = x + _conv(w, f"{name}.convs2.{i}", _snake(y, w[f"{name}.alpha2.{i}"]))
    return x


# Its last step writes the sound as very short spectra: 20 samples, every 5.
_WIDE, _HOP = 20, 5


@cache
def _window() -> mx.array:
    return 0.5 - 0.5 * mx.cos(2 * mx.pi * mx.arange(_WIDE) / _WIDE)


def _spectra(x: mx.array) -> mx.array:
    """(samples,) to (time, how loud and where in its turn)."""
    half = _WIDE // 2
    x = mx.concatenate([x[1 : half + 1][::-1], x, x[-half - 1 : -1][::-1]])
    n = (len(x) - _WIDE) // _HOP + 1
    at = _HOP * mx.arange(n)[:, None] + mx.arange(_WIDE)
    f = mx.fft.rfft(x[at] * _window())
    return mx.concatenate([mx.abs(f), mx.arctan2(mx.imag(f), mx.real(f))], axis=1)


def _unspectra(loud: mx.array, turn: mx.array) -> mx.array:
    parts = mx.fft.irfft(loud * mx.exp(1j * turn), _WIDE) * _window()
    n, each = len(parts), _WIDE // _HOP

    def added(parts: mx.array) -> mx.array:
        parts = parts.reshape(n, each, _HOP)
        pads = [mx.pad(parts[:, i], [(i, each - 1 - i), (0, 0)]) for i in range(each)]
        return mx.add(pads[0] + pads[1], pads[2] + pads[3]).reshape(-1)

    evenly = added(mx.broadcast_to(_window() ** 2, parts.shape))
    half = _WIDE // 2
    return added(parts)[half:-half] / evenly[half:-half]


# ---- all of it ----


@dataclass(frozen=True)
class How:
    """Changes to the voice that leave every sound as clear as it was."""

    speed: float = 1.0
    higher: float = 1.0  # the pitch, times this
    steady: float = 0.0  # 0: as it rises and falls by itself. 1: all on one note


@dataclass(frozen=True)
class Speech:
    """What's to be said, before it's a sound."""

    text: Array  # (frames, 512)
    pitch: Array  # Hz, twice in each frame. Below VOICED there's none
    loud: Array
    style: Array
    starts: tuple[int, ...]  # the frame that each sound begins at. The first is silence


class Kokoro:
    def __init__(self, folder: Path) -> None:
        mx.set_cache_limit(SPARE)
        about = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        self.sounds: Mapping[str, int] = about["vocab"]
        w = _joined(_flat(read(folder / "kokoro-v1_0.pth")))
        self._lstms = {
            name: _Lstm(w, name)
            for name in {n.rsplit(".", 1)[0] for n in w if n.endswith("_hh_l0")}
        }
        self._duration = (
            w["predictor.duration_proj.linear_layer.weight"].T,
            (w["predictor.duration_proj.linear_layer.bias"]),
        )
        self._w = {n: mx.array(self._turned(n, x)) for n, x in w.items()}
        mx.eval(*self._w.values())

    @staticmethod
    def _turned(name: str, x: Array) -> Array:
        """PyTorch has the time last, and MLX the features."""
        if x.ndim != 3:
            return x
        if "alpha" in name:
            return x.transpose(0, 2, 1)
        if ".ups." in name:
            return x.transpose(1, 2, 0)
        return x.transpose(0, 2, 1)

    # ---- the text, how long each sound is, and the pitch ----

    def _read_text(self, ids: mx.array) -> tuple[mx.array, mx.array]:
        w, n = self._w, ids.shape[1]
        x = w["bert.embeddings.word_embeddings.weight"][ids]
        x = x + w["bert.embeddings.position_embeddings.weight"][:n]
        x = x + w["bert.embeddings.token_type_embeddings.weight"][0]

        def norm(name: str, x: mx.array) -> mx.array:
            return _norm(x, w[f"{name}.weight"], w[f"{name}.bias"], 1e-12)

        x = norm("bert.embeddings.LayerNorm", x)
        x = _linear(w, "bert.encoder.embedding_hidden_mapping_in", x)
        layer = "bert.encoder.albert_layer_groups.0.albert_layers.0"
        for _ in range(12):  # the same one each time

            def heads(name: str, x: mx.array = x) -> mx.array:
                y = _linear(w, f"{layer}.attention.{name}", x)
                return y.reshape(1, n, 12, 64).transpose(0, 2, 1, 3)

            y = mx.fast.scaled_dot_product_attention(
                heads("query"), heads("key"), heads("value"), scale=1 / 8
            )
            y = y.transpose(0, 2, 1, 3).reshape(1, n, 768)
            y = _linear(w, f"{layer}.attention.dense", y)
            x = norm(f"{layer}.attention.LayerNorm", x + y)
            y = _linear(w, f"{layer}.ffn", x)
            y = 0.5 * y * (1 + mx.tanh(math.sqrt(2 / math.pi) * (y + 0.044715 * y**3)))
            y = _linear(w, f"{layer}.ffn_output", y)
            x = norm(f"{layer}.full_layer_layer_norm", x + y)
        meant = _linear(w, "bert_encoder", x)

        x = w["text_encoder.embedding.weight"][ids]
        for i in range(3):
            name = f"text_encoder.cnn.{i}"
            x = _conv(w, f"{name}.0", x)
            x = _leaky(_norm(x, w[f"{name}.1.gamma"], w[f"{name}.1.beta"]), 0.2)
        return meant, x

    def _curves(self, x: mx.array, style: mx.array) -> tuple[mx.array, mx.array]:
        def curve(name: str) -> mx.array:
            y = _block(self._w, f"predictor.{name}.0", x, style)
            y = _block(self._w, f"predictor.{name}.1", y, style, wider=True)
            y = _block(self._w, f"predictor.{name}.2", y, style)
            return _conv(self._w, f"predictor.{name}_proj", y)[0, :, 0]

        return curve("F0"), curve("N")

    def plan(self, sounds: str, voice: Array, how: How | None = None) -> Speech:
        """KeyError if there's one that it doesn't know. Its makers' program leaves
        those out without a word."""
        how = how or How()
        if not 0 < len(sounds) <= MOST:
            raise ValueError("nothing to say, or too much at once")
        ids = mx.array([[0, *(self.sounds[x] for x in sounds), 0]])
        both = voice[len(sounds) - 1].reshape(1, 256)
        style, manner = both[:, :128], both[:, 128:]

        meant, letters = (_back(x[0]) for x in self._read_text(ids))
        beside = np.repeat(manner, len(meant), axis=0)
        x = np.concatenate([meant, beside], axis=1)
        for i in (0, 2, 4):
            x = self._lstms[f"predictor.text_encoder.lstms.{i}"](x)
            fc = f"predictor.text_encoder.lstms.{i + 1}"
            y = _back(_linear(self._w, f"{fc}.fc", mx.array(manner)))
            more, plus = np.split(y, 2, axis=1)
            x = x - x.mean(axis=1, keepdims=True)
            x = x / np.sqrt((x**2).mean(axis=1, keepdims=True) + 1e-5)
            x = np.concatenate([(1 + more) * x + plus, beside], axis=1)
        weight, bias = self._duration
        long = _sigmoid(self._lstms["predictor.lstm"](x) @ weight + bias)
        frames: Array = np.round(long.sum(axis=1) / how.speed).astype(int).clip(1)

        x = self._lstms["predictor.shared"](np.repeat(x, frames, axis=0))
        pitch, loud = self._curves(mx.array(x[None]), mx.array(manner))
        mx.eval(pitch, loud)
        text = np.repeat(self._lstms["text_encoder.lstm"](letters), frames, axis=0)
        starts = tuple(int(x) for x in np.cumsum(frames) - frames)
        hz = self._pitch(_back(pitch), how)
        return Speech(text, hz, _back(loud), style, starts)

    @staticmethod
    def _pitch(pitch: Array, how: How) -> Array:
        voiced = pitch > VOICED
        if not voiced.any() or (how.higher == 1 and not how.steady):
            return pitch
        notes = np.log(pitch[voiced])
        middle = notes.mean()
        out = pitch.copy()
        out[voiced] = how.higher * np.exp(middle + (1 - how.steady) * (notes - middle))
        return out

    # ---- the sound ----

    def _draw_sound(
        self, text: Any, pitch: Any, loud: Any, style: Any, chance: Any
    ) -> mx.array:
        w = self._w
        f0 = _conv(w, "decoder.F0_conv", pitch[None, :, None], 2, 1, 1)
        n = _conv(w, "decoder.N_conv", loud[None, :, None], 2, 1, 1)
        x = _block(w, "decoder.encode", mx.concatenate([text, f0, n], 2), style)
        kept = _conv(w, "decoder.asr_res.0", text)
        for i in range(4):
            x = mx.concatenate([x, kept, f0, n], axis=2)
            x = _block(w, f"decoder.decode.{i}", x, style, wider=i == 3)

        source = _spectra(self._hum(pitch, chance))[None]
        g = "decoder.generator"
        for i, (step, wide) in enumerate(((10, 20), (6, 12))):
            hum = _conv(w, f"{g}.noise_convs.{i}", source, *((6, 1, 3), (1,))[i])
            hum = _rings(w, f"{g}.noise_res.{i}", hum, style)
            x = _wider(w, f"{g}.ups.{i}", _leaky(x, 0.1), step, (wide - step) // 2)
            if i:
                x = mx.concatenate([x[:, 1:2], x], axis=1)
            x = x + hum
            rings = [
                _rings(w, f"{g}.resblocks.{3 * i + j}", x, style) for j in range(3)
            ]
            x = (rings[0] + rings[1] + rings[2]) / 3
        x = _conv(w, f"{g}.conv_post", _leaky(x, 0.01))[0]
        half = _WIDE // 2 + 1
        return _unspectra(mx.exp(x[:, :half]), mx.sin(x[:, half:]))

    def _hum(self, pitch: mx.array, chance: mx.array) -> mx.array:
        """The nine lowest notes of a voice at that pitch, and some breath."""
        block = FRAME // 2
        notes = mx.arange(1, 10)
        turns = mx.cumsum((pitch[:, None] * notes / RATE) % 1, axis=0) * block
        # Between the middles of the blocks, in a straight line.
        n = len(pitch)
        at = (mx.arange(n * block) + 0.5) / block - 0.5
        at = mx.clip(at, 0, n - 1)
        low = mx.floor(at).astype(mx.int32)
        high = mx.minimum(low + 1, n - 1)
        part = (at - low)[:, None]
        waves = mx.sin(2 * mx.pi * (turns[low] * (1 - part) + turns[high] * part))
        voiced = mx.repeat(pitch > VOICED, block)[:, None]
        breath = mx.random.normal(waves.shape, key=chance)
        waves = 0.1 * waves * voiced + breath * mx.where(voiced, 0.003, 0.1 / 3)
        return mx.tanh(_linear(self._w, "decoder.generator.m_source.l_linear", waves))[
            :, 0
        ]

    def sound(
        self, speech: Speech, first: int = 0, last: int | None = None, seed: int = 0
    ) -> Array:
        """All of it, or from one frame to another. The breath in it is by chance, and
        the same `seed` gives the same."""
        part = slice(first, last)
        twice = slice(2 * first, None if last is None else 2 * last)
        x = self._draw_sound(
            mx.array(speech.text[None, part]),
            mx.array(speech.pitch[twice]),
            mx.array(speech.loud[twice]),
            mx.array(speech.style),
            mx.random.key(seed),
        )
        return np.array(x)


def blend(voices: Sequence[tuple[Array, float]]) -> Array:
    """A voice between others, so that it's nobody's."""
    every = sum(part for _, part in voices)
    return np.float32(1 / every) * sum(
        (np.float32(part) * v for v, part in voices), np.zeros((1, 1, 1), np.float32)
    )


def voice(path: Path) -> Array:
    """(how many sounds, 1, 256)"""
    return read(path)


Drawn = Callable[[Speech], Array]
