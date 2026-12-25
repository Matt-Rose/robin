"""His eyes: a camera each, open only while somebody can see that it is.

A thread for each does all that's slow: finding it, opening it and waiting for pictures.
The program's loop only says what it wants, and fetches what there is.
Design: body/README.md, "What crosses".

**What a picture's time means.** Linux stamps one when it begins to arrive. By then it
has been taken, read out and packed, so it's older than its stamp. The gate must never
think that one is younger than it is, so LATE is taken off.
"""

import math
import threading
import time
from dataclasses import dataclass
from typing import Protocol as Interface

from robin.body.gate import Picture
from robin.body.v4l2 import Camera, Frame, Kernel, Size, sizes
from robin.body.wire import Eye
from robin.head_link import Sign

LATE = 0.1  # s from light on the sensor to the stamp, at most. A guess
OLD = 2  # pictures to throw away at first: it may still have one from the last time
EVERY = 0.1  # s between two pictures of video. The cameras make 30 a second
STALL = 2.0  # s without a good picture, from opening it too, and it has gone
AGAIN = 2.0  # s between looking for a camera that has gone
LOOK = 0.02  # s between two looks at whether it's still wanted


@dataclass(frozen=True)
class Lens:
    video: Size
    still: Size
    settle: float  # s before a still is good: brightness, colour, focus. A guess
    focus: bool = False


# Sizes from the makers' pages. They also tell which camera is which.
LENSES = {
    Eye.RIGHT: Lens((1920, 1080), (3840, 2160), settle=0.5),
    Eye.LEFT: Lens((1920, 1080), (4656, 3496), settle=1.2, focus=True),
}


class Running(Interface):
    def frame(self, wait: float, /) -> Frame | None: ...
    def close(self) -> None: ...


class Finder:
    """Which camera is which eye: by the sizes that it can make, not by its number,
    which changes. Each new one is asked once."""

    def __init__(self, kernel: Kernel) -> None:
        self._kernel = kernel
        self._lock = threading.Lock()
        self._known: dict[tuple[str, int], set[Size]] = {}

    def find(self, eye: Eye) -> str:
        with self._lock:
            here = set(self._kernel.cameras().items())
            self._known = {k: v for k, v in self._known.items() if k in here}
            for path, mark in sorted(here - self._known.keys()):
                try:
                    self._known[path, mark] = sizes(self._kernel, path)
                except OSError:  # not ready yet, or gone again. Asked again next time
                    continue
            for (path, _), able in sorted(self._known.items()):
                if _whose(able) is eye:
                    return path
        raise OSError(f"no {eye} eye")

    def open(self, eye: Eye, size: Size) -> Running:
        return Camera(self._kernel, self.find(eye), size, LENSES[eye].focus)


def _whose(able: set[Size]) -> Eye | None:
    # The left first: it might be able to do the right one's size too.
    for eye in (Eye.LEFT, Eye.RIGHT):
        if LENSES[eye].still in able:
            return eye
    return None


def whole(jpeg: bytes) -> bytes:
    """Without what a camera may add after its end. Empty if it isn't a whole JPEG."""
    end = jpeg.rfind(b"\xff\xd9")
    return jpeg[: end + 2] if jpeg[:2] == b"\xff\xd8" and end > 0 else b""


class _One(threading.Thread):
    """One eye."""

    def __init__(self, eye: Eye, finder: Finder) -> None:
        super().__init__(daemon=True, name=f"{eye} eye")
        self._eye = eye
        self._lens = LENSES[eye]
        self._finder = finder
        self._news = threading.Condition()  # for the next four
        self._watch = False
        self._asked: float | None = None  # when a still was, until it's taken
        self._still: Picture | None = None
        self._frame: Picture | None = None  # the newest
        self.gone = True  # until it's found
        self._over = False
        self.start()

    # ---- the program ----

    def watch(self, on: bool) -> None:
        if on is not self._watch:
            with self._news:
                self._watch = on
                self._frame = None
                self._news.notify()

    def still(self) -> None:
        with self._news:
            self._asked, self._still = time.monotonic(), None
            self._news.notify()

    def give_up(self) -> None:
        with self._news:
            self._asked = self._still = None

    def read(self) -> list[Picture]:
        with self._news:
            found = [p for p in (self._still, self._frame) if p]
            self._still = self._frame = None
        return found

    def stop(self) -> None:
        with self._news:
            self._over = True
            self._news.notify()

    # ---- the thread ----

    def _wanted(self) -> Sign:
        """What for, as the light that says so."""
        if self._over:
            return Sign(0)
        if self._asked is not None:
            left = self._eye is Eye.LEFT
            return Sign.STILL_LEFT if left else Sign.STILL_RIGHT
        return Sign.EYES if self._watch else Sign(0)

    def run(self) -> None:
        look = -math.inf
        while not self._over:
            now = time.monotonic()
            if now >= look:
                look = now + AGAIN
                self._look()
            with self._news:
                wanted = self._wanted()
                if self.gone or not wanted:
                    self._news.wait(max(0, look - now))
                    continue
            try:
                self._film(wanted)
            except Exception as e:  # whatever it is, this thread must go on
                print(f"{self._eye} eye: {e!r}")
                self.gone, look = True, time.monotonic() + AGAIN

    def _look(self) -> None:
        try:
            self._finder.find(self._eye)
            self.gone = False
        except OSError:
            self.gone = True

    def _film(self, wanted: Sign) -> None:
        """Until it's wanted for something else, or for nothing."""
        lens, still = self._lens, wanted is not Sign.EYES
        camera = self._finder.open(self._eye, lens.still if still else lens.video)
        try:
            good = first = time.monotonic()
            count, sent = 0, -math.inf
            while self._wanted() is wanted:
                f = camera.frame(LOOK)
                now = time.monotonic()
                jpeg = whole(f.jpeg) if f else b""
                if not f or not jpeg:
                    if now - good > STALL:
                        raise OSError("no pictures come")
                    continue
                good, count = now, count + 1
                if count == 1:
                    first = now  # it can't settle before it can see
                if count <= OLD or still and now - first < lens.settle:
                    continue
                p = Picture(jpeg, min(f.stamp, now) - LATE, self._eye, still)
                if still:
                    self._took(p)
                elif p.taken - sent > EVERY - 0.01:  # or 30 a second would be 7.5
                    sent = p.taken
                    with self._news:
                        self._frame = p if self._watch else None
        finally:
            camera.close()

    def _took(self, p: Picture) -> None:
        with self._news:
            if self._asked is not None and p.taken >= self._asked:
                self._asked, self._still = None, p


class Eyes:
    """Both, as the program's loop knows them."""

    def __init__(self, kernel: Kernel) -> None:
        finder = Finder(kernel)
        self._eyes = {eye: _One(eye, finder) for eye in Eye}

    def close(self) -> None:
        for one in self._eyes.values():
            one.stop()
        for one in self._eyes.values():
            one.join(3)

    def watch(self, eye: Eye | None, /) -> None:
        for which, one in self._eyes.items():
            one.watch(which is eye)

    def still(self, eye: Eye, /) -> None:
        self._eyes[eye].still()

    def give_up(self) -> None:
        for one in self._eyes.values():
            one.give_up()

    def read(self) -> list[Picture]:
        return [p for one in self._eyes.values() for p in one.read()]

    def missing(self) -> set[Eye]:
        return {which for which, one in self._eyes.items() if one.gone}
