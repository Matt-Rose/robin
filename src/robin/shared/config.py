"""~/.config/robin/agent.toml: where the private folder and the keys are.

    folder = "~/somewhere/private"
    key = "~/.config/robin/agent.key"
    testing_key = "~/.config/robin/testing.key"
    copies = "~/somewhere/copies"       # only if there are to be any outside this Mac
    copies_key = "~/.config/robin/backup.key"       # and then what they're sealed with

A key file holds one key and nothing else, and only its owner may read it. Nothing here
ever shows a key, or says anything about one but which file is wrong.
"""

import os
import stat
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG = Path("~/.config/robin/agent.toml")
FIELDS = ("folder", "key", "testing_key")
COPIES = ("copies", "copies_key")  # these may be left out, but only both


class BadConfig(Exception):
    """Its text is for whoever started the program."""


class Key:
    """One that can't be printed or logged by accident."""

    def __init__(self, text: str) -> None:
        self._text = text

    def __repr__(self) -> str:
        return "Key(hidden)"

    def reveal(self) -> str:
        """For the client that sends it, or what seals the copies, and nobody else."""
        return self._text


@dataclass(frozen=True)
class Copies:
    """Of his record, outside this Mac. There's never a folder without a key."""

    folder: Path
    key: Path


@dataclass(frozen=True)
class Config:
    folder: Path
    key: Path
    testing_key: Path
    copies: Copies | None = None  # where his record is copied to each night


def load_config(path: Path = CONFIG) -> Config:
    path = path.expanduser()
    try:
        data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadConfig(
            f"{path} is missing. It needs three lines, each a path in quotes: "
            f"{', '.join(FIELDS)}"
        ) from None
    except OSError, UnicodeError:
        raise BadConfig(f"{path} can't be read") from None
    except tomllib.TOMLDecodeError as e:
        raise BadConfig(f"{path}, line {e.lineno}: this isn't TOML") from None
    unknown = [name for name in data if name not in (*FIELDS, *COPIES)]
    if unknown:
        raise BadConfig(f"{path}: there's no such field as {unknown[0]}")
    copied = COPIES if data.keys() & {*COPIES} else ()
    for name in (*FIELDS, *copied):
        if not isinstance(data.get(name), str) or not data[name]:
            raise BadConfig(f"{path}: {name} must be a path in quotes")
    where = {name: Path(x).expanduser() for name, x in data.items()}
    copies = Copies(*(where.pop(name) for name in copied)) if copied else None
    return Config(**where, copies=copies)


def load_key(path: Path) -> Key:
    try:
        # Asked about the open file, so that it can't be swapped in between.
        with path.open(encoding="utf-8") as f:
            about = os.fstat(f.fileno())
            text = f.read(10_000).strip()
    except FileNotFoundError:
        raise BadConfig(f"the key file {path} is missing") from None
    except OSError, UnicodeError:
        raise BadConfig(f"the key file {path} can't be read") from None
    if about.st_uid != os.getuid():
        raise BadConfig(f"the key file {path} belongs to somebody else")
    if stat.S_IMODE(about.st_mode) & 0o077:
        raise BadConfig(f"others can read the key file {path}. Run: chmod 600 {path}")
    if len(text.split()) != 1 or not (text.isascii() and text.isprintable()):
        raise BadConfig(f"the key file {path} must hold one key and nothing else")
    return Key(text)
