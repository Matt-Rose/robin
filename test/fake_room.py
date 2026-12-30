"""The live fake body with pretend devices, for a test: it runs, and somebody presses
keys, begins faults and watches. All in real time, over the real connection."""

import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from fake_body import Fake, LiveWheels, keys
from fake_cameras import LooseEyes
from fake_devices import LooseSoundCard, PretendSound
from fake_mac import MacSide

from robin.body.sound import BOARD
from robin.body.wake import Spotter
from robin.head_link import Sign


class Room:
    """The fake body, running, and somebody who presses keys and watches."""

    def __init__(
        self,
        folder: Path,
        program: Spotter | None = None,
        port: int = 0,
        wheels: LiveWheels | None = None,
    ) -> None:
        """`port`: of a Mac's end that's running already."""
        mac_id, me = keys(folder)
        self.notes: deque[str] = deque()
        self.sd = PretendSound()
        answer = None if port else mac_id
        self.mac = MacSide(answer, me.certificate, port, self.notes.append)
        self.mac.begin()
        self.sound, self.camera = LooseSoundCard(self.sd, BOARD), LooseEyes()
        self.fake = Fake(
            self.sound,
            self.camera,
            self.mac,
            me,
            mac_id.certificate,
            lambda: self.sd.say(0.2, 0.4),
            program,
            wheels,
            self.sd,
        )
        self.pressed: deque[str] = deque()
        self._thread = threading.Thread(target=self.fake.run, args=(self._going,))
        self._thread.start()

    def _going(self) -> bool:
        while self.pressed:
            self.fake.press(self.pressed.popleft())
        self.fake.look()
        return not self.fake.over

    def until(self, what: Callable[[], object], seconds: float = 6) -> None:
        end = time.monotonic() + seconds
        while not what():
            assert time.monotonic() < end, (self.fake.states(), list(self.notes))
            assert self._thread.is_alive(), "the program has stopped"
            time.sleep(0.005)

    def said(self, words: str) -> bool:
        return any(words in n for n in list(self.notes))

    def shows(self, sign: Sign) -> bool:
        return self.fake.body.showing(sign)

    def close(self) -> None:
        self.fake.over = True
        self._thread.join(3)
        self.fake.ears.close()
        self.camera.close()
        self.sound.close()
        self.mac.end()
