"""Changes values in a TOML file and leaves everything else as it was typed: comments,
spaces, order, and the kind of line ending.

    text = put(text, {("caps", "day"): "2.00"})     # or CantEdit

It finds where each value is written, puts the new one there, and then reads the result:
only those values may have changed. A file may be written in some way that it can't
follow, such as a table on one line. Then nothing is changed, and a person has to do it.
"""

import re
import tomllib
from collections.abc import Mapping, Sequence
from typing import Any, cast

type Path = tuple[str, ...]  # a value's tables, and its own name

_STRING = (
    r'"""(?:\\.|[^\\])*?"""(?:"{0,2})'
    r"|'''.*?'''(?:'{0,2})"
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'[^'\n]*'"
)
_COMMENT = r"#[^\n]*"
_NAME = r"""(?:[A-Za-z0-9_-]+|"(?:\\.|[^"\\\n])*"|'[^'\n]*')"""
_NAMES = rf"{_NAME}(?:[ \t]*\.[ \t]*{_NAME})*"
_BLANK = re.compile(rf"(?:\s|{_COMMENT})*")
_HEADER = re.compile(rf"\[(\[?)[ \t]*({_NAMES})[ \t]*\]\]?")
_FIELD = re.compile(rf"({_NAMES})[ \t]*=[ \t]*")
_WHOLE_STRING = re.compile(_STRING, re.DOTALL)
_PIECE = re.compile(rf"({_STRING})|({_COMMENT})|([\[{{])|([\]}}])|.", re.DOTALL)
_PLAIN = re.compile(r"[^#\r\n]+")  # a number, a date, true or false


class CantEdit(Exception):
    """Its text is for whoever wanted it changed, and has nothing of the file in it."""

    def __init__(self) -> None:
        super().__init__("it's written in a way that this program can't change safely")


def words(items: Sequence[str]) -> str:
    """A list of words as TOML. CantEdit, if one has a letter in it that nobody can see,
    because that may need writing in some other way."""
    if not all(x.isprintable() for x in items):
        raise CantEdit
    quoted = (x.replace("\\", "\\\\").replace('"', '\\"') for x in items)
    return f"[{', '.join(f'"{x}"' for x in quoted)}]"


def put(text: str, values: Mapping[Path, str]) -> str:
    """Each value is given as it's to be written."""
    wanted = tomllib.loads(text)
    places = _places(text)
    changes: list[tuple[int, int, str]] = []
    for path, value in values.items():
        if path not in places:
            raise CantEdit
        start, end = places[path]
        *tables, name = path
        table = wanted
        for x in tables:
            table = cast(dict[str, Any], table[x])
        table[name] = tomllib.loads(f"x = {value}")["x"]
        changes.append((start, end, _with_comments(text[start:end], value, text)))
    for start, end, value in sorted(changes, reverse=True):  # the last first
        text = text[:start] + value + text[end:]
    try:
        good = tomllib.loads(text) == wanted
    except tomllib.TOMLDecodeError:
        good = False
    if not good:
        raise CantEdit
    return text


def _with_comments(old: str, new: str, text: str) -> str:
    """The new value, with whatever comments there were inside the old one: a list may
    be spread over several lines."""
    if not old.startswith("["):
        return new
    comments = [m[2] for m in _PIECE.finditer(old) if m[2]]
    if not comments:
        return new
    line = "\r\n" if "\r\n" in text else "\n"
    said = f"{line}    ".join(x.rstrip() for x in comments)
    return f"{new.removesuffix(']')}  {said}{line}]"


def _places(text: str) -> dict[Path, tuple[int, int]]:
    """Each value that's a line of its own, and where it begins and ends. One in a list
    of tables, [[like this]], has a name that nobody can ask for."""
    found: dict[Path, tuple[int, int]] = {}
    table: Path = ()
    at = _after(_BLANK.match(text))
    while at < len(text):
        if header := _HEADER.match(text, at):
            many, names = header.groups()
            table = ("", *_names(names)) if many else _names(names)
            at = header.end()
        else:
            field = _FIELD.match(text, at)
            start = _after(field)
            assert field is not None
            at = _end(text, start)
            found[*table, *_names(field[1])] = start, at
        at = _after(_BLANK.match(text, at))
    return found


def _after(found: re.Match[str] | None) -> int:
    if found is None:
        raise CantEdit
    return found.end()


def _names(dotted: str) -> Path:
    """Of a table or a field, whichever way they're quoted."""
    found: list[str] = []
    data: Any = tomllib.loads(f"{dotted} = 0")
    while isinstance(data, dict):
        [(name, data)] = cast(dict[str, Any], data).items()
        found.append(name)
    return tuple(found)


def _end(text: str, start: int) -> int:
    """Where the value that begins there ends."""
    if text[start : start + 1] not in ("[", "{"):
        if string := _WHOLE_STRING.match(text, start):
            return string.end()
        plain = _after(_PLAIN.match(text, start))
        return start + len(text[start:plain].rstrip())
    depth = 0
    for piece in _PIECE.finditer(text, start):
        depth += bool(piece[3]) - bool(piece[4])
        if not depth:
            return piece.end()
    raise CantEdit
