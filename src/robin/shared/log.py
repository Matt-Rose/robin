"""The log: times, counts and which rule failed. Never a word that anybody said, a name,
or an instruction. So it takes only numbers and the names that this program gives to
things (StrEnum), and refuses text."""

import os
import traceback
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class Event(StrEnum):
    STARTED = "started"
    WARMED = "warmed"
    CONVERSATION = "conversation"
    TURN = "turn"
    STOPPED = "sentence_stopped"
    OPINION = "second_opinion"
    TROUBLE = "trouble"
    SECOND_LOOK = "second_look"
    FLAG = "flag"
    MESSAGE = "message"
    TOOL = "tool"
    NOTES = "notes"
    WAYS = "other_words_for_notes"
    DREAM = "dream"
    NIGHTLY = "nightly"
    COPIED = "copied_elsewhere"
    MARKS = "unknown_marks"
    BATTERY = "said_of_his_battery"
    HEARD = "heard"  # his answer, or some of it, by whoever is there
    WENT_ON = "went_on"  # they hadn't finished, so he begins again
    UNSAYABLE = "unsayable"
    HEALTH = "claude"  # how it is, as the light on his back shows it
    WOKEN = "woken"
    GONE = "gone"
    UNWELL = "unwell"
    WENT = "went"  # how it goes with his way to a place
    ASIDE = "said_meanwhile"  # "Hmm", or "Let me look"
    REMARK = "said_by_himself"  # or he'd rather say nothing
    PICTURE = "picture"
    ASKED_AGAIN = "asked_again"  # because Claude was slow
    ENDED = "ended"
    SIGN_IN = "sign_in"  # to the adults' pages


class Log:
    def __init__(self, path: Path, now: Callable[[], datetime]) -> None:
        # Only its owner may read it, from the moment that it exists.
        file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self._file = os.fdopen(file, "a", encoding="utf-8")
        self._now = now

    def note(self, event: Event, **facts: object) -> None:
        for name, x in facts.items():
            if not (x is None or isinstance(x, int | float | StrEnum)):
                raise TypeError(f"{name}: the log takes no text")
        self._line(event, **facts)

    def refused(self, word: str) -> None:
        """The one thing of his that's in here: a word, or a figure, that his voice
        wouldn't say. Nobody could mend that without it."""
        self._line(Event.UNSAYABLE, word=ascii(word[:40]))

    def crash(self, e: BaseException) -> str:
        """The kind and the place. Its message might have somebody's words in it."""
        steps = traceback.extract_tb(e.__traceback__)
        place = f"{Path(steps[-1].filename).name}:{steps[-1].lineno}" if steps else "?"
        self._line("crash", kind=type(e).__name__, at=place)
        return f"{type(e).__name__} at {place}"

    def _line(self, event: str, **facts: object) -> None:
        def show(x: object) -> str:
            if isinstance(x, StrEnum):
                return x.name.lower()
            return f"{x:.4g}" if isinstance(x, float) else str(x)

        said = "".join(f" {name}={show(x)}" for name, x in facts.items())
        when = self._now().isoformat(timespec="seconds")
        self._file.write(f"{when} {event}{said}\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()
