"""A Mac's microphone, speaker and camera, as the fake body uses them, and pretend ones
for a machine that has none, or that nobody is sitting at.

`SoundCard` takes the module `sounddevice`, and `Webcam` takes `cv2`. `PretendSound` and
`PretendVideo` stand in for those modules, so that everything here but the modules
themselves is tested without them. Nothing is ever written to disk.
"""

import ctypes
import ctypes.util
import math
import threading
import time
from array import array
from collections import deque
from types import SimpleNamespace
from typing import Any

from robin.body.gate import Picture
from robin.body.main import Heard
from robin.body.voice import loudness
from robin.body.wire import PIECE, RATE, VOICE_RATE, Eye, Sound

AGAIN = 2.0  # s between tries to open a device that has gone


class Talking:
    """Is somebody? The real robot asks its sound chip. This goes by loudness: well
    above the quietest that it has been lately."""

    LEAST = 0.004  # a guess, of the loudest possible

    def __init__(self) -> None:
        self._floor = 0.01

    def hears(self, data: bytes) -> bool:
        level = loudness(data)
        self._floor = min(level, self._floor * 1.01 + 1e-5)
        return level > max(self.LEAST, 3 * self._floor)


class SoundCard:
    """Microphone and speaker. One thing, as on the robot: they come and go together.

    The sound library calls _hear and _fill from a thread of its own."""

    def __init__(self, sd: Any) -> None:
        self._sd = sd
        self._lock = threading.Lock()
        self._pieces: deque[Sound] = deque(maxlen=150)  # 3 s, if nobody reads them
        self._talking = Talking()
        self._name: float | None = None
        self._to_play = bytearray()
        self._handed = 0  # samples given to the sound card since the last stop
        self._block = (
            0.0,
            0,
            0,
        )  # the last: when it's heard, its first sample, how many
        self._played = 0
        self.pulled = False
        self._streams: list[Any] = []
        self._over = threading.Event()
        self._open()
        threading.Thread(target=self._keep, daemon=True).start()

    # ---- opening, closing, and opening again. Slow, so not in the program's loop ----

    def _open(self) -> None:
        common: dict[str, Any] = {"channels": 1, "dtype": "int16", "latency": "low"}
        size = round(RATE * PIECE)
        opened: list[Any] = []
        try:
            opened.append(
                self._sd.RawInputStream(
                    samplerate=RATE, blocksize=size, callback=self._hear, **common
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
        self._streams = opened

    def _close(self) -> None:
        streams, self._streams = self._streams, []
        for s in streams:
            s.close()

    def _keep(self) -> None:
        tried = time.monotonic()
        while not self._over.wait(0.05):
            if self._streams and (self.pulled or not self.here):
                self._close()
            elif not self._streams and not self.pulled:
                if time.monotonic() - tried > AGAIN or not self.trouble:
                    tried = time.monotonic()
                    # The library lists the devices once. This makes it look again.
                    self._sd._terminate()
                    self._sd._initialize()
                    self._open()

    def close(self) -> None:
        self._over.set()
        self._close()

    @property
    def here(self) -> bool:
        streams = self._streams
        return not self.pulled and bool(streams) and all(s.active for s in streams)

    # ---- the microphone ----

    def _hear(self, data: Any, frames: int, at: Any, status: Any) -> None:
        taken = time.monotonic() - (at.currentTime - at.inputBufferAdcTime)
        self._pieces.append(Sound(bytes(data), taken))

    def name(self) -> None:
        """Somebody pressed the key that stands for his name."""
        self._name = time.monotonic()

    def read(self) -> Heard | None:
        if not self.here:
            self._pieces.clear()
            self._name = None
            return None
        found: list[Sound] = []
        while self._pieces:
            found.append(self._pieces.popleft())
        speech = any([self._talking.hears(p.data) for p in found])
        name, self._name = self._name, None
        return Heard(found, speech, name, None, 1 if name else 0)

    # ---- the speaker ----

    def _fill(self, out: Any, frames: int, at: Any, status: Any) -> None:
        with self._lock:
            data = bytes(self._to_play[: 2 * frames])
            del self._to_play[: 2 * frames]
            if data:
                heard = time.monotonic() + at.outputBufferDacTime - at.currentTime
                self._block = heard, self._handed, len(data) // 2
                self._handed += len(data) // 2
        out[:] = data + bytes(2 * frames - len(data))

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


class Webcam:
    """One camera for both eyes. It's open only while one of them is.

    A thread does all of it, because opening it and waiting for a picture are slow."""

    EVERY = 0.1  # s between two frames

    def __init__(self, cv2: Any, index: int = 0) -> None:
        self._cv2 = cv2
        self._index = index
        self._news = threading.Condition()
        self._watch: Eye | None = None
        self._still: Eye | None = None
        self._asked = 0.0
        self._ready: list[Picture] = []
        self._gone_until = 0.0
        self.pulled = False
        self.running = False  # is the camera itself open?
        self._over = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def close(self) -> None:
        with self._news:
            self._over = True
            self._news.notify()
        self._thread.join(3)

    def watch(self, eye: Eye | None, /) -> None:
        if eye is not self._watch:
            with self._news:
                self._watch = eye
                self._news.notify()

    def still(self, eye: Eye, /) -> None:
        with self._news:
            self._still, self._asked = eye, time.monotonic()
            self._news.notify()

    def give_up(self) -> None:
        self._still = None

    def read(self) -> list[Picture]:
        with self._news:
            found, self._ready = self._ready, []
        return found

    def missing(self) -> set[Eye]:
        gone = self.pulled or time.monotonic() < self._gone_until
        return set(Eye) if gone else set()

    # ---- the thread ----

    def _wanted(self) -> bool:
        wanted = self._watch is not None or self._still is not None
        return wanted and not self.missing() and not self._over

    def _run(self) -> None:
        while not self._over:
            with self._news:
                if not self._wanted():
                    self._news.wait(0.05)
                    continue
            camera: Any = None
            try:
                self.running = True
                camera = self._cv2.VideoCapture(self._index, self._cv2.CAP_AVFOUNDATION)
                if not camera.isOpened() or not self._film(camera):
                    self._gone_until = time.monotonic() + AGAIN
            finally:
                if camera is not None:
                    camera.release()
                self.running = False

    def _film(self, camera: Any) -> bool:
        """Until nobody wants it. False if it stops working."""
        # A picture isn't older than the end of the one before it. The camera doesn't
        # say more, and the gate must never think that one is younger than it is.
        taken, due = time.monotonic(), 0.0
        while self._wanted():
            good, frame = camera.read()
            now = time.monotonic()
            if not good:
                return False
            still = self._still if taken >= self._asked else None
            eye = still or self._watch
            if eye and (still or now >= due):
                due = due if still else now + self.EVERY
                quality = [self._cv2.IMWRITE_JPEG_QUALITY, 95 if still else 80]
                _, jpeg = self._cv2.imencode(".jpg", frame, quality)
                p = Picture(jpeg.tobytes(), taken, eye, still is not None)
                with self._news:
                    if eye is (self._still if still else self._watch):
                        # The newest frame, but a still is never thrown away.
                        self._ready = [*(x for x in self._ready if x.still), p]
                        self._still = None if still else self._still
            taken = now
        return True


# ---- pretend ones ----


class _Stream:
    def __init__(self, call: Any, seconds: float) -> None:
        self._call = call
        self._every = seconds
        self._over = threading.Event()
        self.active = False

    def start(self) -> None:
        self.active = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        due = time.monotonic()
        while not self._over.is_set():
            self._call(due)
            due += self._every
            time.sleep(max(0, due - time.monotonic()))

    def close(self) -> None:
        self.active = False
        self._over.set()


class PretendSound:
    """Instead of `sounddevice`. Its microphone hears a hiss, and a hum when say() has
    been called. Its speaker is silent, and counts what it was given."""

    LATE = 0.02  # s, each way

    def __init__(self) -> None:
        self._until = 0.0  # the hum
        self._from = math.inf
        self.loud = 0  # blocks with something to hear in them
        self.listed = True  # does the library know of a device that works?
        self.there = True  # is there one?
        self._streams: list[_Stream] = []

    def _terminate(self) -> None:
        assert not any(s.active for s in self._streams), "streams are still open"

    def _initialize(self) -> None:
        self.listed = self.there

    def unplug(self) -> None:
        """The device really goes, instead of the key that says so."""
        self.there = self.listed = False
        for s in self._streams:
            s.close()

    def _stream(self, call: Any, seconds: float) -> _Stream:
        if not self.listed:
            raise OSError("no such device")
        self._streams = [s for s in self._streams if s.active]
        self._streams.append(_Stream(call, seconds))
        return self._streams[-1]

    def say(self, after: float, seconds: float) -> None:
        now = time.monotonic()
        self._from, self._until = now + after, now + after + seconds

    def RawInputStream(self, *, blocksize: int, callback: Any, **_: Any) -> _Stream:
        def call(now: float) -> None:
            top = 6000 if self._from <= now < self._until else 20
            wave = array("h", (round(top * math.sin(i / 5)) for i in range(blocksize)))
            begun = now - blocksize / RATE - self.LATE
            at = SimpleNamespace(currentTime=now, inputBufferAdcTime=begun)
            callback(memoryview(wave.tobytes()), blocksize, at, None)

        return self._stream(call, blocksize / RATE)

    def RawOutputStream(self, *, callback: Any, **_: Any) -> _Stream:
        frames = 480

        def call(now: float) -> None:
            out = bytearray(2 * frames)
            late = now + self.LATE
            at = SimpleNamespace(currentTime=now, outputBufferDacTime=late)
            callback(memoryview(out), frames, at, None)
            self.loud += loudness(bytes(out)) > 0.001

        return self._stream(call, frames / VOICE_RATE)


class PretendVideo:
    """Instead of `cv2`. 30 pictures a second, all alike."""

    CAP_AVFOUNDATION = IMWRITE_JPEG_QUALITY = 0

    def __init__(self) -> None:
        self.broken = False

    def VideoCapture(self, index: int, how: int) -> PretendVideo:
        time.sleep(0.05)
        return self

    def isOpened(self) -> bool:
        return not self.broken

    def read(self) -> tuple[bool, None]:
        time.sleep(1 / 30)
        return not self.broken, None

    def imencode(self, kind: str, frame: None, how: list[int]) -> tuple[bool, Any]:
        return True, memoryview(bytes(60_000))

    def release(self) -> None:
        pass


# ---- macOS asks before a program may use either ----

NOT_ASKED, ALLOWED = 0, 3


def permission(which: str) -> int:
    """macOS's answer for "microphone" or "camera", without making it ask."""
    objc = ctypes.CDLL(ctypes.util.find_library("objc"))
    ctypes.CDLL("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p

    def send(to: bytes, name: bytes, x: Any, kind: Any, answer: Any) -> Any:
        pointer = ctypes.c_void_p
        f = ctypes.CFUNCTYPE(answer, pointer, pointer, kind)(("objc_msgSend", objc))
        return f(objc.objc_getClass(to), objc.sel_registerName(name), x)

    code = {"microphone": b"soun", "camera": b"vide"}[which]
    text = send(
        b"NSString", b"stringWithUTF8String:", code, ctypes.c_char_p, ctypes.c_void_p
    )
    ask = b"authorizationStatusForMediaType:"
    return send(b"AVCaptureDevice", ask, text, ctypes.c_void_p, ctypes.c_long)
