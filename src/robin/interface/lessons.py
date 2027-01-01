"""An adult teaches him their voice, by reading some sentences to him, or by saying them
after him (repeating.py).

    lessons = Lessons(record, adults, clock)
    lessons.heard(utterance)        # was it the sentence that they were to read? A Read

They begin it on their own page, after proving that it's them, and the page shows one
sentence at a time. **Only what matches that sentence is learnt from.** So a child who
says something in between isn't taken for them. Somebody else could still read it out,
and the page says so. They read it to him and not to the phone, because he should learn
it through the ears that he'll know it by.

What's kept is 256 numbers for each sentence, for the Mac's owner only, and no sound.
The page is another program: it asks over a socket, as for his wheels (reins.py).
"""

import asyncio
import json
import re
import socket
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from enum import Enum, auto
from pathlib import Path
from typing import Any

import numpy as np

from robin.between import How
from robin.interface.hearing import Utterance
from robin.interface.learnt import Numbers, average
from robin.interface.whose_voice import file

LINES = (
    "The kettle is on, and there are two clean cups beside the bread.",
    "We walked down to the river this morning, and the water was very high.",
    "Please remember to shut the garden gate when you come in.",
    "I think it will rain by five o'clock, so take a coat with you.",
    "There is a box of old photographs under the stairs.",
    "She bought six oranges, a loaf of bread and some yellow flowers.",
    "The train was late again, but we found a seat near the window.",
    "Could somebody turn the music down while I am on the phone?",
)
LASTS = 600.0  # s that it may take. After that it's over, and nothing is kept
ALIKE = 0.8  # of the letters, or it wasn't that sentence
SOME = 3  # words, or it isn't the first part of anything
ENOUGH = 2.0  # s of voice in a sentence
# Each has to be at least this much like half of the others, or it's somebody else's.
# Likeness to the average of the others wasn't enough: if two people took turns, each
# of them was a part of that average.
SAME = 0.4
NAME = "voices"
MOST = 1000  # bytes in a line
WAITS = 1.0  # s that the page waits for him
UNKEPT = "it couldn't be kept on the Mac"
FAILED = {  # why one that he gave aloud came to nothing, for the page
    How.DONE: UNKEPT,
    How.STOPPED: "it was stopped, or he heard nobody",
    How.COULDNT: "he couldn't hear you well enough. Come closer, and wait until he has "
    "finished each sentence",
    How.MIXED: "it didn't sound like one person all through",
}


class Silent(Exception):
    """His program doesn't answer."""


class Read(Enum):
    """Something that was said is the sentence that they were to read, or the first part
    of it."""

    EXACTLY = auto()  # so nobody else has to hear it
    NEARLY = auto()  # he misheard it, or there's more in it: "help me", say


@dataclass(frozen=True)
class Now:
    """How a lesson stands, for the page."""

    person: str = field(default="", repr=False)  # whose it is. "": there's none
    line: str = ""  # to be read next
    done: int = 0
    of: int = len(LINES)
    why: str = ""  # the last thing that he heard didn't count, because
    aloud: bool = False  # he says each sentence, and they say it after him
    over: bool = False  # it came to nothing, and `why` says so


def _letters(words: str) -> str:
    words = words.lower().replace("5", "five").replace("6", "six")
    return " ".join(re.findall(r"[a-z]+", words.replace("'", "")))


def reads(words: str, line: str) -> bool:
    return SequenceMatcher(None, _letters(words), _letters(line)).ratio() >= ALIKE


def _word_for_word(words: str, line: str) -> bool:
    """And it may be the first part. Every word counts here, in any alphabet, and every
    figure."""
    said, whole = (
        re.findall(r"\w+", re.sub("['’]", "", x.lower())) for x in (words, line)
    )
    return said == whole[: len(said)]


def begins(words: str, line: str) -> bool:
    """Is it the first part of it? They may stop for breath, and he doesn't know then
    that more will come."""
    said, whole = _letters(words), _letters(line)
    return len(said.split()) >= SOME and reads(said, whole[: len(said)])


def compared(words: str, line: str) -> Read | None:
    """None: it's something else."""
    if not (reads(words, line) or begins(words, line)):
        return None
    return Read.EXACTLY if _word_for_word(words, line) else Read.NEARLY


def odd_ones(each: Numbers) -> list[int]:
    """Which of these sentences don't sound like one person with the rest."""
    alike = each @ each.T
    half = [np.median(np.delete(x, i)) for i, x in enumerate(alike)]
    return [i for i, x in enumerate(half) if not x >= SAME]


def sounds_like(voice: Numbers, each: Numbers) -> bool:
    """Do these sentences, taken together? Here too, half of them may be less so."""
    return bool(np.median(each @ voice) >= SAME)


class Lessons:
    def __init__(
        self,
        record: Path,
        adults: Mapping[str, str],
        clock: Callable[[], float],
        lines: Sequence[str] = LINES,
    ) -> None:
        self._record, self._adults, self._clock = record, adults, clock
        self._lines = lines
        self._end()

    def _end(self) -> None:
        self._person = self._why = ""
        self._aloud = False
        self._done = 0  # of one that he gives aloud
        self._failed: Now | None = None
        self._until = 0.0
        self._got: dict[int, Numbers] = {}

    @property
    def on(self) -> bool:
        if self._person and self._clock() >= self._until:
            self._end()
        return bool(self._person)

    def _next(self) -> int:
        return next(i for i in range(len(self._lines)) if i not in self._got)

    def now(self) -> Now:
        if not self.on:
            return self._failed or Now()
        if self._aloud:
            return Now(self._person, done=self._done, aloud=True)
        line = self._lines[self._next()]
        return Now(self._person, line, len(self._got), len(self._lines), self._why)

    def begin(self, person: str, aloud: bool = False) -> bool:
        """One at a time: False if somebody else is in the middle of theirs. `aloud`:
        he says the sentences himself, as in repeating.py, and senses.py sees to it."""
        if person not in self._adults or (self.on and self._person != person):
            return False
        self._end()
        self._person, self._until = person, self._clock() + LASTS
        self._aloud = aloud
        return True

    # ---- one that he gives aloud ----

    @property
    def aloud(self) -> bool:
        return self.on and self._aloud

    def goes_on(self, done: int) -> None:
        self._done = done

    def over(self, how: How, voice: Numbers | None) -> bool:
        """True: he knows their voice now. OSError, if it can't be kept."""
        person = self._person
        if how is How.DONE and voice is not None:
            self._keep(voice)
            return True
        self._end()
        self._failed = Now(person, why=FAILED[how], aloud=True, over=True)
        return False

    # ---- one that they read ----

    def broke(self) -> None:
        """What he has can't be kept. They may read the last one again."""
        if self._aloud:
            person = self._person
            self._end()
            self._failed = Now(person, why=UNKEPT, aloud=True, over=True)
            return
        if self._got:
            self._got.popitem()
        self._why = UNKEPT

    def stop(self, person: str) -> None:
        if self._person == person:
            self._end()

    def read(self, words: str) -> Read | None:
        """None: it's something else."""
        if not self.on or self._aloud:
            return None
        return compared(words, self._lines[self._next()])

    def heard(self, u: Utterance) -> Read | None:
        """As `read`, and he learns from it. OSError, if it can't be kept."""
        if (read := self.read(u.words)) is None:
            return None
        if not reads(u.words, self._lines[self._next()]):
            self._why = "he only heard the first part of it"
        elif u.while_speaking:
            self._why = "he was speaking himself. Wait until he has finished"
        elif not u.voices or sum(x.seconds for x in u.voices) < ENOUGH:
            self._why = "he heard too little of it. Come closer, or read more slowly"
        else:
            self._why = ""
            each = np.stack([x.numbers for x in u.voices])
            self._got[self._next()] = average(each)
            if len(self._got) == len(self._lines):
                self._all()
        return read

    def _all(self) -> None:
        """Kept, if they all sound like one person."""
        got = np.stack([self._got[i] for i in range(len(self._lines))])
        for i in odd_ones(got):
            del self._got[i]
        if len(self._got) < len(self._lines):
            self._why = "some of it didn't sound like the rest. Read this one again"
            return
        self._keep(got)

    def _keep(self, got: Numbers) -> None:
        path = file(self._record, self._person)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.parent.chmod(0o700)
        part = path.with_suffix(".part.npy")
        np.save(part, got, allow_pickle=False)
        part.chmod(0o600)
        part.replace(path)
        self._end()

    # ---- for the page ----

    def answer(self, line: bytes) -> Now:
        """ValueError, if it's nothing that the page may ask."""
        asked: object = json.loads(line)
        match asked:
            case {"learn": str(person)}:
                self.begin(person)
            case {"repeat": str(person)}:
                self.begin(person, aloud=True)
            case {"stop": str(person)}:
                self.stop(person)
            case _ if asked != {}:
                raise ValueError("nobody asks that")
            case _:
                pass
        return self.now()

    async def _serve(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            async with asyncio.timeout(WAITS):
                now = self.answer(await r.readline())
                w.write(json.dumps(asdict(now)).encode() + b"\n")
                await w.drain()
        except OSError, ValueError, TimeoutError:
            pass  # whoever asked hears nothing, and says so
        finally:
            w.close()

    @asynccontextmanager
    async def listening(self) -> AsyncGenerator[None]:
        path = _path(self._record)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        path.unlink(missing_ok=True)  # from before a crash
        server = await asyncio.start_unix_server(self._serve, path, limit=MOST)
        try:
            yield
        finally:
            server.close()
            path.unlink(missing_ok=True)


def _path(record: Path) -> Path:
    return record / "run" / NAME


def ask(record: Path, **what: str) -> Now:
    """From the page: `learn`, `repeat` or `stop`, with whose voice, or nothing, to see
    how it stands. Silent, if he doesn't say so within 1 s."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(WAITS)
            s.connect(str(_path(record)))
            s.sendall(json.dumps(what).encode() + b"\n")
            with s.makefile("rb") as lines:
                told: dict[str, Any] = json.loads(lines.readline())
                return Now(**told)
    except OSError, ValueError, TypeError:
        raise Silent("he doesn't answer") from None
