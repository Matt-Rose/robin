"""A Mac's microphone, speaker and camera, as the fake body uses them, and pretend ones
for a machine that has none, or that nobody is sitting at.

The robot's own `SoundCard` takes the module `sounddevice`, and `Webcam` takes `cv2`.
`PretendSound` and `PretendVideo` stand in for those modules, so that everything but the
modules themselves is tested without them. Nothing is ever written to disk.
"""

import ctypes
import ctypes.util
import math
import threading
import time
from array import array
from types import SimpleNamespace
from typing import Any

from robin.body.gate import Picture
from robin.body.sound import SoundCard
from robin.body.voice import loudness
from robin.body.wake import Spotter
from robin.body.wire import VOICE_RATE, Eye

AGAIN = 2.0  # s between tries to open a camera that has gone


class LooseSoundCard(SoundCard):
    """The Mac's own, but a key can unplug it."""

    pulled = False

    def _open(self) -> None:
        if self.pulled:
            self.trouble = "pulled"
        else:
            super()._open()

    @property
    def here(self) -> bool:
        return not self.pulled and super().here


class Key:
    """A key that stands for his name, and a real wake word program too, if any."""

    def __init__(self, program: Spotter | None = None) -> None:
        self._program = program
        self._pressed = False

    def press(self) -> None:
        self._pressed = True

    def feed(self, data: bytes, /) -> float:
        score = self._program.feed(data) if self._program else 0
        pressed, self._pressed = self._pressed, False
        return 1 if pressed else score

    def reset(self) -> None:
        if self._program:
            self._program.reset()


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
    been called. Its speaker is silent, and counts what it was given.

    It knows one device. With two channels each way, as on the robot, the
    right one hears a loud noise, and nothing may be played on it."""

    LATE = 0.02  # s, each way

    def __init__(self) -> None:
        self.name = "reSpeaker XVF3800 Flex: USB Audio (hw:3,0)"
        self._until = 0.0  # the hum
        self._from = math.inf
        self.loud = 0  # blocks with something to hear in them
        self.wrong = 0  # blocks with something on the right
        self.listed = True  # does the library know of a device that works?
        self.there = True  # is there one?
        self.unsettled = 0  # how many more times the library can't start
        self.silent = False  # it has gone, but the library doesn't say so
        self.pitch = 800.0  # Hz, of the hum
        self.ribbon = True  # off: the board sends nothing but zeros
        self.cleaned = False  # the chip cleans what it hears down to nothing
        self._streams: list[_Stream] = []
        self._started = True

    def _terminate(self) -> None:
        if not self._started:
            raise OSError("not started")
        self._started = False
        assert not any(s.active for s in self._streams), "streams are still open"

    def _initialize(self) -> None:
        if self.unsettled:
            self.unsettled -= 1
            raise OSError("not ready")
        self._started = True
        self.listed = self.there

    def unplug(self) -> None:
        """The device really goes, instead of the key that says so."""
        self.there = self.listed = False
        for s in self._streams:
            s.close()

    def _stream(self, call: Any, seconds: float, device: str | None) -> _Stream:
        if not self.listed or device and device not in self.name:
            raise OSError("no such device")

        def unless_silent(now: float) -> None:
            if not self.silent:
                call(now)

        self._streams = [s for s in self._streams if s.active]
        self._streams.append(_Stream(unless_silent, seconds))
        return self._streams[-1]

    def say(self, after: float, seconds: float) -> None:
        now = time.monotonic()
        self._from, self._until = now + after, now + after + seconds

    def RawInputStream(
        self,
        *,
        samplerate: int,
        blocksize: int,
        channels: int,
        callback: Any,
        device: str | None,
        **_: Any,
    ) -> _Stream:
        step = 2 * math.pi * self.pitch / samplerate

        def call(now: float) -> None:
            top = 6000 if self._from <= now < self._until else 20
            wave = array("h", bytes(2 * blocksize * channels))
            for i in range(blocksize if self.ribbon else 0):
                wave[i * channels] = (
                    0 if self.cleaned else round(top * math.sin(i * step))
                )
                if channels > 1:
                    wave[i * channels + 1] = 20000 * (-1) ** i
            begun = now - blocksize / samplerate - self.LATE
            at = SimpleNamespace(currentTime=now, inputBufferAdcTime=begun)
            callback(memoryview(wave.tobytes()), blocksize, at, None)

        return self._stream(call, blocksize / samplerate, device)

    def RawOutputStream(
        self, *, channels: int, callback: Any, device: str | None, **_: Any
    ) -> _Stream:
        frames = 480

        def call(now: float) -> None:
            out = bytearray(2 * frames * channels)
            late = now + self.LATE
            at = SimpleNamespace(currentTime=now, outputBufferDacTime=late)
            callback(memoryview(out), frames, at, None)
            heard = array("h", bytes(out))
            self.loud += loudness(heard[::channels].tobytes()) > 0.001
            self.wrong += channels > 1 and any(heard[1::channels])

        return self._stream(call, frames / VOICE_RATE, device)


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
