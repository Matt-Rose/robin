"""Fetches the files of the models that he hears with, once. After that he needs no
network for them. About 800 MB, into ~/.cache/robin/hearing.

    pixi run agent-fetch

Each is one version from its usual home, and is refused unless its SHA-256 is the one
written here. What each is, and its licence: agent/README.md, "Hearing".
"""

import hashlib
import sys
import urllib.request
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from robin.agent.hearing import MODELS

HUGGING = "https://huggingface.co"
PARAKEET = (
    f"{HUGGING}/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
    "/resolve/c71fb9dd741f3f98f5149db796c59affd29341f3"
)
SMOL = (
    f"{HUGGING}/HuggingFaceTB/SmolLM2-135M-Instruct"
    "/resolve/12fd25f77366fa6b3b4b768ec3050bf629380bac"
)
SILERO = "https://raw.githubusercontent.com/snakers4/silero-vad/v6.3/src/silero_vad"


@dataclass(frozen=True)
class File:
    name: str
    url: str
    sha256: str


FILES = (
    File(
        "encoder.int8.onnx",
        f"{PARAKEET}/encoder.int8.onnx",
        "928beda4b0aeebed5f577a60d7047a798228073fc3d32782ed3e7526f5760353",
    ),
    File(
        "decoder.int8.onnx",
        f"{PARAKEET}/decoder.int8.onnx",
        "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41",
    ),
    File(
        "joiner.int8.onnx",
        f"{PARAKEET}/joiner.int8.onnx",
        "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428",
    ),
    File(
        "tokens.txt",
        f"{PARAKEET}/tokens.txt",
        "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d",
    ),
    File(
        "bpe.vocab",
        f"{PARAKEET}/bpe.vocab",
        "23286427234a08393da0a6511bbccaf8edab3dc77378279d8b129137a235dbbb",
    ),
    File(
        "silero_vad.onnx",
        f"{SILERO}/data/silero_vad.onnx",
        "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
    ),
    File(
        "smollm2-int8.onnx",
        f"{SMOL}/onnx/model_int8.onnx",
        "a7c33f9ef85d06734cc9d1f943f7e2ba57c77e769df727f4d3e217d9f672b0cc",
    ),
    File(
        "smollm2-tokenizer.json",
        f"{SMOL}/tokenizer.json",
        "9ca9acddb6525a194ec8ac7a87f24fbba7232a9a15ffa1af0c1224fcd888e47c",
    ),
)


class Wrong(Exception):
    """What came isn't the file that was tried here."""


def _sum(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _open(url: str) -> IO[bytes]:
    answer: Any = urllib.request.urlopen(url, timeout=60)
    return answer


def fetch(
    folder: Path,
    files: Sequence[File] = FILES,
    open_url: Callable[[str], IO[bytes]] = _open,
    say: Callable[[str], None] = print,
) -> None:
    """All of them, there and right. One that's there already is checked again. One that
    isn't right never gets its name, so nothing can load it."""
    folder.mkdir(parents=True, exist_ok=True)
    for file in files:
        path = folder / file.name
        if path.exists() and _sum(path) == file.sha256:
            say(f"{file.name}: here already")
            continue
        path.unlink(missing_ok=True)
        part = folder / f"{file.name}.part"
        try:
            with closing(open_url(file.url)) as come, part.open("wb") as f:
                while data := come.read(1 << 20):
                    f.write(data)
            if _sum(part) != file.sha256:
                raise Wrong(f"{file.name} isn't the file that it should be")
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
        say(f"{file.name}: fetched")


def main() -> None:
    try:
        fetch(MODELS.expanduser())
    except (OSError, Wrong) as e:
        sys.exit(f"Not all of them came: {e}. Run it again.")


if __name__ == "__main__":
    main()
