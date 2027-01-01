"""The two models behind faces.py. Both run here, and need no network.

    find = load(folder)         # from `pixi run interface-fetch --faces`
    find(picture)               # [Face(...)], the surest first

    Finder      where are the faces, and their eyes, nose and mouth?    YuNet
    Knower      the numbers of one that has been put straight           AuraFace

What each is, and its licence: interface/README.md, "Faces".
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime
from PIL import Image

from robin.interface.faces import Look
from robin.interface.learnt import Numbers

FOLDER = Path("~/.cache/robin/faces")  # where `pixi run interface-fetch` puts them
THREADS = 4
FACE = 0.6  # how sure that it's a face at all
LONGEST = 1024, 400  # pixels. YuNet misses a face that's too big, so then smaller
SAME = 0.3  # two boxes that share this much are one face
SIDE = 112  # pixels: the face that AuraFace is given
# Where in it the eyes, the nose and the corners of the mouth have to be. As in ArcFace.
SPOTS = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ]
)
type Array = np.ndarray[Any, np.dtype[Any]]


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    width: float
    height: float


@dataclass(frozen=True)
class Found:
    sure: float
    box: Box
    spots: Array = field(repr=False)  # five places


@dataclass(frozen=True)
class Face:
    box: Box
    numbers: Numbers = field(repr=False)


def shared(a: Box, b: Box) -> float:
    """How much of the two is the same place, from 0 to 1."""
    width = min(a.left + a.width, b.left + b.width) - max(a.left, b.left)
    height = min(a.top + a.height, b.top + b.height) - max(a.top, b.top)
    both = max(width, 0) * max(height, 0)
    return both / (a.width * a.height + b.width * b.height - both)


def _session(path: Path, providers: Sequence[str]) -> Any:
    options: Any = onnxruntime.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.log_severity_level = 3  # or it warns about AuraFace's every layer
    return onnxruntime.InferenceSession(str(path), options, providers=list(providers))


def read(out: Mapping[str, Array], columns: Mapping[int, int]) -> list[Found]:
    """What YuNet said. It looks at a grid of places, 8, 16 and 32 pixels apart, and
    says for each whether a face is there. `columns`: how many places in a row."""
    found: list[Found] = []
    for step, across in columns.items():
        kinds = ("cls", "obj", "bbox", "kps")
        face, thing, box, spots = (out[f"{x}_{step}"][0] for x in kinds)
        sure = np.sqrt(np.clip(face[:, 0], 0, 1) * np.clip(thing[:, 0], 0, 1))
        for i in np.flatnonzero(sure >= FACE):
            at = np.array([i % across, i // across], float)
            x, y = (at + box[i, :2]) * step
            w, h = np.exp(box[i, 2:]) * step
            where = Box(float(x - w / 2), float(y - h / 2), float(w), float(h))
            five = (spots[i].reshape(5, 2) + at) * step
            found.append(Found(float(sure[i]), where, five))
    kept: list[Found] = []
    for f in sorted(found, key=lambda f: -f.sure):
        if all(shared(f.box, k.box) < SAME for k in kept):
            kept.append(f)
    return kept


class Finder:
    def __init__(self, path: Path) -> None:
        self._session = _session(path, ["CPUExecutionProvider"])
        self._names = [x.name for x in self._session.get_outputs()]

    def __call__(self, picture: Image.Image) -> list[Found]:
        for longest in LONGEST:
            if found := self._look(picture, longest):
                return found
        return []

    def _look(self, picture: Image.Image, longest: int) -> list[Found]:
        k = min(1.0, longest / max(picture.size))
        size = max(1, round(picture.width * k)), max(1, round(picture.height * k))
        small = np.asarray(picture.convert("RGB").resize(size))
        high, wide = (math.ceil(x / 32) * 32 for x in small.shape[:2])
        full = np.zeros((high, wide, 3), np.float32)
        full[: small.shape[0], : small.shape[1]] = small[:, :, ::-1]  # blue first
        out = self._session.run(None, {"input": full.transpose(2, 0, 1)[None]})
        named = dict(zip(self._names, out, strict=True))
        return [
            _bigger(f, 1 / k) for f in read(named, {s: wide // s for s in (8, 16, 32)})
        ]


def _bigger(f: Found, k: float) -> Found:
    b = f.box
    box = Box(b.left * k, b.top * k, b.width * k, b.height * k)
    return Found(f.sure, box, f.spots * k)


def straight(picture: Image.Image, spots: Array) -> Array:
    """The face, turned and scaled so that its spots are nearest to where they have to
    be. It isn't stretched: that would make it somebody else's."""
    middle, wanted = spots.mean(axis=0), SPOTS.mean(axis=0)
    a, b = spots - middle, SPOTS - wanted
    turn = (a[:, 0] - 1j * a[:, 1]) @ (b[:, 0] + 1j * b[:, 1]) / (a**2).sum()
    back = np.linalg.inv([[turn.real, -turn.imag], [turn.imag, turn.real]])
    # A much bigger picture is made smaller first, or it would only be sampled.
    fewer = max(1, int(1 / abs(turn) / 1.5))
    small = picture.convert("RGB").reduce(fewer)
    how = np.c_[back, middle - back @ wanted] / fewer
    size, how = (SIDE, SIDE), tuple(how.ravel().tolist())
    kind, smooth = Image.Transform.AFFINE, Image.Resampling.BILINEAR
    return np.asarray(small.transform(size, kind, how, smooth))


class Knower:
    def __init__(self, path: Path) -> None:
        # On the Mac's own chip for models it takes a few ms, and on the processor 100.
        self._run = _session(
            path, ["CoreMLExecutionProvider", "CPUExecutionProvider"]
        ).run

    def __call__(self, face: Array) -> Look:
        x = (face.astype(np.float32).transpose(2, 0, 1)[None] - 127.5) / 127.5
        numbers: Numbers = self._run(None, {"data": x})[0][0]
        strength = float(np.linalg.norm(numbers))
        return Look(numbers / strength, strength)


class Faces:
    def __init__(self, find: Finder, know: Knower) -> None:
        self._find, self._know = find, know

    def __call__(self, picture: Image.Image) -> list[Face]:
        found = self._find(picture)
        return [
            Face(f.box, self._know(straight(picture, f.spots)).numbers) for f in found
        ]


def load(folder: Path) -> Faces:
    return Faces(Finder(folder / "yunet.onnx"), Knower(folder / "auraface.onnx"))
