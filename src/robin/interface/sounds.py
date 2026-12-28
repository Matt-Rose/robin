"""Words into the sounds that his voice makes. No word is ever left out.

    sounds = Sounds(dictionary, guess, names)
    spelt = sounds.of("Shall I ask Xanthe?")
    spelt.sounds           # "ʃˌal ˌI ˈask zˈanθi?", whatever stands for each word
    spelt.guessed          # ("Xanthe",): nobody has checked how these are said

`names` are how the people's names are said, and any other words that an adult has put
right: they win. Then comes a British dictionary, then `guess`. **A word that even that
can't say raises Unsayable, before anything is spoken.** The voice itself would leave it
out without telling anybody (order 14).

The alphabet is that of Kokoro's dictionary, misaki: one letter for a sound, so "A" is
the vowel in "day", and a stress mark comes just before its vowel. `from_ipa` turns the
usual phonetic alphabet into it. Figures and signs become words first: figures.py.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from robin.interface.figures import Unsayable, in_words

type Entry = str | Mapping[str, str | None]  # more than one, if it depends on its use

VOWELS = frozenset("AIQWYaiuɑɒɔəɐɛɜɪʊʌᵊ")
CONSONANTS = frozenset("bdfhjklmnpstvwzðŋɡɹʃʒʤʧθ")
STRESS = "ˈˌ"
HELD = "ʔ"  # the voice stops, and there's no sound of its own. Only in _OWN
SOUNDS = VOWELS | CONSONANTS | frozenset(STRESS + "ː" + HELD)
PAUSES = ",.!?;:—…"


@dataclass(frozen=True)
class Spelt:
    sounds: str
    guessed: tuple[str, ...] = ()


# ---- the phonetic alphabet ----

# The longest first.
_IPA = {
    "eɪ": "A", "aɪ": "I", "aʊ": "W", "əʊ": "Q", "oʊ": "Q", "ɔɪ": "Y", "eə": "ɛː",
    "dʒ": "ʤ", "tʃ": "ʧ", "iə": "ɪə", "ɛə": "ɛː", "l̩": "ᵊl", "n̩": "ᵊn", "m̩": "ᵊm",
    "ʌɪ": "I", "ɑʊ": "W", "ɛɪ": "A", "g": "ɡ", "r": "ɹ", "e": "ɛ", "æ": "a",
    "ɝ": "ɜː", "ɚ": "ə", "ɫ": "l", "ʍ": "w", "x": "k", "ç": "h", "ɾ": "t", "ʔ": "t",
    "ᵻ": "ɪ", "ɨ": "ɪ", "o": "ɔ", "y": "uː", "ʉ": "u", "ɬ": "l", "'": "ˈ", "ɐ": "ə",
}  # fmt: skip
_SILENT = re.compile(r"[\s./\[\]|‿͜͡ʰʲ‍()]|̃|̯")
_IPA_AT = re.compile("|".join(sorted(map(re.escape, _IPA), key=len, reverse=True)))


def _placed(sounds: str) -> str:
    """Each stress mark just before its vowel, and not before the whole syllable."""
    out, waiting = "", ""
    for x in sounds:
        if x in STRESS:
            waiting = x if waiting != STRESS[0] else waiting
            continue
        if x in VOWELS:
            out, waiting = out + waiting, ""
        out += x
    return out


def from_ipa(ipa: str) -> str:
    """Unsayable, if there's a mark in it that isn't known, or no sound at all."""
    text = unicodedata.normalize("NFC", ipa).replace(":", "ː")
    text = _IPA_AT.sub(lambda m: _IPA[m[0]], _SILENT.sub("", text))
    sounds = _placed(text)
    if not sounds or not set(sounds) <= SOUNDS:
        raise Unsayable(ipa)
    if not any(x in VOWELS for x in sounds):
        raise Unsayable(ipa)
    return sounds


# ---- a word that's said two ways ----

_AFTER_TO = frozenset(
    "to i you we they can could will would shall should may might must don't didn't "
    "doesn't won't can't couldn't wouldn't shouldn't let's i'll you'll we'll they'll "
    "he'll she'll please who and never always just".split()
)
_AFTER_A = frozenset(
    "a an the my your his her our their its this that these those some any no every "
    "each another of one two three new old big little good what's".split()
)
_HAVE = frozenset(
    "have has had i've you've we've they've he's she's was were be been is are it's "
    "having already ever i'd you'd".split()
)
_AFTER_THAT = frozenset(["", "one", "way", "is", "was", "time", "day", "bit"])
_LIVE_IN = frozenset("in on at with here there near under together alone by".split())


def _use(word: str, before: str, after: str, options: Mapping[str, str | None]) -> str:
    """What the dictionary calls this use of it. It's a rule of thumb: wrong, it's still
    a word, only an odd one."""
    word = word.lower()
    if word == "that":
        return "DT" if after in _AFTER_THAT else "DEFAULT"
    if word == "used":
        return "VBD" if after == "to" and before not in _HAVE - {"i'd"} else "DEFAULT"
    if word == "read":
        return "VBN" if before in _HAVE else "DEFAULT"
    if word in ("live", "lives") and "VERB" in options:
        verb = before in _AFTER_TO | {"that", "people"} or after in _LIVE_IN
        return "VERB" if verb and before not in _AFTER_A else "DEFAULT"
    if word == "close":
        verb = before in _AFTER_TO or before == "" and after != "to"
        return "VERB" if verb or after in _AFTER_A else "DEFAULT"
    if before in _AFTER_A:
        return "NOUN" if "NOUN" in options else "DEFAULT"
    if before in _AFTER_TO and "VERB" in options:
        return "VERB"
    return "DEFAULT"


# ---- words ----

_LETTERS = {"Z": "zˈɛd"}  # misaki's British dictionary has the American one
# What the dictionary lacks or has wrong. More belong here only if they're for anybody:
# a family's own are in its folder.
_OWN: Mapping[str, Entry] = {
    "robin": "ɹˈɒbɪn", "café": "kˈafA", "tv": "tˌiːvˈiː", "ok": "ˌQkˈA",
    "wi-fi": "wˈIfˌI", "wifi": "wˈIfˌI", "shh": "ʃʃˈə",
    # A hum has no vowel. With one in it, "hmm" was "hem". Fewer Ms, and he adds one.
    "hmm": "hmmm", "mm": "mmmm",
    # He swallowed this T: "twenny". ʔ stops the voice before it. "Ninety" needs none.
    "twenty": "twˈɛnʔti", "twentieth": "twˈɛnʔtiɪθ",
    "seventy": "sˈɛvnʔti", "seventieth": "sˈɛvnʔtiɪθ",
    "minus": "mˈInəs", "lego": "lˈɛɡQ", "i": "ˌI", "naive": "nIˈiːv",
    "papier-mache": "pˌapiAmˈaʃA",
}  # fmt: skip
# Letters, and the vowel signs that Python doesn't count as such: "नमस्ते".
_L = r"(?:[^\W\d_]|[\u0300-\u036f\u0900-\u0903\u093a-\u094f])"
_TOKEN = re.compile(rf"{_L}+(?:['-]{_L}+)*'?|[,.!?;:—…–()।]+|-+|\s+|.", re.S)


def _plain(word: str) -> str:
    """The same for every way of writing it, his and an adult's."""
    return unicodedata.normalize("NFKC", word).lower().replace("’", "'")


_HUM = re.compile("(h?)m{2,}")


def _hum(word: str) -> str:
    """It's "hmm", however many Ms somebody writes."""
    return _HUM.sub(r"\1mm", word) if _HUM.fullmatch(word) else word


def _spelt_out(c: str) -> bool:
    return unicodedata.category(c)[0] in "LM"


def _s(stem: str) -> str:
    if stem[-1] in "ptkfθ":
        return f"{stem}s"
    return f"{stem}ɪz" if stem[-1] in "szʃʒʧʤ" else f"{stem}z"


def _ed(stem: str) -> str:
    if stem[-1] in "td":
        return f"{stem}ɪd"
    return f"{stem}t" if stem[-1] in "pkfθʃsʧ" else f"{stem}d"


_ENDINGS: Mapping[str, Callable[[str], str]] = {
    "'s": _s, "'ll": lambda x: f"{x}ᵊl", "'ve": lambda x: f"{x}əv",
    "'re": lambda x: f"{x}ə", "n't": lambda x: f"{x}ᵊnt",
    "'d": lambda x: f"{x}ɪd" if x[-1] in "td" else f"{x}d",
}  # fmt: skip


def _softer(sounds: str) -> str:
    return sounds.replace("ˌ", "").replace("ˈ", "ˌ")


class Sounds:
    def __init__(
        self,
        dictionary: Mapping[str, Entry],
        guess: Callable[[str], str],  # of one word, in the usual phonetic alphabet
        names: Mapping[str, str] | None = None,  # in that alphabet too
    ) -> None:
        """Unsayable, if one of the `names` can't be said as it's written."""
        self._known = dictionary
        self._guess = guess
        own = {
            " ".join(_plain(k).split()): from_ipa(v) for k, v in (names or {}).items()
        }
        self._names = own
        long = sorted((k for k in own if not k.isalpha()), key=len, reverse=True)
        self._long = re.compile(
            rf"(?<!\w)(?:{'|'.join(map(re.escape, long))})(?:'s?)?(?!\w)"
            if long
            else r"(?!)",
            re.IGNORECASE,
        )

    def of(self, words: str) -> Spelt:
        parts = self._parts(words)
        text = [_plain(x) for x in parts if _spelt_out(x[0])]
        text = ["", *text, ""]
        at = len(text) - 1
        out: list[str] = []
        guessed: list[str] = []
        next_vowel: bool | None = None  # None: nothing follows, or a pause does
        for part in reversed(parts):
            if not _spelt_out(part[0]):
                out.append(self._between(part))
                if out[-1].strip():
                    next_vowel = None
                continue
            at -= 1
            said = self._word(part, text[at - 1], text[at + 1], next_vowel, guessed)
            next_vowel = next((x in VOWELS for x in said if x not in STRESS), None)
            out.append(said)
        sounds = "".join(reversed(out))
        sounds = re.sub(r"\s+(?=[,.!?;:…])", "", sounds)
        sounds = re.sub(r"[,;:]+(?=[,.!?;:…—])", "", sounds)
        sounds = re.sub(r"(?<=[,.!?;:…])(?=[^\s,.!?;:…])", " ", sounds)
        sounds = " ".join(sounds.split()).strip(" ,")
        if not set(sounds) & (VOWELS | CONSONANTS):  # "Psst" has no vowel
            raise Unsayable(words)
        return Spelt(sounds, tuple(reversed(guessed)))

    def _parts(self, words: str) -> list[str]:
        """Words and what's between them. A name of more than one word stays whole."""
        words = in_words(words)  # once, and on all of it: what's round a figure counts
        out: list[str] = []
        last = 0
        for m in self._long.finditer(words):
            out += [*_TOKEN.findall(words[last : m.start()]), m[0]]
            last = m.end()
        return out + _TOKEN.findall(words[last:])

    def _between(self, part: str) -> str:
        if part.isspace():
            return " "
        if set(part) <= {"-", "–"}:
            return "—"
        if set(part) <= set("()।"):
            return "." if "।" in part else ","
        if set(part) <= set(PAUSES + "–()।"):
            if len(part) == 1:
                return part
            return next((x for x in "?!….—;:," if x in part), ",")
        if part in "\"'“”¿¡`":
            return ""
        raise Unsayable(part)

    # ---- one word ----

    def _word(
        self,
        word: str,
        before: str,
        after: str,
        next_vowel: bool | None,
        guessed: list[str],
    ) -> str:
        plain = _plain(word)
        if name := self._name(plain):
            return name
        if len(word) == 1 and next_vowel is None:
            return self._letter(word) or self._guessed(word, guessed)
        if word == "a":  # and "A" is the letter: figures.py has seen to it
            return "ə"
        match plain:
            case "the":
                return "ði" if next_vowel else "ðə"
            case "to" if next_vowel is not None:
                return "tʊ" if next_vowel else "tə"
            case "an":
                return "ən"
            case "in":
                return "ˈɪn" if next_vowel is None else "ɪn"
            case _:
                pass
        use = (before, after, next_vowel)
        if said := self._look_up(word, use) or self._in_letters(word):
            return said
        if "-" in word:  # "grown-ups", as one word with one stress
            parts = [x for x in word.split("-") if x]
            said = [self._word(x, before, after, next_vowel, guessed) for x in parts]
            return "".join([said[0], *map(_softer, said[1:])])
        return self._guessed(word, guessed)

    def _guessed(self, word: str, guessed: list[str]) -> str:
        guessed.append(word)
        try:
            return from_ipa(self._guess(word.lower()))
        except Unsayable:
            raise Unsayable(word) from None

    def _name(self, plain: str) -> str | None:
        if plain in self._names:
            return self._names[plain]
        for end in ("'s", "s'", "'", "s", "'ll", "'d", "'ve", "'re"):
            if plain.endswith(end) and (
                name := self._names.get(plain.removesuffix(end))
            ):
                return _ENDINGS.get(end, _s)(name)
        return None

    def _entry(self, word: str, use: tuple[str, str, bool | None]) -> str | None:
        plain = _hum(word.lower())
        bare = "".join(
            x for x in unicodedata.normalize("NFD", plain) if x.isalpha() or x in "'-"
        )
        entry = _OWN.get(plain)
        for form in (word, plain, plain.capitalize(), bare, bare.capitalize()):
            entry = entry or self._known.get(form)
        entry = entry or _OWN.get(bare)
        if entry is None or isinstance(entry, str):
            return entry
        before, after, next_vowel = use
        if next_vowel is None and entry.get("None"):
            return entry["None"]
        return entry.get(_use(word, before, after, entry)) or entry["DEFAULT"]

    def _look_up(self, word: str, use: tuple[str, str, bool | None]) -> str | None:
        if len(word) == 1 and word != "I":
            return self._letter(word)
        if said := self._entry(word, use):
            if len(word) > 1 and word.isupper() and "ˈ" not in said:
                return _placed("ˈ" + said.replace("ˌ", ""))  # IT, not it
            if word[0].isupper() and not set(said) & set(STRESS):
                return _placed(f"ˌ{said}")  # the first word is never quite unstressed
            return said
        plain = word.lower()
        for end, ending in _ENDINGS.items():
            if plain.endswith(end) and len(plain) > len(end):
                stem = word[: -len(end)]
                said = self._name(stem.lower()) or self._look_up(stem, use)
                said = said or self._in_letters(stem)
                return ending(said) if said else None
        if plain.endswith("'"):
            return self._look_up(word[:-1], use)
        for stem, ending in self._stems(plain):
            if said := self._entry(stem, use):
                return ending(said)
        return None

    @staticmethod
    def _stems(word: str) -> Iterable[tuple[str, Callable[[str], str]]]:
        if len(word) > 2 and word.endswith("s") and not word.endswith("ss"):
            yield word[:-1], _s
            if word.endswith("ies"):
                yield f"{word[:-3]}y", _s
            elif word.endswith("es"):
                yield word[:-2], _s
        if len(word) > 4 and word.endswith("ed"):
            yield from ((x, _ed) for x in (word[:-1], word[:-2]))
            if word.endswith("ied"):
                yield f"{word[:-3]}y", _ed
            if word[-3] == word[-4]:
                yield word[:-3], _ed
        if len(word) > 5 and word.endswith("ing"):

            def ing(stem: str) -> str:
                # A silent R comes back: "stirring".
                return stem + "ɹɪŋ" if word[-4] == "r" else stem + "ɪŋ"

            yield from ((x, ing) for x in (word[:-3], f"{word[:-3]}e"))
            if word[-4] == word[-5]:
                yield word[:-4], ing

    def _letter(self, letter: str) -> str | None:
        plain = unicodedata.normalize("NFD", letter)[0].upper()
        said = _LETTERS.get(plain) or self._known.get(plain)
        return said if isinstance(said, str) else None

    def _in_letters(self, word: str) -> str | None:
        """BBC, one letter at a time."""
        if not (word.isupper() and word.isalpha() and 2 <= len(word) <= 5):
            return None
        letters = [self._letter(x) for x in word]
        if not all(letters):
            return None
        said = [_softer(x or "") for x in letters[:-1]]
        return "".join(said) + (letters[-1] or "")
