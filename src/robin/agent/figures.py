"""Figures and signs into the words that a person in Britain would say for them.

    in_words("3/4 of £5m, at 7.30pm")   # with the spaces in odd places, which don't
                                        # matter: "three quarters of five million
                                        # pounds, at seven thirty P M"

He helps children with sums. **A wrong number, said with confidence, is worse than a
sentence that isn't said.** So each figure is read once, from what was written and
what's round it, and no rule sees what another made of it. A figure that no rule
reads raises Unsayable, and so does one that could be either of two things: "8-3", where
nothing says if it's a sum or a score.

"A" is the letter, and "a" the word. What he must get right, about 330 of them:
test/agent_written.py.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

# ruff: noqa: RUF001 (dashes of every kind are what this is about)


class Unsayable(ValueError):
    """There's something in it that his voice has no sound for."""

    def __init__(self, word: str) -> None:
        super().__init__("a word that can't be said")  # which one is private
        self.word = word


# ---- one number ----

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_BIG = (
    (10**12, "trillion"),
    (10**9, "billion"),
    (10**6, "million"),
    (1000, "thousand"),
)
_NTH = {
    "one": "first", "two": "second", "three": "third", "five": "fifth",
    "eight": "eighth", "nine": "ninth", "twelve": "twelfth",
}  # fmt: skip


def number(n: int) -> str:
    """As it's said in Britain: a hundred and one."""
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10 - 2] + (f" {_ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        rest = f" and {number(n % 100)}" if n % 100 else ""
        return f"{_ONES[n // 100]} hundred{rest}"
    for size, name in _BIG:
        if n >= size:
            rest = n % size
            joint = " and " if rest < 100 else " "
            return f"{number(n // size)} {name}" + (joint + number(rest)) * bool(rest)
    raise AssertionError


def nth(n: int) -> str:
    before, _, last = number(n).rpartition(" ")
    last = f"{last[:-1]}ieth" if last[-1] == "y" else _NTH.get(last, f"{last}th")
    return f"{before} {last}".strip()


def _many(words: str) -> str:
    """Six: sixes."""
    if words[-1] == "y":
        return f"{words[:-1]}ies"
    return f"{words}es" if words[-1] == "x" else f"{words}s"


def _year(n: int) -> str:
    if n % 1000 < 10:
        return number(n)
    if n % 100 == 0:
        return f"{number(n // 100)} hundred"
    rest = f"oh {_ONES[n % 100]}" if n % 100 < 10 else number(n % 100)
    return f"{number(n // 100)} {rest}"


def _digits(text: str) -> str:
    """One after another: a telephone number."""
    if m := re.fullmatch(r"0([1-9])00", text):
        return f"oh {_ONES[int(m[1])]} hundred"
    return " ".join("oh" if x == "0" else _ONES[int(x)] for x in text)


def _bare(written: str) -> str:
    return written.replace(",", "").replace(" ", "")


def _decimal(written: str) -> str:
    whole, _, rest = _bare(written).partition(".")
    if len(whole) > 15 or (len(whole) > 1 and whole[0] == "0"):
        said = _digits(whole)
    else:
        said = number(int(whole or 0))
    if not rest:
        return said
    after = " ".join("nought" if x == "0" else _ONES[int(x)] for x in rest)
    return f"{said if int(whole or 0) else 'nought'} point {after}"


_PARTS = {
    2: "half", 4: "quarter",
    **{n: nth(n) for n in (3, *range(5, 11), 12, 16, 20)},
    100: "hundredth", 1000: "thousandth", 10**6: "millionth",
}  # fmt: skip


def _part(top: int, bottom: int) -> str | None:
    """Three quarters. None, if it's a fraction that people read as "over"."""
    if bottom not in _PARTS or not 0 < top <= 2 * bottom:
        return None
    if top == 1:
        return f"one {_PARTS[bottom]}"
    return f"{number(top)} {'halves' if bottom == 2 else _PARTS[bottom] + 's'}"


# ---- what stands beside a figure ----

_NUM = (
    r"(?:(?:\d{1,3}(?:,\d{3})+(?!\d)|\d{1,3}(?: 000)+(?!\d)"
    r"|\d{1,3}(?: \d{3}){2,}(?!\d)|\d+)(?:\.\d+)?|\.\d+)"
)
_UNITS = {
    "mm": "millimetre", "cm": "centimetre", "m": "metre", "km": "kilometre",
    "ft": "foot", "yd": "yard", "yds": "yard", "mg": "milligram", "g": "gram",
    "kg": "kilo", "lb": "pound", "lbs": "pound", "oz": "ounce", "ml": "millilitre",
    "cl": "centilitre", "l": "litre", "L": "litre", "tsp": "teaspoon",
    "tbsp": "tablespoon", "ms": "millisecond", "sec": "second", "secs": "second",
    "min": "minute", "mins": "minute", "hr": "hour", "hrs": "hour", "h": "hour",
    "kcal": "kilocalorie", "W": "watt", "kW": "kilowatt",
}  # fmt: skip
_JOINED = {"in": "inch", "p": "P"}  # only right after the figure: "5 in a row"
_ODD = {"foot": "feet", "inch": "inches", "P": "P"}
_FAST = {
    "mph": "mile an hour", "kph": "kilometre an hour", "km/h": "kilometre an hour",
    "m/s": "metre a second", "km/s": "kilometre a second",
}  # fmt: skip
_COLD = {"C": " Celsius", "F": " Fahrenheit", "": ""}
_BY_LENGTH = sorted([*_UNITS, *_FAST], key=len, reverse=True)
_UNIT = (
    rf"(?:\s?(?P<u>{'|'.join(_BY_LENGTH)})(?P<p>\^?[23])?(?![\w^])"
    rf"|(?P<j>{'|'.join(_JOINED)})(?![\w^'])|\s?°\s?(?P<c>[CF](?!\w))?|\s?(?P<pc>%))"
)
_ANY_UNIT = re.sub(r"\?P<\w+>", "?:", _UNIT)
_SIGNS = {
    "£": ("pound", "penny", "pence"),
    "$": ("dollar", "cent", "cents"),
    "€": ("euro", "cent", "cents"),
}
_TIMES = {
    "k": "thousand", "K": "thousand", "m": "million", "M": "million",
    "bn": "billion", "tn": "trillion",
}  # fmt: skip
# What people count by the million, so "5m" of them isn't five metres.
_COUNTED = (
    "people|children|kids|adults|viewers|views|users|followers|subscribers|copies|fans|"
    "animals|birds|insects|ants|bees|stars|homes|houses|jobs|pounds|dollars|euros|years"
)
# What there can be half a: said as "half a cup".
_MEASURES = (
    "cup|teaspoon|tablespoon|pint|gallon|inch|foot|yard|mile|metre|kilometre|"
    "centimetre|litre|gram|kilo|pound|ounce|second|minute|hour|day|week|month|year|"
    "century|slice|page|turn|pizza|cake"
)
_MONTHS = (
    "January February March April May June July August September October November "
    "December"
).split()
_MONTH = (
    rf"(?P<month>(?:{'|'.join(_MONTHS)})\b"
    r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b\.?)"
)
_DAY = r"(?P<day>[12]\d|3[01]|0?[1-9])"
_TH = r"(?:st|nd|rd|th)"
_KINGS = (
    "Henry|Edward|George|William|James|Charles|Richard|Elizabeth|Mary|Louis|Philip|"
    "Pius|Paul|Benedict|Napoleon"
)
_ROMAN = r"(?P<roman>X{0,2}(?:IX|IV|VI{0,3}|I{1,3}|X))\b"
_PHONES = r"(?:999|111|112|101|105|119|116 ?\d{3})"

# ---- sums ----

_LEFT = r"[(√\-−–]*"
_ONE = (  # and no time: "7:30 - 8:30" isn't a sum
    rf"(?:(?<![\w:.,])[£$€]?{_NUM}(?:{_ANY_UNIT})?(?:\^-?\d+)?[a-z]?"
    r"(?![\w:]|\s[ap]\.?m\b|\s[AP]M\b)"
    r"|(?<!\w)[a-z](?:\^-?\d+)?(?!\w|-[^\W\d_]{2})|(?<![\w\"')])\?|_+)"
)
_OP = r"[-+−–×÷*/=<>≤≥≠≈xX]"
_RUN = re.compile(rf"{_LEFT}{_ONE}\)*(?:\s*{_OP}\s*{_LEFT}{_ONE}\)*)+")
# What only a sum has in it.
_SUM = re.compile(r"[+×÷*=√^<>≤≥≠≈−]|[\d)a-z%?_] *- +[\d(£$€√a-z?_]|\d\s?[xX]\s?[\d£]")
_ASKED = re.compile(
    r"\b(?:what's|what is|work out|calculate|solve|the sum|the answer to|how much is)"
    r"\s+[\"'“(]*$",
    re.IGNORECASE,
)
_WON = (
    r"(?:won|wins?|winning|beat|beats|beaten|lost|loses?|losing|drew|draws?|drawn|led)"
)
_SCORE = re.compile(
    rf"\b(?:{_WON}|score[sd]?|scoring|final|full[- ]time|half[- ]time|goals?|match|"
    r"nil|ended|victory|defeat|ahead|lead)\b",
    re.IGNORECASE,
)
_OPEN = re.compile(r"\b(?:open|works?|working|a|odds of)\s\d\d?$", re.IGNORECASE)


@dataclass(frozen=True)
class _Last:
    """The figure that was read last."""

    end: int
    value: float | None = None  # None: a time or a date
    unit: str = ""
    year: bool = False


def _word_after(text: str, at: int) -> str:
    m = re.compile(r"\s*([^\W\d_]+)").match(text, at)
    return m[1] if m else ""


def _word_before(text: str, at: int) -> str:
    m = re.search(r"([\w'.]+)\s*$", text[:at])
    return m[1].lower() if m else ""


def tidy(text: str) -> str:
    """One way of writing each thing. Raised figures are marked before they'd turn into
    ordinary ones: 5² isn't 52."""
    text = re.sub(r"(?<=\d)[\u00a0\u2009\u202f](?=\d{3})", ",", text)
    text = re.sub(
        "[⁰¹²³⁴-⁹⁺⁻ⁿ]+", lambda m: "^" + unicodedata.normalize("NFKC", m[0]), text
    )
    text = re.sub("(?<=\\d)(?=[¼-¾⅐-⅞↉])", " ", text)  # 1½ isn't 11/2
    text = unicodedata.normalize("NFKC", text).replace("⁄", "/")
    text = re.sub(r"(\^\d*)−|(\^)−", lambda m: f"{m[1] or m[2]}-", text)
    text = text.replace("’", "'").replace("‘", "'").replace("...", "…")
    # *Really*, and "* a list": neither has a sound.
    for mark in (r"\*{1,3}", r"_{1,2}", "~~"):
        text = re.sub(
            rf"(?<![\w*_])({mark})(?=[^\s*_])([^*\n]*?[^\s*_])\1(?![\w*_])", r"\2", text
        )
    return re.sub(r"(?m)^\s*[*•]\s+(?=\S)", "", text)


def in_words(text: str) -> str:
    """With its figures and signs as they're said."""
    return _Reader(tidy(text)).read()


class _Reader:
    def __init__(self, text: str) -> None:
        self._text = text
        self._last = _Last(-1)
        self._read_to = -1  # by a rule, and not as it's written
        self._sums = [
            m.span()
            for m in _RUN.finditer(text)
            if re.search(r"[\d=]", m[0])
            and (_SUM.search(m[0]) or _ASKED.search(text[: m.start()]))
        ]
        rows = re.finditer(r"(?<![\w-])\d+(?:[-–]\d+){2,}(?![\w-])", text)
        self._rows = [m.span() for m in rows]

    def read(self) -> str:
        out: list[str] = []
        at = 0
        while at < len(self._text):
            for pattern, rule in _RULES:
                if (m := pattern.match(self._text, at)) and m.end() > at:
                    said = rule(self, m)
                    if said is not None:
                        out.append(f" {said} ")
                        at = self._read_to = m.end()
                        break
            else:
                if self._text[at].isdigit():
                    raise Unsayable(self._text)
                word = _LETTERS.match(self._text, at)  # whole: no rule starts inside it
                out.append(word[0] if word else self._text[at])
                at += len(out[-1])
        return "".join(out)

    # ---- what's round it ----

    def _in_sum(self, at: int) -> bool:
        return any(a <= at < b for a, b in self._sums)

    def _so_far(self, at: int) -> str:
        return self._text[:at]

    def _sentence(self, at: int) -> str:
        """The one that this is in."""
        ends = [m.end() for m in re.finditer(r"[.!?]\s", self._text)]
        first = max((x for x in ends if x <= at), default=0)
        return self._text[first : min((x for x in ends if x > at), default=None)]

    def _right_after(self, m: re.Match[str]) -> str:
        """The unit of the figure that it comes right after."""
        between = self._text[max(self._last.end, 0) : m.start()]
        return "" if self._last.end < 0 or between.strip() else self._last.unit

    def _after(self, m: re.Match[str]) -> str:
        return _word_after(self._text, m.end())

    def _is(self, m: re.Match[str], value: float | None, unit: str = "") -> None:
        self._last = _Last(m.end(), value, unit)

    # ---- telephone numbers ----

    def phone(self, m: re.Match[str]) -> str | None:
        n = m[0]
        near = re.search(
            r"\b(?:call|ring|dial|phone|text)(?:ing)?\b", self._text, re.IGNORECASE
        )
        if self._in_sum(m.start()) or not (n[0] in "0+" or near):
            return None
        least = 5 if self._ahead(m) in ("call", "ring", "dial", "phone", "text") else 6
        known = n[0] in "0+" or re.fullmatch(_PHONES, n)
        if not known and len(_bare(n)) < least:
            return None
        if self._last.end >= 0 and not self._text[self._last.end : m.start()].strip():
            raise Unsayable(self._text)  # 1000 000
        self._is(m, None)
        plus = "plus " * (n[0] == "+")
        return plus + ", ".join(_digits(x) for x in re.findall(r"\d+", n))

    # ---- dates ----

    def _date(self, day: int, month: int, year: int | None, before: str) -> str:
        if not (1 <= day <= 31 and 1 <= month <= 12):
            raise Unsayable(self._text)  # perhaps an American one: whose?
        the = "" if before in ("the", "The") else "the "
        said = f"{the}{nth(day)} of {_MONTHS[month - 1]}"
        return said if year is None else f"{said} {_year(year)}"

    def written_date(self, m: re.Match[str]) -> str:
        self._is(m, None)
        year = int(m["y"]) if len(m["y"]) == 4 else 2000 + int(m["y"])
        return self._date(int(m["d"]), int(m["m"]), year, self._ahead(m))

    def _ahead(self, m: re.Match[str]) -> str:
        return _word_before(self._text, m.start())

    def short_date(self, m: re.Match[str]) -> str | None:
        if self._after(m) in ("of", "a", "an", "the") or int(m["m"]) > 12:
            return None
        if self._in_sum(m.start()) or not re.search(
            r"\b(?:on|due)\s$", self._so_far(m.start())
        ):
            return None
        self._is(m, None)
        return self._date(int(m["d"]), int(m["m"]), None, "")

    @staticmethod
    def _month(m: re.Match[str]) -> int:
        return next(i for i, x in enumerate(_MONTHS, 1) if x[:3] == m["month"][:3])

    def day_month(self, m: re.Match[str]) -> str:
        self._is(m, None)
        year = int(m["y"]) if m["y"] else None
        first = ""
        ahead = self._ahead(m)
        if m["from"]:
            first = "the " * (ahead != "the") + nth(int(m["from"])) + " to "
            ahead = ""
        return first + self._date(int(m["day"]), self._month(m), year, ahead)

    def month_day(self, m: re.Match[str]) -> str | None:
        month = _MONTHS[self._month(m) - 1]
        verb = month in ("May", "March")  # "May 5 people come?"
        if verb and not (m["th"] or m["y"] or m["to"]) and self._after(m).islower():
            return None
        self._is(m, None)
        said = f"{month} the {nth(int(m['day']))}"
        if m["to"]:
            said += f" to the {nth(int(m['to']))}"
        return said + (f" {_year(int(m['y']))}" if m["y"] else "")

    def month_year(self, m: re.Match[str]) -> str:
        self._is(m, int(m["y"]))
        self._last = _Last(m.end(), int(m["y"]), year=True)
        return f"{_MONTHS[self._month(m) - 1]} {_year(int(m['y']))}"

    # ---- times ----

    def _time(self, hour: int, minute: int, half: str | None) -> str:
        end = f" {half[0].upper()} M" if half else ""
        if hour == 0 and not half:
            hour, end = 12, " A M"
        if minute:
            rest = f"oh {_ONES[minute]}" if minute < 10 else number(minute)
            return f"{number(hour)} {rest}{end}"
        if end:
            return f"{number(hour)}{end}"
        return f"{number(hour)} o'clock" if hour <= 12 else f"{number(hour)} hundred"

    def ratio(self, m: re.Match[str]) -> str | None:
        a, b, c = m["a"], m["b"], m["c"]
        near = r"\b(?:ratios?|odds|scale|proportions?)\b[^.!?]*$"
        time = len(b) == 2 and int(a) <= 24 and int(b) <= 59
        time = time and (c is None or len(c) == 2)
        if time and not re.search(near, self._so_far(m.start()), re.IGNORECASE):
            if m["half"] and c:
                raise Unsayable(self._text)
            if c is None:
                return None
            self._is(m, None)  # hours, minutes and seconds
            said = f"{number(int(a))} hours {number(int(b))} minutes "
            return said + f"{number(int(c))} seconds"
        if m["half"]:
            raise Unsayable(self._text)
        self._is(m, None)
        return " to ".join(number(int(x)) for x in (a, b, c) if x)

    def clock(self, m: re.Match[str]) -> str | None:
        hour, minute, half = int(m["h"]), int(m["m"] or 0), m["half"]
        if hour > 24 or minute > 59 or (half and hour > 12 and not m["m"]):
            return None
        self._is(m, None)
        return self._time(hour, minute, half)

    def dotted_clock(self, m: re.Match[str]) -> str | None:
        """At 7.30. It's a time only if what follows couldn't be measured."""
        ahead = re.search(r"\b(?:at|until|till)\s$", self._so_far(m.start()), re.I)
        next_word = self._after(m).lower()
        free = "today tomorrow tonight on for and sharp when or every this in to until"
        if not ahead or next_word not in ["", *free.split()]:
            return None
        return self.clock(m)

    # ---- more than one of them, and first of them ----

    def version(self, m: re.Match[str]) -> str:
        self._is(m, None)
        return " point ".join(_decimal(x) for x in m[0].split("."))

    def plural(self, m: re.Match[str]) -> str | None:
        n = _bare(m["n"])
        ahead = self._ahead(m)
        spent = ("wait", "for", "after", "within", "takes", "took", "every", "about")
        if ahead in spent or self._right_after(m) in ("minute", "hour"):
            self._is(m, int(n), "second")
            return f"{_decimal(n)} second{'s' * (n != '1')}"
        self._is(m, None)
        if n == "00":
            return "noughties"
        if n[0] == "0":
            raise Unsayable(self._text)
        value = int(n)
        if 1100 <= value < 2100:
            return _many(_year(value))
        said = _many(number(value))
        return said.removeprefix("one ") if value in (100, 1000, 10**6) else said

    def ordinal(self, m: re.Match[str]) -> str:
        self._is(m, None)
        return nth(int(_bare(m["n"])))

    # ---- fractions ----

    def fraction(self, m: re.Match[str]) -> str | None:
        top, bottom = int(m["n"]), int(m["d"])
        start = m.start()
        so_far = self._so_far(start)
        summed = self._in_sum(start)
        after = self._after(m)
        self._is(m, top / bottom if bottom else 0)
        if m["w"]:
            if top >= bottom:
                return None
            part = _part(top, bottom)
            part = part or f"{number(top)} over {number(bottom)}"
            part = re.sub("^one ", "a ", part)
            self._is(m, int(m["w"]) + top / bottom)
            return f"{_decimal(m['w'])} and {part}"
        if (top, bottom) == (24, 7) and not summed:
            return "twenty four seven"
        got = re.search(r"\b(?:got|scored?|marks?|rated?):?\s(?:it\s)?$", so_far, re.I)
        got = got or after in _COUNTED.split("|")
        others = self._text.count("/") > 1
        if not summed and not others and after != "of" and top <= bottom:
            if top == bottom in (20, 50) and not got:
                return f"{number(top)} {number(top)}"
            if top == bottom > 4 or (got and bottom % 5 == 0):
                return f"{number(top)} out of {number(bottom)}"
        if bottom > 1 and top > bottom and top % bottom == 0:
            return f"{number(top)} divided by {number(bottom)}"
        part = _part(top, bottom)
        if part is None:
            return f"{number(top)} over {number(bottom)}"
        half = (top, bottom) == (1, 2)
        if half and after in ("of", "a", "an", "the", "price", "term", "way", "time"):
            return "half"
        return part

    def fraction_of_one(self, m: re.Match[str]) -> str | None:
        """Half a kilometre."""
        part = _part(int(m["n"]), int(m["d"]))
        if part is None or int(m["n"]) >= int(m["d"]):
            return None
        if self._last.end >= 0 and not self._text[self._last.end : m.start()].strip():
            return None
        thing: str = m["thing"] or _UNITS[m["unit"]]
        one = f"{'an' if thing in ('inch', 'hour', 'ounce') else 'a'} {thing}"
        self._is(m, None, thing)
        if part == "one half":
            return f"half {one}"
        return f"{re.sub('^one ', 'a ', part)} of {one}"

    # ---- years ----

    def years(self, m: re.Match[str]) -> str | None:
        a, b = int(m["a"]), int(m["b"])
        if self._in_sum(m.start()) or self._counts(m):
            return None
        if len(m["b"]) == 2:
            if a < 1700 or not 0 < a % 100 < b:
                return None
            self._is(m, None)
            return f"{_year(a)} to {number(b)}"
        if not a < b:
            return None
        self._is(m, None)
        return f"{_year(a)} to {_year(b)}"

    def _counts(self, m: re.Match[str]) -> bool:
        """1500 metres, or people: something is counted."""
        text = self._text[m.end() :]
        unit = re.match(_UNIT, text) or re.match(
            rf"\s(?:{_COUNTED}|(?:{_MEASURES})s|metres|times|degrees)\b", text
        )
        return bool(unit)

    def year(self, m: re.Match[str]) -> str | None:
        """Only if something says that it's one. As a number, it's never wrong."""
        n = int(m[0])
        so_far = self._so_far(m.start())
        if self._in_sum(m.start()):
            return None
        after = self._after(m)
        era = after in ("BC", "AD", "BCE", "CE")
        sure = re.search(
            r"\b(?:in|since|until|till|year|spring|summer|autumn|winter|christmas|"
            r"born|early|late|mid|circa)[\s-]$",
            so_far,
            re.IGNORECASE,
        )
        pair = any(
            x.start() <= m.start() < x.end() and not self._counts(x)
            for x in re.finditer(
                r"\b(?:from|between) \d{4} (?:to|and) \d{4}(?![\d,.]\d)",
                self._text,
                re.IGNORECASE,
            )
        )
        near = re.search(
            r"\b(?:to|by|from|of|before|after|around|about|and|between)\s$",
            so_far,
            re.IGNORECASE,
        )
        free = "when and to the he she they it was is until because but or there we"
        if pair:
            year = True
        elif sure:
            # "In 1969 people walked there."
            year = not self._counts(m) or (after in _COUNTED.split("|") and n > 1700)
        elif near:
            year = (n >= 1700 or 1010 <= n < 1100) and after in ["", *free.split()]
        else:
            named = re.search(r"\b[Tt]he\s$", so_far) and after.istitle() and n > 1700
            year = named or (n > 1700 and after in ("was", "is"))
        if not (year or era):
            return None
        self._last = _Last(m.end(), n, year=True)
        return _year(n)

    # ---- how much ----

    def _one_of(self, m: re.Match[str]) -> bool:
        """A 90° angle, a £20 note."""
        ahead = re.search(r"\b[Aa]n?\s$", self._so_far(m.start()))
        after = self._after(m)
        small = "of and or to for in on at is per a an off each more less if when from"
        return bool(ahead) and after.islower() and after not in small.split()

    def money(self, m: re.Match[str]) -> str | None:
        one, penny, pence = _SIGNS[m["sign"]]
        if re.match(r",\d", self._text[m.end() :]):
            raise Unsayable(self._text)  # €2,50 is a decimal, elsewhere
        n = _bare(m["n"])
        whole, _, rest = n.partition(".")
        times: str = m["times"] or m["big"] or ""
        self._is(m, float(n) * _SIZE.get(times, 1), one)
        single = self._one_of(m)
        if m["to"]:
            if float(_bare(m["to"])) <= float(n):
                raise Unsayable(self._text)
            return f"{_decimal(n)} to {_decimal(m['to'])} {one}s"
        if times:
            times = _TIMES.get(times, times)
            return f"{_decimal(n)} {times} {one}{'' if single else 's'}"
        if len(rest) != 2:
            return f"{_decimal(n)} {one}{'' if n == '1' or single else 's'}"
        small = f"{number(int(rest))} {penny if rest == '01' else pence}"
        if not int(whole or 0) and int(rest):
            return small
        said = f"{_decimal(whole)} {one}{'' if whole == '1' or single else 's'}"
        return f"{said} {number(int(rest))}" if int(rest) else said

    def seconds(self, m: re.Match[str]) -> str:
        self._is(m, None)
        return f"{_decimal(m['n'])} seconds"

    def inches(self, m: re.Match[str]) -> str | None:
        """6 ft 2 in."""
        if self._right_after(m) != "foot":
            return None
        self._is(m, None)
        return f"{number(int(m['n']))} inch{'es' * (m['n'] != '1')}"

    def feet_inches(self, m: re.Match[str]) -> str:
        self._is(m, None)
        return f"{number(int(m['ft']))} foot {number(int(m['in']))}"

    def amount(self, m: re.Match[str]) -> str:
        n = _bare(m["n"])
        said = _decimal(n)
        few = n == "1" or self._one_of(m)
        unit = m["u"] or m["j"]
        if unit == "m" and self._right_after(m) == "hour":
            unit = "min"
        if m["pc"]:
            self._is(m, float(n), "%")
            return f"{said} percent"
        if unit is None:
            self._is(m, float(n), "°")
            return f"{said} degree{'' if few else 's'}{_COLD[m['c'] or '']}"
        one = {**_UNITS, **_JOINED, **_FAST}[unit]
        self._is(m, float(n), one)
        name, *rest = one.split(" ", 1)
        name = name if few else _ODD.get(name, f"{name}s")
        if m["p"]:
            power = "square" if m["p"][-1] == "2" else "cubic"
            if rest:
                raise Unsayable(self._text)
            name = f"{power} {name}"
        return " ".join([said, name, *rest])

    def unit(self, m: re.Match[str]) -> str | None:
        """After a fraction, which was read by itself."""
        if self._last.end != m.start() or self._last.unit:
            return None
        one = {**_UNITS, **_FAST}[m["u"]]
        self._is(m, self._last.value, one)
        name, _, rest = one.partition(" ")
        return f"{_ODD.get(name, f'{name}s')} {rest}"

    def millions(self, m: re.Match[str]) -> str | None:
        times = m["times"]
        if times not in ("bn", "tn") and not re.fullmatch(_COUNTED, self._after(m)):
            return None
        self._is(m, float(_bare(m["n"])) * _SIZE[times])
        return f"{_decimal(m['n'])} {_TIMES[times]}"

    def plain(self, m: re.Match[str]) -> str:
        n = _bare(m[0])
        self._is(m, float(n))
        return _decimal(n)

    # ---- signs ----

    def dash(self, m: re.Match[str]) -> str | None:
        """Between two figures. Is it a sum, a score, or from one to the other?"""
        at = m.start()
        if self._in_sum(at):
            return "minus" if at and m["right"] else None
        if self._last.end != at:
            return None
        a, unit = self._last.value, self._last.unit
        b, other = self._amount_at(m.end())
        if a is None or b is None:
            return "to"  # 9am-5pm
        spaced = m[0] != m["dash"]
        if m["dash"] == "−":
            return "minus"
        if spaced and m["dash"] == "-":
            return None  # "Room A4 - 3 chairs": only a pause
        if any(a <= at < b for a, b in self._rows):
            return ","  # 4-4-2
        if unit and unit != other:
            return "to"  # 500m-1km
        so_far = self._so_far(at)
        counted = re.match(rf"{_NUM}\s?[A-Za-z%°]", self._text[m.end() :])
        won = re.search(rf"\b(?:{_WON}|by|was|is|it)\s\d+$", so_far, re.IGNORECASE)
        rising = a < b and counted and not won  # "the match is for 2-4 players"
        if _SCORE.search(self._sentence(at)) and not unit and not rising:
            self._nought = m.end()
            return ","
        if a < b or (a <= 12 and _OPEN.search(so_far)):
            return "to"
        if a == b:
            return ","
        if spaced:
            return "minus"
        if re.match(rf"{_NUM}\s(?:is|makes|leaves|gives)\s\d", self._text[m.end() :]):
            return "minus"
        raise Unsayable(self._text)

    def _amount_at(self, at: int) -> tuple[float | None, str]:
        """How much is written here, and of what. None: it's a time or a date."""
        text = self._text[at:]
        if m := re.match(r"(\d+)/(\d+)(?![\w/])", text):
            return int(m[1]) / max(int(m[2]), 1), ""
        if re.match(rf"\d+(?:[:.]\d\d)?\s?(?:[ap]\.?m\b|[AP]M\b)|\d+:|\d+{_TH}", text):
            return None, ""
        m = re.match(rf"(?P<sign>[£$€])?(?P<n>{_NUM})(?P<unit>{_UNIT})?", text)
        if not m:
            return None, ""
        unit = "%" if m["pc"] else "°" if m["unit"] else ""
        if name := m["u"] or m["j"]:
            unit = {**_UNITS, **_JOINED, **_FAST}[name]
        return float(_bare(m["n"])), _SIGNS[m["sign"]][0] if m["sign"] else unit

    _nought = -1  # where the second figure of a score is

    def nil(self, m: re.Match[str]) -> str | None:
        first = re.match(r"[-–]\d\d?(?![\d\w])", self._text[m.end() :])
        scored = first and _SCORE.search(self._sentence(m.start()))
        if m.start() != self._nought and not scored:
            return None
        self._is(m, 0)
        return "nil"

    def times(self, m: re.Match[str]) -> str | None:
        """7 x 8, 3cm x 4cm, a 3x4 grid."""
        before = self._so_far(m.start()).rstrip()[-1:]
        figure = self._last.end == m.start()
        if not (figure or (self._in_sum(m.start()) and before not in "+-−–×÷*/=(")):
            # "2 packs x 3"
            packs = before.isalpha() and m[0][0] == " " and "*" not in m[0]
            return "times" if packs else None
        b = re.match(rf"{_NUM}(?P<u>\s?(?:mm|cm|m|km|ft|in)\b)?", self._text[m.end() :])
        shape = r"\s+(?:grids?|squares?|rectangles?|tables?|arrays?|boards?|matrix)\b"
        across = b and re.match(shape, self._text[m.end() + b.end() :])
        long = figure and self._last.unit in (
            "millimetre", "centimetre", "metre", "kilometre", "foot", "inch",
        )  # fmt: skip
        return "by" if across or (long and b and b["u"]) else "times"

    def as_big(self, m: re.Match[str]) -> str | None:
        """3x as big. Otherwise it's a letter: 3x + 2."""
        after = self._after(m)
        more = after in ("as", "more", "the", "a", "less") or after.endswith("er")
        return "times" if self._last.end == m.start() and more else None

    def remainder(self, m: re.Match[str]) -> str | None:
        return "remainder" if self._last.end == m.start() else None

    def power(self, m: re.Match[str]) -> str:
        n = m["n"]
        if n in ("2", "3"):
            said = "squared" if n == "2" else "cubed"
        elif n.isalpha():
            said = f"to the power of {n.upper()}"
        else:
            minus = "minus " * n.startswith("-")
            said = f"to the power of {minus}{number(int(n.strip('+-')))}"
        if self._last.end == m.start():
            self._is(m, None)
        return said

    def minus(self, m: re.Match[str]) -> str | None:
        """Right before a figure, with a space or a sum before it."""
        before = self._text[m.start() - 1] if m.start() else ""
        if m[0] == "−" or not before or before in " \n(\"'“[£$€=+×÷*/<>-–−√:":
            return "minus"
        return None

    def less(self, m: re.Match[str]) -> str | None:
        """2 cats - 1 cat = 1 cat, and 5 - x."""
        if m[0].strip() == "−" or self._in_sum(m.start()):
            return "minus"
        clause = self._text[m.end() :]
        figure = re.match(rf"[£$€]?{_NUM}", clause)
        return "minus" if m[0][0] == " " and figure and "=" in clause else None

    def compare(self, m: re.Match[str]) -> str:
        if not self._in_sum(m.start()):
            raise Unsayable(m[0])
        said = {
            "<": "less than", ">": "greater than", "≤": "less than or equal to",
            "≥": "greater than or equal to", "≠": "not equal to", "≈": "about",
        }[m[0]]  # fmt: skip
        asked = re.search(r"\bis\s[^.!?<>]*$", self._so_far(m.start()), re.IGNORECASE)
        return said if asked else f"is {said}"

    def what(self, m: re.Match[str]) -> str | None:
        """5 + ? = 8"""
        after = self._text[m.end() :].lstrip()[:1]
        if self._in_sum(m.start()):
            return "what" + "?" * (m[0] == "?" and not after)
        return None if m[0] == "?" else "blank"

    def slash(self, m: re.Match[str]) -> str | None:
        so_far, after = self._so_far(m.start()), self._text[m.end() :]
        before = so_far[-1:]
        if after[:1] == "/":
            return None
        if each := re.match(
            r"(?:hour|day|week|month|year|person|night|child)\b", after
        ):
            return "an" if each[0] == "hour" else "a"
        if re.match(r"[(\d]", after) and (before.isdigit() or before == ")"):
            if m[0] == "/" and not self._in_sum(m.start()):
                raise Unsayable(self._text)  # 1/2/3
            return "divided by"
        if (
            self._in_sum(m.start())
            and self._last.end == m.start()
            and after[0] in "(0123456789"
        ):
            return "divided by"  # 10cm/2 = 5cm
        if re.search(r"(?<![^\W\d_])[\da-z)]$", so_far) and re.match(
            r"[\da-z(](?![^\W\d_])", after
        ):
            return "over"  # x/2
        both = so_far.lower().endswith("and") and after.lower().startswith("or")
        return "" if both else "or"

    def hyphen(self, m: re.Match[str]) -> str | None:
        """A 7-year-old, A-levels: no pause. "Grown-ups" stays one word."""
        return "" if self._read_to == m.start() else None

    # ---- letters ----

    def letters(self, m: re.Match[str]) -> str:
        return " ".join(m[0])

    def ruler(self, m: re.Match[str]) -> str | None:
        n = _roman(m["roman"])
        if m["roman"] == "I" and not re.search(
            r"\b(?:King|Queen|Pope)\s$", self._so_far(m.start())
        ):
            return None
        return f"{m['who']} the {nth(n)}"

    def part(self, m: re.Match[str]) -> str:
        return f"{m['what']} {number(_roman(m['roman']))}"

    def an_a(self, m: re.Match[str]) -> str | None:
        """The letter, or the word?"""
        before = self._so_far(m.start()).rstrip(" \"'“‘([")
        if m["star"]:
            return "A star"
        after = re.match(r"\s+([\w']+)", self._text[m.end() :])
        if not after:
            return "A"
        next_word = after[1]
        starts = not before or before[-1] in ".!?…:;\n—"
        letter = (
            "and|or|is|was|to|minor|major|sharp|flat|levels?|stars?|means|looks|sounds|"
            "comes|goes|stands|has"
        )
        if starts:
            return "A" if re.fullmatch(letter, next_word) else "a"
        last = re.search(r"([\w']+)$", before)
        kind = (
            "vitamins?|plan|grade|type|group|section|option|hepatitis|team|class|part|"
            "note|level|letter|point|side|key|row|block|room|answer|an|the|level"
        )
        if last is None or re.fullmatch(kind, last[1], re.IGNORECASE):
            return "A"
        shout = last[1].isupper() and next_word.isupper()
        title = last[1][0].isupper() and next_word[0].isupper()
        return "a" if shout or title else "A"

    def unknown(self, m: re.Match[str]) -> str | None:
        """a + b, and the a of 2a."""
        after = self._text[m.end() :]
        if m[1] == "a" and re.match(r"\s+[a-z]{2}", after):
            return None
        return m[1].upper()


def _roman(text: str) -> int:
    ones = {"I": 1, "V": 5, "X": 10}
    n = [ones[x] for x in text]
    return sum(-a if a < b else a for a, b in zip(n, [*n[1:], 0], strict=True))


_SIZE = {
    "k": 1e3, "K": 1e3, "thousand": 1e3, "m": 1e6, "M": 1e6, "million": 1e6,
    "bn": 1e9, "billion": 1e9, "tn": 1e12, "trillion": 1e12,
}  # fmt: skip


def _just(words: str) -> Callable[[_Reader, re.Match[str]], str]:
    return lambda _reader, _m: words


_NEXT = r"(?=[(√\-−–]*[£$€]?\.?\d)"  # another figure
_Y4 = r"(?P<y>1\d{3}|20\d\d)(?![\d.]\d|\d)"
type _Rule = tuple[str, Callable[[_Reader, re.Match[str]], str | None]]
_WRITTEN: tuple[_Rule, ...] = (
    # what a dash between two figures is, before the second is read
    (rf"\s*(?P<dash>[-−–])\s*(?=(?P<right>[(√]*[£$€]?{_NUM}))", _Reader.dash),
    # figures that aren't a number of anything
    (
        r"(?<![\w.])(?:\+\d{1,3}(?:[ -]\d{2,})+|0\d{2,}(?:[ -]\d{2,})*(?![.,]?\d)"
        r"|\d{3,6}(?:[ -]\d{3,4})*(?![.,]?\d))(?!\w)",
        _Reader.phone,
    ),
    (r"(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)(?!\w|-)", _Reader.written_date),
    (
        r"(?P<d>\d\d?)(?P<s>[/.-])(?P<m>\d\d?)(?P=s)(?P<y>(?:19|20)\d\d)(?!\w|-|/)",
        _Reader.written_date,
    ),
    (r"(?P<d>\d\d?)/(?P<m>\d\d?)/(?P<y>\d\d)(?!\w|-|/)", _Reader.written_date),
    (r"(?P<d>\d\d?)/(?P<m>\d\d?)(?!\w|/)", _Reader.short_date),
    (
        rf"(?:(?P<from>\d\d?){_TH}?\s?[-–]\s?)?{_DAY}{_TH}?(?: of)? {_MONTH}"
        rf"(?:,? {_Y4})?",
        _Reader.day_month,
    ),
    (
        rf"\b{_MONTH} (?:the )?{_DAY}(?P<th>{_TH})?(?!\w|[:.,]\d)"
        rf"(?:[-–](?P<to>\d\d?)(?!\w))?(?:,? {_Y4})?",
        _Reader.month_day,
    ),
    (rf"\b{_MONTH} {_Y4}(?!\w)", _Reader.month_year),
    (
        r"(?P<a>\d+):(?P<b>\d+)(?::(?P<c>\d+))?(?!:?\d)(?P<half>\s?[ap]\.?m\b)?",
        _Reader.ratio,
    ),
    (
        r"(?P<h>\d\d?)(?:[:.](?P<m>\d\d))?(?!\d)\s?"
        r"(?P<half>[ap]m\b|[AP]M\b|[ap]\.m\b(?:\.(?=\s+[a-z]|[,;:?!]))?)",
        _Reader.clock,
    ),
    (r"(?P<h>\d\d?):(?P<m>\d\d)(?!\d)(?P<half>)", _Reader.clock),
    (  # 2.30-4pm
        r"(?P<h>\d\d?)\.(?P<m>[0-5]\d)(?P<half>)"
        r"(?=(?:\s?[-–]\s?| to )\d\d?(?:\.\d\d)?\s?(?:[ap]\.?m|[AP]M)\b)",
        _Reader.clock,
    ),
    (r"(?P<h>\d\d?)\.(?P<m>[0-5]\d)(?![\d%°]|\.\d)(?P<half>)", _Reader.dotted_clock),
    (r"\d+(?:\.\d+){2,}", _Reader.version),
    (r"(?P<n>\d{1,3}(?:,\d{3})+|\d+)(?:'?s)\b", _Reader.plural),
    (rf"(?P<n>\d{{1,3}}(?:,\d{{3}})+|\d+){_TH}\b", _Reader.ordinal),
    (
        rf"(?P<n>\d+)/(?P<d>\d+)(?:\s(?P<thing>{_MEASURES})\b"
        rf"|\s?(?P<unit>{'|'.join(_UNITS)})(?![\w^]))",
        _Reader.fraction_of_one,
    ),
    (
        r"(?:(?P<w>\d+) )?(?P<n>\d+)/(?P<d>\d+)"
        rf"(?:(?![\w/^]|[.,]\d)|(?=(?:{'|'.join(_UNITS)})(?![\w^])))",
        _Reader.fraction,
    ),
    (
        r"(?P<a>1\d{3}|20\d\d)[-–](?P<b>1\d{3}|20\d\d|\d\d)(?![\w,.]\d|\w)",
        _Reader.years,
    ),
    (r"(?:1\d{3}|20\d\d)(?![\d,.]\d|\w)", _Reader.year),
    # how much
    (
        rf"(?P<sign>[£$€])\s?(?P<n>{_NUM})(?:(?P<times>[kKmM]|bn|tn)(?!\w)"
        r"|\s(?P<big>thousand|million|billion|trillion)\b"
        rf"|[-–](?P<to>{_NUM})(?![\w/=]))?",
        _Reader.money,
    ),
    (r"(?P<ft>\d)'(?P<in>\d\d?)(?:\"|'')?(?!\w)", _Reader.feet_inches),
    (rf"(?P<n>{_NUM})(?P<times>[kKmM]|bn|tn)(?!\w)", _Reader.millions),
    (r"(?P<n>\d*\.\d+)s\b", _Reader.seconds),
    (r"(?P<n>\d+) in\b(?!\s+[a-z])", _Reader.inches),
    (rf"(?P<n>{_NUM}){_UNIT}", _Reader.amount),
    (r"0(?!\d|[.,]\d)", _Reader.nil),
    (_NUM, _Reader.plain),
    (rf"\s?(?P<u>{'|'.join(_BY_LENGTH)})(?![\w^])", _Reader.unit),
    # signs
    (r"√\s*", _just("the square root of")), (r"π", _just("pi")),
    # Not the x of 2x-3.
    (rf"\s*(?:[xX](?!-)\s*|\*\s*|×\s*){_NEXT}", _Reader.times),
    (r"\s?[xX](?=\s+[a-z])", _Reader.as_big),
    (r"\s?r\s?(?=\d)", _Reader.remainder),
    (r"\^(?P<n>[+-]?\d+|[a-z](?![a-z]))", _Reader.power),
    (rf"[-−–]{_NEXT}", _Reader.minus),
    (r"\s*[-−–]\s*", _Reader.less),
    (r"[<>≤≥≠≈]", _Reader.compare),
    (r"\?|(?<!\w)_+(?!\w)", _Reader.what),
    (r"\s+/\s+|/", _Reader.slash),
    (r"(?:#|\b[Nn]o\.\s?)(?=\d)", _just("number")),
    (r"\bpp?\.\s?(?=\d)", _just("page")),
    (r"~\s?(?=[£$€]?\d)", _just("about")),
    (r"×", _just("times")), (r"÷", _just("divided by")), (r"\+", _just("plus")),
    (r"=", _just("equals")), (r"±", _just("plus or minus")), (r"&", _just("and")),
    (r"%", _just("percent")), (r"£", _just("pounds")), (r"\$", _just("dollars")),
    (r"€", _just("euros")), (r"°", _just("degrees")), (r"@", _just("at")),
    # letters
    (rf"\b(?P<who>{_KINGS}) {_ROMAN}", _Reader.ruler),
    (
        rf"\b(?P<what>War|Part|Chapter|Act|Volume|Book|Phase|Type) {_ROMAN}"
        r"(?!'|\s(?:am|was|will|think|have|had)\b)",
        _Reader.part,
    ),
    (r"\bmc(?=\^)", _just("M C")),
    (r"\bWW(?:II|2)\b", _just("World War two")),
    (r"\bWW(?:I|1)\b", _just("World War one")),
    (r"\b[A-Z]{1,4}(?=\d)", _Reader.letters),
    (r"(?<=\d)[A-Z]{1,3}\b", _Reader.letters),
    (r"\bA(?P<star>\*)?(?![\w'*])", _Reader.an_a),
    (r"(?<=\d)([a-z])(?![\w'])", _Reader.unknown),
    (r"(?<![A-Za-z0-9_'])([a-z])(?=\s*[+=×÷*^<>]|/\d|\s*[-−–]\s*\d)", _Reader.unknown),
    (r"(?<=[+=×÷*<>] )([a-z])(?![\w'])", _Reader.unknown),
    (r"[-–](?=\d)", _just("")),  # COVID-19
    (r"[-–](?=\w)", _Reader.hyphen),
)  # fmt: skip
_LETTERS = re.compile(r"[^\W\d_]+")
_RULES = tuple((re.compile(pattern), rule) for pattern, rule in _WRITTEN)
