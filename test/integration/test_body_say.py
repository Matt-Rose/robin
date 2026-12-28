"""The wake word program itself, on speech that a Mac makes. Nothing is played.

It uses the published "Hey Jarvis" file, fetched once and checked by its hash."""

import hashlib
import subprocess
import sys
import urllib.request
import wave
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from robin.body.wake import Ears, LiveKit
from robin.body.wire import PIECE, RATE, Sound

URL = (
    "https://github.com/livekit/livekit-wakeword/releases/download/v2.2.0/"
    "hey_jarvis.onnx"
)
HASH = "8b554c50809888ac14f67fa21acc3bd85e58f5678ee4f2be5d0041f9a2e62843"
VOICES = ["Daniel", "Moira", "Rishi", "Tessa"]
BEFORE = "The harvest was late this year."
SIZE = round(RATE * PIECE)

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="only a Mac can say")


@pytest.fixture(scope="module")
def model() -> Path:
    path = Path.home() / ".cache" / "robin" / "hey_jarvis.onnx"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as answer:
            path.write_bytes(answer.read())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == HASH
    return path


def say(folder: Path, voice: str, words: str) -> NDArray[np.int16]:
    """From its first sound to its last."""
    path = folder / "say.wav"
    for tries in range(3):  # it crashes now and then
        done = subprocess.run(
            ["say", "-v", voice, "-o", path, "--data-format=LEI16@16000", words],
            timeout=30,
        )
        if done.returncode == 0:
            break
        assert tries < 2, done
    with wave.open(str(path)) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    loud = np.flatnonzero(np.abs(sound) > 300)
    return sound[loud[0] : loud[-1] + 1]


class Tape:
    """Plays a sound to the ears, on a clock of its own."""

    flat = False

    def __init__(self, model: Path, sound: NDArray[np.int16]) -> None:
        self.now = 0.0
        quiet = np.zeros(RATE, np.int16)
        self._sound = np.concatenate([quiet, sound, quiet])
        self._new: list[Sound] = []
        self.name: float | None = None
        self.given: list[Sound] = []
        self._ears = Ears(self, LiveKit(model), clock=lambda: self.now)

    def read(self) -> list[Sound]:
        found, self._new = self._new, []
        return found

    def play(self) -> None:
        """1 s of silence comes first, so that the sound itself starts at 1."""
        for i in range(0, len(self._sound) - SIZE, SIZE):
            self._new.append(Sound(self._sound[i : i + SIZE].tobytes(), i / RATE))
            self.now = (i + SIZE) / RATE
            self._ears.work()
            heard = self._ears.read(self.name is not None)
            assert heard is not None
            self.name = self.name or heard.name
            self.given += heard.sound


@pytest.mark.parametrize("voice", VOICES)
def test_his_name_is_heard_and_nothing_said_before_it_gets_out(
    voice: str, model: Path, tmp_path: Path
) -> None:
    before = len(say(tmp_path, voice, BEFORE)) / RATE
    tape = Tape(model, say(tmp_path, voice, f"{BEFORE} Hey Jarvis, what time is it?"))
    tape.play()
    assert tape.name is not None
    assert tape.given[0].taken > 1 + before
    # and he gets what came after it, up to the end
    assert tape.given[-1].taken > tape.now - 0.05
    assert len(tape.given) * PIECE == pytest.approx(tape.now - tape.name, abs=0.05)


@pytest.mark.parametrize("voice", VOICES)
def test_other_speech_doesnt_wake_him(voice: str, model: Path, tmp_path: Path) -> None:
    words = f"{BEFORE} The jars are still in the car. Has anybody seen my other shoe?"
    tape = Tape(model, say(tmp_path, voice, words))
    tape.play()
    assert tape.name is None and tape.given == []
