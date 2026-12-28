"""The private folder: what he's like, and whom he lives with. Version 1 of its layout.

    home = load(folder)     # or Refused, which says every file and field that's wrong
    home = load(folder, {SETTINGS: text})   # as it would be with that in the file

It never fills in for something that's missing, because a typing mistake must never
quietly turn a rule off. What it says about a mistake names the file and the field, and
never what's in them. Design: agent/README.md, "The private folder".
"""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import time
from pathlib import Path
from typing import Any, cast

from robin.between import Called, Line, spoken
from robin.body.wire import HEADER, VERSION, BadMessage, Decoder, Look

LAYOUT = 1
RATINGS = {"U": 0, "PG": 1, "12": 2, "12A": 2, "15": 3, "18": 4}  # strictest first
NIGHT = time(3)  # quiet, whatever the family's hours are
PEOPLE, SETTINGS = "people.toml", "settings.toml"
ALWAYS = ("listening", "thinking", "speaking")  # looks that the program itself uses
NAME = re.compile(r"[a-z][a-z0-9_-]*")
LEVELS = (1, 3)  # of what people say: agent/README.md, "The check before he speaks"


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    sounds: str  # how it's said, in the phonetic alphabet
    near_misses: tuple[str, ...]  # what it may be misheard as
    adult: bool
    youngest: bool
    rating: str  # "": none, for adults only
    viewing: str  # notes to go with it


@dataclass(frozen=True)
class Quiet:
    start: time
    end: time

    def now(self, t: time) -> bool:
        if self.start < self.end:
            return self.start <= t < self.end
        return t >= self.start or t < self.end


@dataclass(frozen=True)
class Screen:
    """A television, say, as directions from where he usually stands, in degrees."""

    name: str
    left: float
    right: float
    top: float
    bottom: float


@dataclass(frozen=True)
class Settings:
    commissioned: bool  # until then he never starts by himself
    months_kept: int
    goodbye: tuple[str, ...]  # words that end a conversation
    quiet: Quiet
    level: int  # that sends the adults a message
    to: tuple[str, ...]  # their ids
    day: float  # dollars
    month: float
    screens: tuple[Screen, ...]


@dataclass(frozen=True)
class Home:
    character: str
    about: str  # the people, in prose
    people: tuple[Person, ...]
    settings: Settings
    looks: Mapping[str, Look]
    lines: Mapping[Line, str]

    @property
    def youngest(self) -> Person:
        return next(p for p in self.people if p.youngest)

    @property
    def names(self) -> tuple[Called, ...]:
        """All that the interface is told of them."""
        return tuple(Called(p.name, p.sounds, p.near_misses) for p in self.people)


@dataclass(frozen=True)
class Problem:
    file: str
    field: str  # "" is the whole file
    why: str

    def __str__(self) -> str:
        return f"{self.file}{': ' * bool(self.field)}{self.field}: {self.why}"


class Refused(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(f"{len(problems)} problems")
        self.problems = problems


type Instead = Mapping[
    str, str
]  # what's in a file of that name, whatever the disk says


class Table:
    """Part of a file. Each field is asked for once. Any left over isn't one we know."""

    def __init__(self, file: str, where: str, data: Any, found: list[Problem]) -> None:
        self._file, self._where, self._found = file, where, found
        self._data: dict[str, Any] = {}
        if isinstance(data, dict):
            self._data = dict(data)  # pyright: ignore[reportUnknownArgumentType]
        else:
            self.wrong("", "it must be a table")

    def wrong(self, name: str, why: str) -> None:
        path = ".".join(x for x in (self._where, name) if x)
        self._found.append(Problem(self._file, path, why))

    def take(self, name: str) -> Any:
        if name not in self._data:
            self.wrong(name, "it's missing")
        return self._data.pop(name, None)

    def has(self, name: str) -> bool:
        return name in self._data

    def names(self) -> list[str]:
        return list(self._data)

    def text(self, name: str) -> str:
        x = self.take(name)
        if x is not None and (not isinstance(x, str) or not x.strip()):
            self.wrong(name, "it must be some words, in quotes")
        return x.strip() if isinstance(x, str) else ""

    def flag(self, name: str) -> bool:
        x = self.take(name)
        if x is not None and not isinstance(x, bool):
            self.wrong(name, "it must be true or false")
        return x is True

    def number(self, name: str, low: float, high: float, whole: bool = False) -> float:
        x = self.take(name)
        kind = int if whole else (int, float)
        if x is None:
            return low
        if isinstance(x, bool) or not isinstance(x, kind) or not low <= x <= high:
            a = "a whole number" if whole else "a number"
            self.wrong(name, f"it must be {a} from {low} to {high}")
            return low
        return x

    def clock(self, name: str) -> time:
        x = self.take(name)
        if x is not None and not isinstance(x, time):
            self.wrong(name, "it must be a time such as 19:30:00, without quotes")
        return x if isinstance(x, time) else time()

    def texts(self, name: str, some: bool) -> tuple[str, ...]:
        x = self.take(name)
        if x is None:
            return ()
        items: list[Any] = x if isinstance(x, list) else [None]
        if not all(isinstance(i, str) and i.strip() for i in items):
            self.wrong(name, "it must be a list of words in quotes")
            return ()
        if some and not items:
            self.wrong(name, "it's empty")
        return tuple(i.strip() for i in items)

    def whole_numbers(self, name: str, low: int, high: int) -> tuple[int, ...]:
        x = self.take(name)
        items: list[Any] = x if isinstance(x, list) else []
        if x is not None and not (
            items and all(type(i) is int and low <= i <= high for i in items)
        ):
            self.wrong(name, f"it must be a list of numbers from {low} to {high}")
            return ()
        return tuple(items)

    def within(self, name: str, data: Any) -> Table:
        where = ".".join(y for y in (self._where, name) if y)
        return Table(self._file, where, data, self._found)

    def part(self, name: str) -> Table:
        x = self.take(name)
        where = ".".join(y for y in (self._where, name) if y)
        found = [] if x is None else self._found  # it's been said that it's missing
        return Table(self._file, where, x, found)

    def parts(self, name: str, needed: bool) -> list[Table]:
        x = self.take(name) if needed or self.has(name) else []
        if x is None:
            return []
        if not isinstance(x, list) or (needed and not x):
            self.wrong(name, f"it must be written as [[{name}]], once for each")
            return []
        items: list[Any] = x
        return [self.within(f"{name}[{i}]", item) for i, item in enumerate(items, 1)]

    def rest(self) -> dict[str, Any]:
        rest, self._data = self._data, {}
        return rest

    def end(self) -> None:
        for name in self.rest():
            self.wrong(name, "there's no such field")


def _read(folder: Path, name: str, found: list[Problem], instead: Instead) -> str:
    if name in instead:
        return instead[name]
    try:
        return (folder / name).read_text(encoding="utf-8")
    except FileNotFoundError:
        found.append(Problem(name, "", "it's missing"))
    except OSError, UnicodeError:
        found.append(Problem(name, "", "it can't be read"))
    return ""


def _table(folder: Path, name: str, found: list[Problem], instead: Instead) -> Table:
    before = len(found)
    text = _read(folder, name, found, instead)
    if len(found) > before:
        return Table(name, "", {}, [])  # said already
    try:
        return Table(name, "", tomllib.loads(text), found)
    except tomllib.TOMLDecodeError as e:
        found.append(Problem(name, f"line {e.lineno}", "this isn't TOML"))
        return Table(name, "", {}, [])


def _prose(folder: Path, name: str, found: list[Problem]) -> str:
    before = len(found)
    text = _read(folder, name, found, {}).strip()
    if not text and len(found) == before:
        found.append(Problem(name, "", "it's empty"))
    return text


def _people(t: Table) -> tuple[Person, ...]:
    people: list[Person] = []
    for p in t.parts("people", needed=True):
        name = p.text("id")
        if name and not NAME.fullmatch(name):
            p.wrong("id", "it must be small letters, digits, - and _")
        if name and name in {x.id for x in people}:
            p.wrong("id", "somebody else has it")
        kind = p.text("kind")
        if kind and kind not in ("adult", "child"):
            p.wrong("kind", 'it must be "adult" or "child"')
        adult = kind == "adult"
        youngest = p.flag("youngest") if p.has("youngest") else False
        limited = not adult or youngest  # so both of these are needed
        rating = p.text("rating") if limited or p.has("rating") else ""
        if rating and rating not in RATINGS:
            p.wrong("rating", f"it must be one of {', '.join(RATINGS)}")
        person = Person(
            name,
            p.text("name"),
            p.text("sounds"),
            p.texts("near_misses", some=False),
            adult,
            youngest,
            rating,
            p.text("viewing") if limited or p.has("viewing") else "",
        )
        p.end()
        people.append(person)
    if people and sum(p.youngest for p in people) != 1:
        t.wrong("people", "exactly one of them must have youngest = true")
    else:
        _youngest(t, people)
    _clashes(t, people)
    if people and not any(p.adult for p in people):
        t.wrong("people", "nobody is an adult")
    t.end()
    return tuple(people)


def _within(words: str, name: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(words)}(?!\w)", name))


def _clashes(t: Table, people: list[Person]) -> None:
    """A near miss becomes its person's name wherever it's heard. So it can't also be
    somebody else, or one of them would be taken for the other."""
    for i, p in enumerate(people, 1):
        misses = {spoken(x) for x in p.near_misses}
        for j, other in enumerate(people, 1):
            if i != j and any(_within(x, spoken(other.name)) for x in misses):
                why = f"one of them is the name of people[{j}], or part of it"
                t.wrong(f"people[{i}].near_misses", why)
            if i < j and misses & {spoken(x) for x in other.near_misses}:
                why = f"people[{j}] has one of them too"
                t.wrong(f"people[{i}].near_misses", why)


def _youngest(t: Table, people: list[Person]) -> None:
    """All that he says is checked for the youngest, by that one's rating. So a line in
    the wrong place there would loosen the check for everybody."""
    children = [p for p in people if not p.adult]
    for i, p in enumerate(people, 1):
        if not p.youngest:
            continue
        if p.adult and children:
            t.wrong(f"people[{i}].youngest", "an adult has it, and there's a child")
        strictest = min((RATINGS.get(c.rating, 9) for c in children), default=9)
        if strictest < RATINGS.get(p.rating, 0):
            why = "another child's is stricter, and only the youngest's is used"
            t.wrong(f"people[{i}].rating", why)


def _screen(s: Table) -> Screen:
    a = Screen(
        s.text("name"),
        s.number("left", -180, 180),
        s.number("right", -180, 180),
        s.number("top", -90, 90),
        s.number("bottom", -90, 90),
    )
    if a.left < a.right or a.top < a.bottom:
        s.wrong("", "left must be more than right, and top more than bottom")
    s.end()
    return a


def _caps(c: Table) -> tuple[float, float]:
    day, month = c.number("day", 0, 1000), c.number("month", 0, 10000)
    if day > month:
        c.wrong("day", "it's more than the month's")
    return day, month


def _settings(t: Table, people: tuple[Person, ...]) -> Settings:
    commissioned = t.flag("commissioned")
    months = int(t.number("months_kept", 1, 120, whole=True))
    goodbye = t.texts("goodbye", some=True)
    q = t.part("quiet")
    both = q.has("start") and q.has("end")
    quiet = Quiet(q.clock("start"), q.clock("end"))
    if both and quiet.start == quiet.end:
        q.wrong("end", "it's the same as the start")
    elif both and not quiet.now(NIGHT):
        q.wrong("", "3 in the morning isn't in it. Are they the wrong way round?")
    q.end()
    m = t.part("message")
    level = int(m.number("level", *LEVELS, whole=True))
    to = m.texts("to", some=True)
    if people and not set(to) <= {p.id for p in people if p.adult}:
        m.wrong("to", "each must be the id of an adult in people.toml")
    m.end()
    c = t.part("caps")
    day, month = _caps(c)
    c.end()
    screens = tuple(_screen(s) for s in t.parts("screens", needed=False))
    t.end()
    return Settings(
        commissioned, months, goodbye, quiet, level, to, day, month, screens
    )


def _decoded(values: dict[str, Any]) -> Look | None:
    """As if it had come over the wire, so that there's one set of rules for a look."""
    try:
        body = json.dumps(values, allow_nan=False).encode()
        head = HEADER.pack(Look.kind, VERSION, 0, len(body), 0)
        [look] = Decoder().feed(head + body)
    except BadMessage, TypeError, ValueError:
        return None
    return look if isinstance(look, Look) else None


def _over(plain: Any, given: Any) -> Any:
    """`given` on top of `plain`, tables within tables too."""
    if not (isinstance(plain, dict) and isinstance(given, dict)):
        return given
    old, new = cast(dict[str, Any], plain), cast(dict[str, Any], given)
    return old | {name: _over(old.get(name), x) for name, x in new.items()}


def _looks(t: Table) -> dict[str, Look]:
    plain = json.loads(json.dumps(asdict(Look())))
    looks: dict[str, Look] = {}
    for name in (*ALWAYS, *(n for n in t.names() if n not in ALWAYS)):
        if name == "look" or not NAME.fullmatch(name):
            t.wrong(name, "a look can't be called that")
        one = t.part(name)
        given = one.rest()
        for field, x in given.items():
            if field not in plain:
                one.wrong(field, "there's no such field")
            elif _decoded(_over(plain, {field: x})) is None:
                one.wrong(field, "it isn't what a look needs there")
        look = _decoded(_over(plain, given))
        if look is not None:
            looks[name] = look
    return looks


def _lines(t: Table) -> dict[Line, str]:
    lines = {name: t.text(name) for name in Line}
    t.end()
    return lines


def _layout(folder: Path, found: list[Problem], instead: Instead) -> None:
    layout = _table(folder, "layout.toml", found, instead)
    version = layout.take("version")
    if version is not None and (type(version) is not int or version != LAYOUT):
        # Another layout has other fields, so there's no point in reading the rest.
        layout.wrong("version", f"this program knows only version {LAYOUT}")
        raise Refused(found)
    layout.end()


def load(folder: Path, instead: Instead | None = None) -> Home:
    """With `instead`, as if those files had that in them: for whoever is about to write
    one, or has read it already."""
    new = instead or {}
    if not folder.is_dir():
        raise Refused([Problem(str(folder), "", "there's no such folder")])
    found: list[Problem] = []
    _layout(folder, found, new)
    character = _prose(folder, "character.md", found)
    about = _prose(folder, "people.md", found)
    people = _people(_table(folder, PEOPLE, found, new))
    settings = _settings(_table(folder, SETTINGS, found, new), people)
    looks = _looks(_table(folder, "looks.toml", found, new))
    lines = _lines(_table(folder, "lines.toml", found, new))
    if found:
        raise Refused(found)
    return Home(character, about, people, settings, looks, lines)


# For whoever needs only a part of it. Each goes by the same rules as load(), and says
# nothing of what's wrong with the rest.


def load_people(folder: Path, instead: Instead | None = None) -> tuple[Person, ...]:
    """Whatever is wrong with the other files, layout.toml included."""
    found: list[Problem] = []
    people = _people(_table(folder, PEOPLE, found, instead or {}))
    if found:
        raise Refused(found)
    return people


def load_settings(
    folder: Path, instead: Instead | None = None
) -> tuple[tuple[Person, ...], Settings]:
    """And the people, because `to` has to be some of them. The layout too: whoever is
    about to write the settings has to know that these are its rules."""
    found: list[Problem] = []
    new = instead or {}
    _layout(folder, found, new)
    people = _people(_table(folder, PEOPLE, found, new))
    settings = _settings(_table(folder, SETTINGS, found, new), people)
    if found:
        raise Refused(found)
    return people, settings


def load_caps(folder: Path) -> tuple[float, float]:
    """The most that he may spend in a day and in a month, whatever is wrong with the
    other settings."""
    found: list[Problem] = []
    caps = _caps(_table(folder, SETTINGS, found, {}).part("caps"))
    if found:
        raise Refused(found)
    return caps
