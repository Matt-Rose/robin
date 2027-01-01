"""The four models that he hears with. All of them run here, on the processor.

    Speech      is there a voice in this 32 ms?             Silero VAD
    Text        what did they say?                          Parakeet, by sherpa-onnx
    Whole       could a sentence end after these words?     SmolLM2
    Likeness    what does this voice sound like?            ResNet293, by WeSpeaker

    models = load(names)        # their files come from `pixi run interface-fetch`

`hearing.py` decides what to do with what they say, and never imports this file, so its
tests need no models. What each is, and its licence: interface/README.md, "Hearing".
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime
import sherpa_onnx

from robin.body.wire import RATE
from robin.interface.hearing import MODELS, Models, Samples
from robin.interface.learnt import Numbers

LOUD = 0.5  # what the loudest sample is brought up to, before it's turned into text
MOST_GAIN = 30.0  # but by no more than this, or a quiet room's hiss becomes speech
HINT = 2.0  # how strongly he expects the names. At 5 he hears them everywhere
# How many ways of writing it down he follows at once. With 4, the usual, "nothing was
# said" won now and then when several people talked, and he lost seconds of it.
WIDTH = 1
# Parakeet mishears a short word with hardly any quiet around it. "Stop" became
# "stock" too often. So a short sound gets this much more, before and after.
SHORT = 2.0  # s
ROOM = 0.7, 0.8  # s
THREADS = 4  # for the two big ones. An M4 has that many quick cores


def _session(path: Path, threads: int = 1) -> Any:
    options: Any = onnxruntime.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    return onnxruntime.InferenceSession(
        str(path), options, providers=["CPUExecutionProvider"]
    )


class Speech:
    CONTEXT = 64  # samples of the step before, that it wants to see again

    def __init__(self, path: Path) -> None:
        self._run = _session(path).run
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), np.float32)
        self._before = np.zeros(self.CONTEXT, np.float32)

    def __call__(self, step: Samples) -> float:
        given = {
            "input": np.concatenate([self._before, step])[None],
            "state": self._state,
            "sr": np.array(RATE, np.int64),
        }
        sure, self._state = self._run(None, given)
        self._before = step[-self.CONTEXT :]
        return float(sure[0, 0])


def roomy(sound: Samples) -> Samples:
    """With more quiet around it, if it's short."""
    if len(sound) >= SHORT * RATE:
        return sound
    return np.pad(sound, (round(ROOM[0] * RATE), round(ROOM[1] * RATE)))


class Text:
    def __init__(self, folder: Path, names: Sequence[str]) -> None:
        """`names` are the ones that he may hear."""
        self._hints = "/".join(names) or None
        self._model: Any = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"),
            tokens=str(folder / "tokens.txt"),
            bpe_vocab=str(folder / "bpe.vocab"),
            modeling_unit="bpe",
            model_type="nemo_transducer",
            decoding_method="modified_beam_search",  # the only one that takes hints
            hotwords_score=HINT,
            max_active_paths=WIDTH,
            num_threads=THREADS,
        )

    def __call__(self, sound: Samples) -> str:
        peak = float(np.abs(sound).max(initial=0))
        gain = min(LOUD / peak, MOST_GAIN) if peak else 1
        stream = self._model.create_stream(self._hints)
        stream.accept_waveform(RATE, roomy(sound * gain))
        self._model.decode_stream(stream)
        return stream.result.text.strip()


class Tokens:
    """Words into the numbers that SmolLM2 knows them by: byte pairs, as in GPT-2. Here,
    because the usual library brings another with it that talks to a service."""

    WORD = re.compile(r"'(?:s|t|re|ve|m|ll|d)| ?[^\W\d_]+|\d| (?=\d)| ?[^\s\w]+|\s+|_")

    def __init__(self, path: Path) -> None:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        self.numbers: dict[str, int] = data["model"]["vocab"]
        self.marks = {x["content"]: x["id"] for x in data["added_tokens"]}
        self._order = {
            tuple(pair.split(" ")): i for i, pair in enumerate(data["model"]["merges"])
        }
        plain = [*range(33, 127), *range(161, 173), *range(174, 256)]
        rest = [x for x in range(256) if x not in plain]
        self._letters = {x: chr(x) for x in plain}
        self._letters |= {x: chr(256 + i) for i, x in enumerate(rest)}

    def of(self, text: str) -> list[int]:
        found: list[int] = []
        for word in self.WORD.findall(text):
            parts = [self._letters[x] for x in word.encode()]
            while len(parts) > 1:
                pairs = list(zip(parts, parts[1:], strict=False))
                order = [self._order.get(p, len(self._order)) for p in pairs]
                first = min(order)
                if first == len(self._order):
                    break
                i = order.index(first)
                parts[i : i + 2] = [parts[i] + parts[i + 1]]
            found += [self.numbers[p] for p in parts]
        return found


class Whole:
    """The words without their last full stop, to a small language model: how likely is
    it that the next thing is a full stop, or the end?"""

    MOST = 60  # words that it's shown, the last ones. It takes 14 ms for ten
    ENDING = re.compile(r"\u0120?[.?!]+[\"')]*\u010a*|\u010a+")  # a space, a new line

    def __init__(self, model: Path, tokens: Path) -> None:
        session = _session(model, THREADS)
        self._run = session.run
        self._tokens = Tokens(tokens)
        marks, numbers = self._tokens.marks, self._tokens.numbers
        self._start = [marks["<|im_start|>"], *self._tokens.of("user\n")]
        self._endings = [n for x, n in numbers.items() if self.ENDING.fullmatch(x)]
        self._endings += [marks["<|im_end|>"], marks["<|endoftext|>"]]
        self._nothing_before = {
            x.name: np.zeros((1, x.shape[1], 0, x.shape[3]), np.float32)
            for x in session.get_inputs()
            if x.name.startswith("past_key_values")
        }

    def __call__(self, words: str) -> float:
        words = " ".join(words.split()[-self.MOST :]).rstrip(" .,?!")
        if not words:
            return 0
        ids = np.array([[*self._start, *self._tokens.of(words)]], np.int64)
        given = {
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "position_ids": np.arange(ids.shape[1])[None],
        }
        [scores] = self._run(["logits"], given | self._nothing_before)
        last = scores[0, -1].astype(np.float64)
        chances = np.exp(last - last.max())
        return float(chances[self._endings].sum() / chances.sum())


class Likeness:
    """0.2 s for 3 s of voice, so ahead.py doesn't wait to be asked."""

    def __init__(self, path: Path) -> None:
        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(path))
        self._model: Any = sherpa_onnx.SpeakerEmbeddingExtractor(config)

    def __call__(self, sound: Samples) -> Numbers:
        stream = self._model.create_stream()
        stream.accept_waveform(RATE, sound)
        stream.input_finished()
        numbers = np.array(self._model.compute(stream), np.float32)
        return numbers / np.linalg.norm(numbers)


def load(names: Sequence[str], folder: Path = MODELS) -> Models:
    folder = folder.expanduser()
    speech = Speech(folder / "silero_vad.onnx")
    return Models(
        speech=speech,
        forget=speech.reset,
        text=Text(folder, names),
        whole=Whole(folder / "smollm2-int8.onnx", folder / "smollm2-tokenizer.json"),
        voice=Likeness(folder / "resnet293.onnx"),
    )
