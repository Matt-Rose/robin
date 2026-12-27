"""Figures into the words that a person in Britain would say. A closed list of plain
forms: `_said` has them all, and anything else that has a figure in it is Unsayable.

    in_words("At 7.30pm, for £5.")    # "At seven thirty P M, for five pounds."

**A wrong number, said with confidence, is worse than a sentence that isn't said.** And
it costs little: he's told, and says it again in words (order 40). So add a form only
if he really writes it and there's one way to read it. What's read is everything between
two spaces, but for the punctuation round it.
"A" is the letter, and "a" the word. What's said and refused: test/interface_written.py.
"""

import re
import unicodedata


class Unsayable(ValueError):
    """There's something in it that his voice has no sound for, or no sure reading."""

    def __init__(self, word: str) -> None:
        super().__init__("a word that can't be said")  # which one is private
        self.word = word


_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_BIG = (10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")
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
    size, name = next(x for x in _BIG if n >= x[0])
    rest = n % size
    joint = " and " if rest < 100 else " "
    return f"{number(n // size)} {name}" + (joint + number(rest)) * bool(rest)


def nth(n: int) -> str:
    *before, last = number(n).split()
    last = f"{last[:-1]}ieth" if last[-1] == "y" else _NTH.get(last, f"{last}th")
    return " ".join([*before, last])


def _pair(a: int, b: int) -> str:
    return f"{number(a)} oh {_ONES[b]}" if b < 10 else f"{number(a)} {number(b)}"


def _year(n: int) -> str:
    if n % 1000 < 10:
        return number(n)
    if n % 100 == 0:
        return f"{number(n // 100)} hundred"
    return _pair(n // 100, n % 100)


def _amount(written: str) -> str:
    whole, _, rest = written.replace(",", "").partition(".")
    after = " ".join("nought" if x == "0" else _ONES[int(x)] for x in rest)
    if not rest:
        return number(int(whole))
    return f"{number(int(whole)) if int(whole) else 'nought'} point {after}"


# What a number may be of. Only then is a long one surely an amount, or "10-15" said.
_COUNTED = frozenset(
    "seconds minutes hours days nights weeks months years times people children adults "
    "metres centimetres millimetres kilometres miles feet inches grams kilos litres "
    "millilitres degrees pounds pages steps words million billion thousand".split()
)
# What may come after a telephone number or a year, since nobody counts these.
_FREE = frozenset(
    "if now straight yourself and or from when any at where they you so who for free "
    "because right even with then immediately first again today tonight instead unless "
    "until while as but to in please there before after he she the was is were".split()
)
_CALL = frozenset("ring call phone dial text".split())
_GRADES = frozenset("vitamin letter level grade an".split())
_IN = frozenset("in since until by before after from to year summer winter".split())
_MONTHS = frozenset(
    "january february march april may june july august september october november "
    "december jan feb apr jun jul aug sept oct nov dec".split()
)
_OPENS, _CLOSES = "([\"'“¿¡", ".,;:!?…)]\"'”"

_WHOLE = r"(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3}){1,4})"
_CLOCK = re.compile(r"(\d\d?)(?:([:.])([0-5]\d))?([ap]m)?", re.IGNORECASE)
_NUMBER = re.compile(rf"{_WHOLE}(?:\.\d+)?")
_WHAT = {"p": "P", "%": "percent", "°": "degrees", "°C": "degrees Celsius"}
_OF = re.compile(rf"({_NUMBER.pattern})({'|'.join(_WHAT)})")


def tidy(text: str) -> str:
    """One way of writing each thing. 5² would turn into 52, so it's Unsayable."""
    for x in text:
        if not x.isdecimal() and re.search(r"\d", unicodedata.normalize("NFKC", x)):
            raise Unsayable(x)
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    return text.replace("...", "…").replace("&", " and ")


def in_words(text: str) -> str:
    """With its figures as they're said, and each "A" as the letter or the word."""
    text = tidy(text)
    text = re.sub(r"(?<=\d) (?=[ap]\.?m\b|[°%])", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(\d[ap])\.m\b(?:\.(?=\s+[a-z]))?", r"\1m", text)
    parts = re.split(r"(\s+)", text)
    return "".join(_Parts(parts[::2]).said(parts[1::2]))


class _Parts:
    """What's between the spaces."""

    def __init__(self, parts: list[str]) -> None:
        rest = [x.lstrip(_OPENS) for x in parts]
        self._bare = [x.rstrip(_CLOSES) for x in rest]
        self._ends = [
            (x[: len(x) - len(y)], y[len(z) :])
            for x, y, z in zip(parts, rest, self._bare, strict=True)
        ]
        self._phone = -9  # the last part of the last telephone number

    def said(self, spaces: list[str]) -> list[str]:
        out, at = [""], 0
        while at < len(self._bare):
            words, more = self._one(at)
            last = at + more
            out += [
                self._ends[at][0],
                words,
                self._ends[last][1],
                *spaces[last : last + 1],
            ]
            at = last + 1
        return out

    def _word(self, at: int, side: int) -> str:
        """The next one, or the one before. "" if there's any punctuation between."""
        a, b = (at, at + 1) if side > 0 else (at - 1, at)
        if a < 0 or b >= len(self._bare) or self._ends[a][1] or self._ends[b][0]:
            return ""
        return self._bare[at + side]

    def _one(self, at: int) -> tuple[str, int]:
        """What's said for this one, and how many more it took."""
        text = self._bare[at]
        if text in ("a", "A"):
            last = at == len(self._bare) - 1 or set(self._ends[at][1]) & set(".!?")
            kind = self._word(at, -1).lower() in _GRADES
            return "A" if last or kind or self._word(at, 1) == "M" else "a", 0
        if re.fullmatch("[IVX]{2,}", text):
            raise Unsayable(text)  # "Henry VIII"
        if not re.search(r"\d", text):
            return re.sub(r"^A-(levels?)$", r"A \1", text), 0
        for side in (-1, 1):  # "5 - 3", "7 x 8", "5 km"
            word = self._word(at, side)
            beyond = self._word(at + side, side) if word in tuple("-−–—xX") else ""
            unit = side > 0 and word.islower() and not re.search("[aeiouy]", word)
            if re.search(r"\d", beyond) or word in ("x", "min", "L") or unit:
                raise Unsayable(text)
        before, after = self._word(at, -1).lower(), self._word(at, 1)
        said = self._telephone(at, before) or self._said(text, before, after)
        if said is None or re.search(r"\d", self._word(at + said[1], 1)):
            raise Unsayable(text)  # and "100 200" could be anything
        return said

    def _telephone(self, at: int, before: str) -> tuple[str, int] | None:
        """Figure by figure, with a pause between the groups."""
        text = self._bare[at]
        also = self._phone == at - 1 - (before in ("or", "and"))  # "(0123) 4000"
        called = before in _CALL or also or text[0] == "0"
        back = at
        while before in ("on", "to") and self._word(back, -1) and not called:
            back -= 1  # "ring them on 555"
            called = self._bare[back].lower() in _CALL and at - back < 6
        if not re.fullmatch(r"\d{3,}", text) or not (called or before == "on"):
            return None
        last = at
        while re.fullmatch(r"\d{3,}", self._word(last, 1)):
            last += 1
        if not called and last == at:
            return None  # "on 200 days"
        if self._word(last, 1).lower() not in _FREE | {""}:
            raise Unsayable(text)
        self._phone = last
        groups = ",".join(self._bare[at : last + 1])
        said = re.sub(r"\d", lambda m: f" {_ONES[int(m[0])]}", groups)
        return said.replace("zero", "oh").strip(), last - at

    @staticmethod
    def _said(text: str, before: str, after: str) -> tuple[str, int] | None:
        """All the forms but telephone numbers. `before` and `after` are the words."""
        next_word = after.lower()
        dated = before in _MONTHS or next_word in _MONTHS - {"may"} or after == "May"
        if m := re.fullmatch(r"A(\d\d?)", text):
            return f"A {number(int(m[1]))}", 0
        if m := re.fullmatch(r"([1-9]\d{0,2})[-–]([1-9]\d{0,2})", text):
            rises = int(m[1]) < int(m[2]) and next_word in _COUNTED
            return (f"{_amount(m[1])} to {_amount(m[2])}", 0) if rises else None
        if m := re.fullmatch(r"([1-9]\d{0,3})(st|nd|rd|th)", text):
            n = int(m[1])
            return (nth(n), 0) if nth(n)[-2:] == m[2] and not dated else None
        if before == "a" and re.search("[£°]", text):
            return None  # "a £5 note" is a five pound one
        if m := re.fullmatch(rf"£({_WHOLE})(?:\.(\d\d))?", text):
            pounds, pence = m[1], int(m[2] or 0)
            if next_word in ("million", "billion"):
                said = f"{_amount(pounds)} {next_word} pounds"
                return None if m[2] else (said, 1)
            if pounds == "0" and pence:
                return f"{number(pence)} {'penny' if pence == 1 else 'pence'}", 0
            said = f"{_amount(pounds)} pound{'s' * (pounds != '1')}"
            return said + f" {number(pence)}" * bool(pence), 0
        if m := _OF.fullmatch(text):
            what = _WHAT[m[2]].replace("degrees", f"degree{'s' * (m[1] != '1')}")
            return f"{_amount(m[1])} {what}", 0
        if (m := _CLOCK.fullmatch(text)) and (m[4] or m[2] == ":"):
            hour, minute, half = int(m[1]), int(m[3] or 0), m[4]
            if not 0 < hour < (13 if half or not minute else 24):
                return None
            end = f" {half[0].upper()} M" if half else " o'clock" * (not minute)
            return (_pair(hour, minute) if minute else number(hour)) + end, 0
        if not _NUMBER.fullmatch(text):
            return None
        n = float(text.replace(",", ""))
        if "." in text:  # 7.30 may be a time
            return None if n >= 1 and _CLOCK.fullmatch(text) else (_amount(text), 0)
        if re.fullmatch(r"1\d{3}|20\d\d", text) and before in _IN | _MONTHS:
            # "In 1969 people walked there": a year, or how many people?
            year = not after or next_word in _FREE or after.istitle()
            return (_year(int(n)), 0) if year else None
        if dated or (before in _CALL and n > 9):
            return None
        # "Ask the 555 operator": long and with nothing counted, it's refused.
        sure = n < 100 or (n % 100 == 0 and before != "on") or "," in text
        return (_amount(text), 0) if sure or next_word in _COUNTED else None
