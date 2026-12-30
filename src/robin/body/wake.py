"""His ears: they hear everything, and give nothing away until somebody says his name.

    thread:  card.read() -> the wake word program -> kept here, for 0.3 s
    program: read()      -> only what came after his name, and only while he's awake

This is a lock of its own, apart from the gate's. `read()` can't return sound from
before his name, whatever it's told. Design: body/README.md, "Hearing".
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, Protocol as Interface

import numpy as np

from robin.body.devices import Heard
from robin.body.sound import Talking
from robin.body.wire import PIECE, Sound

SURE = 0.5  # the program's score that counts, 0 to 1. A guess, until body/judge.py
# s that it goes back from when the program is sure. With the Mac's own voices that's
# from 0.02 s before the end of his name to 0.12 after, and now and then up to 0.7. The
# quickest of them says "Hello Robin" in 0.57 s. So this never reaches what was said
# before it, and usually lands inside his name.
BACK = 0.3
STUCK = 1.0  # s without a round of the thread, and he's deaf
MOST = 3.0  # s kept, if nobody fetches it


class Card(Interface):
    def read(self) -> list[Sound] | None: ...  # None: it has gone
    @property
    def flat(self) -> bool: ...  # it's there, and hears nothing at all


class Spotter(Interface):
    """A wake word program. RATE, 16 bits."""

    def feed(self, data: bytes, /) -> float: ...  # 0 to 1: how surely it was just said
    def reset(self) -> None: ...  # forget what it heard


class Chip(Interface):
    @property
    def speech(self) -> bool | None: ...  # None: it doesn't answer
    def direction(self, since: float, until: float, /) -> float | None: ...
    def at(self, when: float, /) -> tuple[bool | None, float | None]: ...


class LiveKit:
    """LiveKit WakeWord, with one phrase: a file from their training program."""

    def __init__(self, model: Path) -> None:
        # Here, because it takes a while and tests don't need it.
        from livekit.wakeword import WakeWordModel

        self._model: Any = WakeWordModel()
        self._model.load_model(model, "his name")

    def feed(self, data: bytes, /) -> float:
        return self._model.predict(np.frombuffer(data, "<i2"))["his name"]

    def reset(self) -> None:
        self._model.reset()


class Ears:
    """The microphones, as the program's loop knows them."""

    def __init__(
        self,
        card: Card,
        spotter: Spotter,
        chip: Chip | None = None,
        clock: Callable[[], float] = time.monotonic,
        sure: float = SURE,
    ) -> None:
        self._card = card
        self._spotter = spotter
        self._chip = chip
        self._clock = clock
        self._sure = sure
        self._talking = Talking()
        self._lock = threading.Lock()  # for the next five
        self._open = False  # his name was said, and he's been awake ever since
        self._kept: deque[Sound] = deque()
        self._name: tuple[float, float] | None = None  # when it ended, and the score
        self._speech = False
        self._round = -1e9  # when the thread last did its work without trouble
        self._was_here = True
        self._over = threading.Event()

    # ---- the thread ----

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="ears").start()

    def _run(self) -> None:
        wait = 0.005
        while not self._over.wait(wait):
            wait = 0.005
            try:
                self.work()
            except Exception as e:  # deaf until it works again, and he shows that
                print(f"ears: {e!r}")
                wait = STUCK

    def close(self) -> None:
        self._over.set()

    def work(self) -> None:
        """Listen to what has come."""
        pieces = self._card.read()
        if pieces is None:
            self._forget()
            if self._was_here:
                self._spotter.reset()
            self._was_here = False
            return
        self._was_here = True
        for p in pieces:
            score = self._spotter.feed(p.data)
            end = p.taken + PIECE
            speech = self._talking.hears(p.data)
            named = score >= self._sure
            if self._chip:
                said, where = self._chip.at(end)
                p = replace(p, speech=said, direction=where)
            with self._lock:
                self._speech |= speech
                self._kept.append(p)
                if named:
                    self._named(end - BACK, score)
                self._drop(end - (MOST if self._open else BACK))
            if named:  # or it would be as sure of the next piece
                self._spotter.reset()
        self._round = self._clock()

    def _named(self, ended: float, score: float) -> None:
        self._name = ended, score
        if not self._open:
            self._drop(ended)
            self._open = True

    def _drop(self, before: float) -> None:
        while self._kept and self._kept[0].taken < before:
            self._kept.popleft()

    def _forget(self) -> None:
        with self._lock:
            self._open, self._name, self._speech = False, None, False
            self._kept.clear()

    # ---- the program ----

    def read(self, awake: bool) -> Heard | None:
        """`awake`: has his name woken him, and has he not gone back to sleep since?"""
        now = self._clock()
        if not self._was_here or now - self._round > STUCK:
            self._forget()
            return None
        with self._lock:
            (name, self._name), (speech, self._speech) = (
                (self._name, None),
                (self._speech, False),
            )
            if not awake:  # what's left of when he was isn't for giving out
                if name is None:
                    self._open = False
                else:
                    self._drop(name[0])
            sound: list[Sound] = []
            if self._open:
                sound = list(self._kept)
                self._kept.clear()
        chip = True
        if self._chip:
            told = self._chip.speech
            if told is None:  # so loudness has to do
                chip = False
            else:
                speech = told
        if name is None:
            return Heard(sound, speech, chip=chip, flat=self._card.flat)
        ended, score = name
        where = self._chip.direction(ended - 1, ended + BACK) if self._chip else None
        return Heard(sound, speech, ended, where, score, chip, self._card.flat)
