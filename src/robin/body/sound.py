"""The microphone board: what it hears, what it plays, and what its chip can tell.

`SoundCard` takes the module `sounddevice`, and `chip()` takes `usb`'s, so that tests
can hand in pretend ones. Nothing is ever written to disk.
Design: body/README.md, "Hearing".
"""

import struct
import threading
import time
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from statistics import median
from typing import Any

import numpy as np
from numpy.typing import NDArray

from robin.body.voice import loudness
from robin.body.wire import PIECE, RATE, VOICE_RATE, Sound

AGAIN = 2.0  # s between tries to open a device that has gone
SILENT = 1.0  # s without a word from the sound library, and the device has gone
FLAT = 2.0  # s in which not one sample changed. Real microphones are never so quiet


@dataclass(frozen=True)
class Wiring:
    device: str | None  # part of its name. None: whatever the computer itself uses
    rate: int  # of its microphones: RATE, or a multiple
    channels: int  # each way. Only the first, the left, is used
    # The one to tell by whether the microphones are there: the chip may well clean the
    # left one down to nothing in a quiet room. None: there's no such channel
    rough: int | None = None


# The version of the board's own program that runs at 48 kHz. The left channel out is
# the one that its echo canceller listens to, and the left one in is its cleaned-up
# sound (maker). The name is from the maker's pages, and waits for the bench.
BOARD = Wiring("3800 Flex", 48000, 2, rough=1)
MAC = Wiring(None, RATE, 1)


class Thinner:
    """From the board's rate to the Mac's, without folding what's too high into it."""

    TAPS = 105

    def __init__(self, rate: int) -> None:
        self._every, rest = divmod(rate, RATE)
        assert rest == 0, "only a multiple"
        self.late = 0.0  # s that it adds
        if self._every > 1:
            t = np.arange(self.TAPS) - self.TAPS // 2
            cut = 2 * 7000 / rate
            taps = cut * np.sinc(cut * t) * np.kaiser(self.TAPS, 6.8)
            self._taps = (taps / taps.sum()).astype(np.float32)
            self._before = np.zeros(self.TAPS - 1, np.float32)
            self.late = self.TAPS // 2 / rate

    def thin(self, x: NDArray[np.int16]) -> bytes:
        """`x` has a whole number of the samples that come out."""
        if self._every == 1:
            return x.tobytes()
        longer = np.concatenate([self._before, x.astype(np.float32)])
        self._before = longer[len(x) :]
        out = np.convolve(longer, self._taps, "valid")[:: self._every]
        return np.clip(np.rint(out), -32768, 32767).astype("<i2").tobytes()


class SoundCard:
    """Microphones and speaker. They're one thing: they come and go together.

    The sound library calls _hear and _fill from a thread of its own."""

    def __init__(self, sd: Any, wiring: Wiring) -> None:
        self._sd = sd
        self._wiring = wiring
        self._lock = threading.Lock()
        self._pieces: deque[Sound] = deque(maxlen=150)  # 3 s, if nobody reads them
        self._thinner = Thinner(wiring.rate)
        self._to_play = bytearray()
        self._handed = 0  # samples given to the sound card since the last stop
        # The last block: when it's heard, its first sample, how many
        self._block = (0.0, 0, 0)
        self._played = 0
        self._called = [0.0, 0.0]  # when the library last called _hear, and _fill
        self._level, self._moved = (
            0,
            0.0,
        )  # the last rough sample, and when they changed
        self.trouble = ""  # why it couldn't be opened
        self._streams: list[Any] = []
        self._over = threading.Event()
        self._open()
        threading.Thread(target=self._keep, daemon=True).start()

    # ---- opening, closing, and opening again. Slow, so not in the program's loop ----

    def _open(self) -> None:
        w = self._wiring
        common: dict[str, Any] = {
            "device": w.device,
            "channels": w.channels,
            "dtype": "int16",
            "latency": "low",
        }
        size = round(w.rate * PIECE)
        opened: list[Any] = []
        try:
            opened.append(
                self._sd.RawInputStream(
                    samplerate=w.rate, blocksize=size, callback=self._hear, **common
                )
            )
            opened.append(
                self._sd.RawOutputStream(
                    samplerate=VOICE_RATE, callback=self._fill, **common
                )
            )
            for s in opened:
                s.start()
        except Exception as e:  # the library has errors of its own
            for s in opened:
                s.close()
            self.trouble = str(e)
            return
        self.trouble = ""
        self._called = [time.monotonic()] * 2
        self._moved = time.monotonic()
        self._streams = opened

    def _close(self) -> None:
        streams, self._streams = self._streams, []
        for s in streams:
            s.close()

    def _keep(self) -> None:
        tried = time.monotonic()
        while not self._over.wait(0.05):
            if self._streams and not self.here:
                self._close()
            elif not self._streams and time.monotonic() - tried > AGAIN:
                tried = time.monotonic()
                self._look_again()

    def _look_again(self) -> None:
        """The library lists the devices once. This makes it list them afresh. It may
        fail while a board is still settling, and then the next try may work."""
        with suppress(Exception):  # it has nothing to end if the last try failed
            self._sd._terminate()
        try:
            self._sd._initialize()
        except Exception as e:
            self.trouble = str(e)
            return
        self._open()

    def close(self) -> None:
        self._over.set()
        self._close()

    @property
    def here(self) -> bool:
        """A device that has gone may only fall silent, without an error."""
        streams = self._streams
        lately = time.monotonic() - min(self._called) < SILENT
        return bool(streams) and lately and all(s.active for s in streams)

    # ---- the microphones ----

    def _hear(self, data: Any, frames: int, at: Any, status: Any) -> None:
        now = time.monotonic()
        # It can't be younger than it is long, whatever the library says.
        age = at.currentTime - at.inputBufferAdcTime
        age = age if PIECE <= age < 1 else PIECE
        every = np.frombuffer(data, "<i2").reshape(-1, self._wiring.channels)
        x = every[:, 0]
        rough = self._wiring.rough
        if rough is None or np.any(every[:, rough] != self._level):
            self._moved = now
            self._level = 0 if rough is None else int(every[-1, rough])
        taken = now - age - self._thinner.late
        self._pieces.append(Sound(self._thinner.thin(x), taken))
        self._called[0] = now

    @property
    def flat(self) -> bool:
        """The board is there, and its microphones aren't: their ribbon is off, say."""
        return self.here and time.monotonic() - self._moved > FLAT

    def read(self) -> list[Sound] | None:
        """What it has heard since the last time. None: it has gone."""
        if not self.here:
            self._pieces.clear()
            return None
        found: list[Sound] = []
        while self._pieces:
            found.append(self._pieces.popleft())
        return found

    # ---- the speaker ----

    def _fill(self, out: Any, frames: int, at: Any, status: Any) -> None:
        now = time.monotonic()
        with self._lock:
            data = bytes(self._to_play[: 2 * frames])
            del self._to_play[: 2 * frames]
            if data:
                late = at.outputBufferDacTime - at.currentTime
                late = late if 0 <= late < 1 else 0
                self._block = now + late, self._handed, len(data) // 2
                self._handed += len(data) // 2
        all_of_them = np.zeros((frames, self._wiring.channels), "<i2")
        all_of_them[: len(data) // 2, 0] = np.frombuffer(data, "<i2")
        out[:] = all_of_them.tobytes()
        self._called[1] = now

    def play(self, data: bytes, /) -> None:
        with self._lock:
            self._to_play += data

    def stop(self) -> None:
        """What the sound card already has, a few hundredths of a second, is heard."""
        with self._lock:
            self._to_play.clear()
            self._handed = self._played = 0
            self._block = (0.0, 0, 0)

    def played(self) -> int | None:
        if not self.here:
            return None
        with self._lock:
            at, first, n = self._block
            since = round((time.monotonic() - at) * VOICE_RATE)
            self._played = max(self._played, first + min(since, n))
            return self._played


# ---- what the chip can tell ----


class Talking:
    """Is somebody? By loudness: well above the quietest that it has been lately. For a
    computer without the chip, and for when the chip doesn't answer."""

    LEAST = 0.004  # a guess, of the loudest possible

    def __init__(self) -> None:
        self._floor = 0.01

    def hears(self, data: bytes) -> bool:
        level = loudness(data)
        self._floor = min(level, self._floor * 1.01 + 1e-5)
        return level > max(self.LEAST, 3 * self._floor)


type Ask = Callable[[], tuple[int, bool]]  # its angle, 0 to 359, and is it speech?

SEEED, FLEX = 0x2886, 0x001A
_DIRECTION = 20, 18  # DOA_VALUE in the maker's xvf_host.py
_AGAIN = 64  # its answer when it isn't ready


def chip(core: Any, backend: Any = None) -> Ask:
    """Asks the board's chip over USB, as the maker's own program does. `core` is
    `usb.core`. Any fault is an OSError, and the next question looks for it afresh."""
    found: list[Any] = []

    def ask() -> tuple[int, bool]:
        if not found:
            device = core.find(idVendor=SEEED, idProduct=FLEX, backend=backend)
            if device is None:
                raise OSError("the sound chip isn't there")
            found.append(device)
        group, number = _DIRECTION
        a = b""
        try:
            for _ in range(10):
                # In, the maker's own, to the device. 200 ms at most
                a = bytes(found[0].ctrl_transfer(0xC0, 0, 0x80 | number, group, 5, 200))
                if len(a) == 5 and a[0] == 0:
                    angle, speech = struct.unpack("<HH", a[1:])
                    return angle, bool(speech)
                if a[:1] != bytes([_AGAIN]):
                    break
                time.sleep(0.01)
        except Exception:
            found.clear()
            raise
        found.clear()
        raise OSError(f"the sound chip answered {a.hex()}")

    return ask


def direction(angle: int) -> float:
    """From the chip's angle to degrees from straight ahead. Left is +.

    Microphones in a line can't tell front from back, so all of it is folded to the
    front. Straight ahead is 90 because of how they stand. Which side is 0 is a guess,
    by the chip's usual frame, until the bench."""
    return (angle if angle <= 180 else 360 - angle) - 90.0


class Chip:
    """Who's speaking and where, asked 20 times a second by a thread."""

    EVERY = 0.05  # s
    OLD = 1.0  # s without an answer, and it isn't believed any longer
    LATE = 0.25  # s, for one piece of sound: it may miss a few answers, and no more
    KEPT = 2.0  # s of answers

    def __init__(self, ask: Ask, clock: Callable[[], float] = time.monotonic) -> None:
        self._ask = ask
        self._clock = clock
        # When, is it speech, and where from, if it said so
        self._answers: deque[tuple[float, bool, float | None]] = deque()
        self._over = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="chip").start()

    def _run(self) -> None:
        while not self._over.wait(self.EVERY if self.speech is not None else 0.5):
            self.look()

    def close(self) -> None:
        self._over.set()

    def look(self) -> None:
        """Ask it once."""
        try:
            angle, speech = self._ask()
        except Exception:  # usb's own errors, and its library's
            return
        now = self._clock()
        where = direction(angle) if speech and 0 <= angle < 360 else None
        self._answers.append((now, speech, where))
        while self._answers[0][0] < now - self.KEPT:
            self._answers.popleft()

    @property
    def speech(self) -> bool | None:
        """None: it doesn't answer."""
        return self.at(self._clock(), self.OLD)[0]

    def direction(self, since: float, until: float) -> float | None:
        """Where speech came from between the two."""
        found = [
            d
            for t, _, d in list(self._answers)
            if since <= t <= until and d is not None
        ]
        return median(found) if found else None

    def at(self, when: float, late: float = LATE) -> tuple[bool | None, float | None]:
        """What it had just said by then: is it speech, and where from?"""
        for t, speech, where in reversed(list(self._answers)):
            if t <= when:
                return (speech, where) if when - t < late else (None, None)
        return None, None
