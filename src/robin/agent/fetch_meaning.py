"""Fetches the model that he looks things up with, once: 90 MB, into
~/.cache/robin/meaning. After that he needs no network for it, and nothing that he looks
up ever leaves this Mac. Without it he looks things up by their words alone.

    pixi run agent-fetch

It's one version of sentence-transformers/all-MiniLM-L6-v2 (Apache 2.0), from its own
makers' page, and is refused unless its SHA-256 is the one in meaning.py.
"""

import hashlib
import sys
import urllib.request
from collections.abc import Callable, Mapping
from contextlib import closing
from pathlib import Path
from typing import IO, Any

from robin.agent.meaning import FOLDER, MODEL, SHA256, WORDS

FROM = (
    "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2"
    "/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
)
URLS = {MODEL: f"{FROM}/onnx/model.onnx", WORDS: f"{FROM}/vocab.txt"}
PIECE = 1 << 20  # bytes

type Open = Callable[[str], IO[bytes]]


class Refused(Exception):
    """What came isn't what's written here."""


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(
    folder: Path, get: Open, say: Callable[[str], None], known: Mapping[str, str]
) -> None:
    """Each that isn't there yet, or isn't right. It has its own name only once it has
    all come and is the right one."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, sha256 in known.items():
        path = folder / name
        if path.exists() and _sha256(path) == sha256:
            say(f"{name}: here already")
            continue
        path.unlink(missing_ok=True)
        part = folder / f"{name}.part"
        try:
            with closing(get(URLS[name])) as came, part.open("wb") as f:
                while some := came.read(PIECE):
                    f.write(some)
            if _sha256(part) != sha256:
                raise Refused(name)
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
        say(f"{name}: fetched")


def _open(url: str) -> Any:
    return urllib.request.urlopen(url, timeout=60)


def main() -> None:
    try:
        fetch(FOLDER.expanduser(), _open, print, SHA256)
    except Refused as e:
        sys.exit(f"{e} isn't the file that it should be, so it was thrown away.")
    except OSError as e:
        sys.exit(f"It couldn't be fetched: {e}")


if __name__ == "__main__":
    main()
