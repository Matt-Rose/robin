"""What a sentence means, as a row of numbers: two that mean nearly the same come out
nearly the same, whatever words are in them. It runs on this Mac, and asks nobody.

    meaning = load()                # None: its files aren't there. pixi run agent-fetch
    rows = meaning.of(["Nell has a rat.", "Who's got a pet?"])  # each of length 1
    alike = rows @ rows.T           # 1 is the same, and 0 is nothing to do with it

The model is all-MiniLM-L6-v2, and only data. It's refused unless it's the very file
that is written here. What it finds that the words don't: agent/README.md, "Looking
things up".
"""

import hashlib
import re
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol, cast

import numpy as np
from numpy.typing import NDArray

type Rows = NDArray[np.float32]

FOLDER = Path("~/.cache/robin/meaning")
NAME = "all-MiniLM-L6-v2"
SIZE = 384  # numbers in a row
MODEL, WORDS = "model.onnx", "vocab.txt"
SHA256 = {
    MODEL: "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    WORDS: "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}
LONGEST = 256  # pieces of words, of one text. The rest isn't looked at
AT_ONCE = 32  # texts
_CJK = re.compile("([\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f])")


class Meaning(Protocol):
    @property
    def name(self) -> str:
        """Which one it is. What another one made of a text is no good to this one."""
        ...

    def of(self, texts: Sequence[str]) -> Rows: ...


class WrongFile(Exception):
    """It isn't the one that's written here."""


def load(folder: Path = FOLDER) -> Meaning | None:
    """None: it isn't on this Mac. It may raise whatever there is, if the files can't be
    read, or if what runs the model is broken. He can do without it, so catch that."""
    files: dict[str, bytes] = {}
    for name, sha256 in SHA256.items():
        try:
            files[name] = (folder.expanduser() / name).read_bytes()
        except FileNotFoundError:
            return None
        if hashlib.sha256(files[name]).hexdigest() != sha256:
            raise WrongFile(name)
    return Model(files[MODEL], files[WORDS].decode("utf-8"))


def middle(rows: Rows) -> Rows:
    """One row, for several ways to say a thing."""
    row = rows.sum(0)
    return row / np.linalg.norm(row)


def pieces(text: str, known: Mapping[str, int]) -> list[int]:
    """The text as BERT's word list has it, without capitals and accents: whole words,
    or the longest pieces of them that are in the list."""
    apart = unicodedata.normalize("NFD", text.lower())
    plain = "".join(
        " " if c.isspace() else c
        for c in apart
        if c.isspace() or unicodedata.category(c) not in ("Mn", "Cc", "Cf")
    )
    found = [known["[CLS]"]]
    for word in _words(_CJK.sub(r" \1 ", plain)):
        found += _in_pieces(word, known)
        if len(found) >= LONGEST:
            break
    return [*found[: LONGEST - 1], known["[SEP]"]]


def _words(text: str) -> list[str]:
    """Every mark is a word of its own."""
    words: list[str] = []
    for run in text.split():
        word = ""
        for c in run:
            if _is_mark(c):
                words += [word, c] if word else [c]
                word = ""
            else:
                word += c
        if word:
            words.append(word)
    return words


def _is_mark(c: str) -> bool:
    if c.isascii():
        return c.isprintable() and not c.isalnum() and c != " "
    return unicodedata.category(c).startswith("P")


def _in_pieces(word: str, known: Mapping[str, int]) -> list[int]:
    found: list[int] = []
    start = 0
    while start < len(word) <= 100:
        for end in range(len(word), start, -1):
            piece = known.get(("##" if start else "") + word[start:end])
            if piece is not None:
                found.append(piece)
                start = end
                break
        else:
            return [known["[UNK]"]]
    return found or [known["[UNK]"]]


class Model:
    name = NAME

    def __init__(self, model: bytes, words: str) -> None:
        import onnxruntime as ort  # here, so that he starts without it if it's broken

        self._known = {w: i for i, w in enumerate(words.splitlines())}
        how = cast(Any, ort.SessionOptions())
        how.intra_op_num_threads = 2
        how.log_severity_level = 3
        self._model = cast(
            Any, ort.InferenceSession(model, how, providers=["CPUExecutionProvider"])
        )

    def of(self, texts: Sequence[str]) -> Rows:
        """Those of about the same length go together, which is sooner done."""
        each = [pieces(t, self._known) for t in texts]
        rows = np.zeros((len(each), SIZE), np.float32)
        order = sorted(range(len(each)), key=lambda i: len(each[i]))
        for start in range(0, len(order), AT_ONCE):
            some = order[start : start + AT_ONCE]
            rows[some] = self._some([each[i] for i in some])
        return rows

    def _some(self, each: Sequence[Sequence[int]]) -> Rows:
        ids = np.zeros((len(each), max(map(len, each))), np.int64)
        there = np.zeros_like(ids)
        for i, x in enumerate(each):
            ids[i, : len(x)] = x
            there[i, : len(x)] = 1
        given = {
            "input_ids": ids,
            "attention_mask": there,
            "token_type_ids": np.zeros_like(ids),
        }
        out: Rows = self._model.run(None, given)[0]
        rows = (out * there[:, :, None]).sum(1)
        long = np.linalg.norm(rows, axis=1, keepdims=True)
        return (rows / long).astype(np.float32)
