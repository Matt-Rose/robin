"""A body to talk to, on a Mac: `pixi run fake-body`. See body/README.md, "Trying him".

It's the real program (robin.body), with the head controller's real decisions, over a
real encrypted connection. Only the devices are different: this Mac's microphone,
speaker and camera, his lights drawn in the terminal, and a key instead of his name.

    --pretend            no microphone, speaker or camera: made-up ones
    --wheels             and a pretend room to drive in, for `pixi run drive-by-hand`
    --speech FILE        with --pretend: what's said after his name, from a WAV file
    --port N --keys DIR  call a Mac end that's already running here, such as the agent,
                         instead of the parrot of fake_mac.py

Nothing that it hears or sees is written anywhere.
"""

import argparse
import math
import os
import select
import subprocess
import sys
import tempfile
import termios
import time
import tty
from collections import deque
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from certificates import certificate
from devices_sim import SimPost
from fake_cameras import LooseEyes
from fake_devices import (
    ALLOWED,
    NOT_ASKED,
    Key,
    LooseSoundCard,
    PretendSound,
    Webcam,
    permission,
    speech,
)
from fake_faults import Faults, Off
from fake_mac import NAME, ByAir, MacSide
from fake_screen import Screen
from head_sim import Head
from room import Room
from room_sim import Pose, PretendGyro, PretendLidar
from safety_sim import Robot

from robin.body.around import Fitted, Sensors
from robin.body.drive import Program
from robin.body.gate import Pipe
from robin.body.main import Body, run
from robin.body.reins import Reins
from robin.body.sound import BOARD, MAC
from robin.body.tls import Dialler, Identity
from robin.body.wake import Ears, LiveKit, Spotter
from robin.body.wire import (
    Channel,
)
from robin.head_link import HeadLink, Rgb

ROOT = Path(__file__).resolve().parent.parent
OURS, WORST = 0.25, 0.4  # s. This side's share of the delay, in body/README.md


# ---- the head, in real time ----


class LiveHead:
    """The simulated head, kept up with the clock on the wall. Used by one thread."""

    def __init__(self) -> None:
        self._head = Head()
        self._done = time.monotonic()
        self.pulled = False

    def set(self, knob: str, value: float) -> None:
        self._head.set(knob, value)

    def catch_up(self) -> None:
        now = time.monotonic()
        self._done = max(self._done, now - 2)  # after this Mac has slept, say
        ms = int((now - self._done) * 1000)
        self._head.step(ms)
        self._done += ms / 1000

    def read(self, size: int = 1, /) -> bytes:
        if self.pulled:
            raise OSError("unplugged")
        self.catch_up()
        return self._head.read(size)

    def write(self, data: bytes, /) -> int:
        if self.pulled:
            raise OSError("unplugged")
        self.catch_up()
        return self._head.write(data)

    @property
    def lights(self) -> list[Rgb]:
        return self._head.lights

    @property
    def brows(self) -> tuple[float, float]:
        """Left and right, in degrees. + is up."""
        left, right = (
            (self._head.get(f"brow_{side}") - 1500) / 10 for side in ("left", "right")
        )
        return left, right

    @property
    def turned(self) -> float:
        return self._head.get("turn_degrees")


class LiveWheels:
    """The simulated safety controller, a lidar and a gyro, all in one made-up room that
    he can bump into, and the program that drives, kept up with the clock on the wall.
    All in the main program's own thread, but either program can stop by itself."""

    def __init__(self, room: Room | None = None) -> None:
        """Without a room, it's `first()` in room.py."""
        self.robot = Robot(battery_mv=13_200)
        self._done = time.monotonic()
        self._news: deque[bytes] = deque()
        self._orders: deque[bytes] = deque()
        self.lidar = PretendLidar(self._pose)
        if room:
            self.lidar.room = room
        self.room = self.robot.room = self.lidar.room
        self.gyro = PretendGyro(self._pose, lambda: self.robot.carried)
        self.unplugged = self.silent = False  # its USB lead
        self.running, self.stuck = True, False  # the program that drives
        self.start()
        self.reins = self.open()

    def start(self) -> None:
        """The program that drives, anew."""
        self.robot.read()  # what came before the port was opened is lost
        self._driver = Program(
            self._find,
            SimPost(self._orders, self._news),
            time.monotonic,
            Sensors(
                time.monotonic,
                Fitted(),
                lambda: self.lidar,
                lambda: self.gyro,
                self.gyro,
            ),
        )

    def open(self) -> Reins:
        """The main program's end, for one that has just started."""
        self.reins = Reins(SimPost(self._news, self._orders), time.monotonic)
        return self.reins

    def _find(self) -> LiveWheels:
        if self.unplugged:
            raise OSError("no such device")
        return self

    def read(self, size: int, /) -> bytes:
        if self.unplugged:
            raise OSError("unplugged")
        said = self.robot.read()
        return b"" if self.silent else said

    def write(self, data: bytes, /) -> object:
        if self.unplugged:
            raise OSError("unplugged")
        return None if self.silent else self.robot.feed(data)

    def catch_up(self) -> None:
        now = time.monotonic()
        self._done = max(self._done, now - 2)
        if (ms := int((now - self._done) * 1000)) >= 20:
            self.robot.step(ms)
            for _ in range(ms):
                self.lidar.step()
                self.gyro.step()
            self._done += ms / 1000
            if self.running and not self.stuck:
                self._driver.tick()

    def _pose(self) -> Pose:
        return self.robot.x, self.robot.y, self.robot.heading

    def where(self) -> str:
        r = self.robot
        turned = math.degrees(r.heading)
        return f"{r.x:.0f} mm ahead, {r.y:.0f} to his left, turned {turned:.0f} degrees"


# ---- all of it ----


class Fake:
    """The body, and what the keys do to it."""

    KEYS = (
        'space "Hello Robin"   s take a still   q stop',
        "Pull, or put back:   n network   h head   c camera   m microphone, speaker",
    )

    def __init__(
        self,
        sound: LooseSoundCard,
        camera: Webcam | LooseEyes,
        mac: MacSide,
        me: Identity,
        theirs: Path,
        on_name: Callable[[], None] = lambda: None,
        program: Spotter | None = None,
        wheels: LiveWheels | None = None,
        pretend: PretendSound | None = None,
    ) -> None:
        """`pretend`: what `sound` plays on, if that's made up."""
        self.head = LiveHead()
        self.pretend = pretend
        self.faults = Faults(self)
        self._program = True  # is it running?
        self._stuck = False
        self.starts = 0  # how often his program has started
        # The longest that his loop was held up, in s, by anything but a fault. Over
        # 0.12 he's cut off, as he should be: then it's this Mac that was too busy.
        self.held_up = 0.0
        self._looked = math.inf
        self.wheels = wheels
        self.sound = sound
        self.key = Key(program)
        self.ears = Ears(sound, self.key)
        self.camera = camera
        self.mac = mac
        self._on_name = on_name
        self.over = False
        self._dialler = Dialler("127.0.0.1", mac.port, me, theirs)
        self.body = self._start()
        self.starts += 1  # only now: another thread may be waiting for it
        self.seen: tuple[list[Rgb], tuple[float, float], float] = (
            self.head.lights,
            self.head.brows,
            0.0,
        )

    def _dial(self, channel: Channel) -> Pipe | None:
        pipe = self._dialler(channel)
        return ByAir(pipe, lambda: self.mac.blocked) if pipe else None

    def _open(self) -> HeadLink:
        if self.head.pulled:
            raise OSError("unplugged")
        return HeadLink(self.head)

    def _start(self) -> Body:
        """His main program, anew. Whatever the last one had is gone."""
        self.ears.close()
        self.sound.stop()
        self.sound.read()
        self.camera.watch(None)
        self.camera.give_up()
        self.key.reset()
        self.ears = Ears(self.sound, self.key)
        self.ears.start()
        parts = NAME, "fake", self._open, self.ears, self.camera, self.sound, self._dial
        safety = self.wheels.open if self.wheels else None
        return Body(*parts, open_safety=safety, starting=1)

    def run(self, going: Callable[[], bool]) -> None:
        """His main program, and again whenever a fault that stopped it is over. `going`
        is asked in every round of the loop, and has to call look()."""
        on = True

        def up() -> bool:
            nonlocal on
            on = going()
            return on and self._program

        while on:
            run(self.body, up)
            self._looked = math.inf
            self.sound.stop()  # the sound card goes silent with the program
            self.camera.watch(None)
            while on and not self._program:
                time.sleep(0.01)
                on = going()
            if on:
                self.body = self._start()
                self.starts += 1  # only now: another thread may be waiting for it

    def lose(self, what: Off, gone: bool) -> None:
        """What a fault takes, or gives back. Only for Faults."""
        wheels = self.wheels
        match what:
            case Off.NETWORK:
                self.mac.pull(gone)
            case Off.CALM:
                self.mac.worsen("poor", gone)
            case Off.FLOW:
                self.mac.worsen("stalls", gone)
            case Off.EYES:
                self.camera.pulled = gone
            case Off.LENSES if isinstance(self.camera, LooseEyes):
                for eye in self.camera.linux.right, self.camera.linux.left:
                    eye.covered = gone
            case Off.NEWS if isinstance(self.camera, LooseEyes):
                for eye in self.camera.linux.right, self.camera.linux.left:
                    eye.frozen = gone
            case Off.SOUND:
                self.sound.pulled = gone
            case Off.RIBBON if self.pretend:
                self.pretend.ribbon = not gone
            case Off.SPEAKER if self.pretend:
                self.pretend.lead = not gone
            case Off.MAIN:
                self._program = not gone
            case Off.MAIN_LOOP:
                self._stuck = gone
            case Off.FAREWELL if gone:
                self.mac.vanish()
            case Off.POWER if not gone:
                self.head.set("power_cycle", 1)
                if wheels:
                    wheels.robot.set("power_cycle", 1)
            case _ if wheels:
                self._lose_wheels(wheels, what, gone)
            case _:
                pass

    def _lose_wheels(self, wheels: LiveWheels, what: Off, gone: bool) -> None:
        match what:
            case Off.LEAD:
                wheels.unplugged = gone
            case Off.ANSWERS:
                wheels.silent = gone
            case Off.LIDAR:
                wheels.lidar.stalled = gone
            case Off.GYRO:
                wheels.gyro.dumb = gone
            case Off.DRIVER_LOOP:
                wheels.stuck = gone
            case Off.DRIVER:
                wheels.running = not gone
                if not gone:
                    wheels.start()
            case Off.WAY:
                if gone:
                    wheels.room.put("person", self.faults.person())
                else:
                    wheels.room.take("person")
            case _:
                pass

    def press(self, key: str) -> None:
        match key:
            case " ":
                self.key.press()
                self._on_name()
            case "s":
                self.mac.still()
            case "n":
                self.mac.pull(not self.mac.pulled)
            case "h":
                self.head.pulled = not self.head.pulled
            case "c":
                self.camera.pulled = not self.camera.pulled
            case "m":
                self.sound.pulled = not self.sound.pulled
            case "q" | "\x03" | "\x04":
                self.over = True
            case _:
                pass

    def look(self) -> None:
        """Once in each round of the program's loop. If that hangs, it's here."""
        self.held_up = max(self.held_up, time.monotonic() - self._looked)
        self._keep_up()
        while self._stuck and not self.over:
            time.sleep(0.005)
            self._keep_up()
        self._looked = time.monotonic()

    def _keep_up(self) -> None:
        """What isn't his main program goes on by itself."""
        self.faults.obey()
        self.head.catch_up()
        if self.wheels:
            self.wheels.catch_up()
        self.seen = self.head.lights, self.head.brows, self.head.turned

    def states(self) -> str:
        pulled = {
            "network": self.mac.pulled,
            "head": self.head.pulled,
            "camera": self.camera.pulled,
            "microphone": self.sound.pulled,
        }
        out = [name for name, x in pulled.items() if x]
        words = [
            self.body.attention.state.name.lower(),
            "connected" if self.body.gate.connected else "no Mac",
            "camera on" if self.camera.running else "camera off",
        ]
        words += [f"{name.upper()} PULLED" for name in out]
        return ", ".join([*words, *sorted(self.faults.on)])


# ---- starting it ----


def summary(delays: list[float]) -> str:
    if not delays:
        return "He didn't answer anything, so there's no delay to report."
    ms = sorted(round(d * 1000) for d in delays)
    good = ms[len(ms) // 2] <= OURS * 1000 and ms[-1] <= WORST * 1000
    return (
        f"This side added {ms[len(ms) // 2]} ms typically, {ms[-1]} at worst, in"
        f" {len(ms)} answers. The design allows {OURS * 1000:.0f} and"
        f" {WORST * 1000:.0f}: {'good' if good else 'TOO SLOW'}."
    )


def keys(folder: Path) -> tuple[Identity, Identity]:
    """The Mac's and the body's, made now if they aren't there yet. The Mac's own key
    may be kept somewhere else, because the body doesn't need it."""
    if folder.resolve().is_relative_to(ROOT):
        raise SystemExit("Keys never go in this repository. Choose another folder.")
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    found: list[Identity] = []
    for name in ("mac", NAME):
        me = Identity(folder / f"{name}.pem", folder / f"{name}.key")
        if not me.certificate.exists() and not me.key.exists():
            me = certificate(folder, name)
        elif not me.certificate.exists() or name == NAME and not me.key.exists():
            raise SystemExit(
                f"Half of {name}'s pair, .pem and .key, isn't in {folder}."
            )
        found.append(me)
    return found[0], found[1]


def allowed(sd: Any, cv2: Any) -> bool:
    """May this terminal use the microphone and the camera? If macOS has never asked,
    make it ask, and wait for the answer."""

    def microphone() -> Callable[[], None]:
        stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16")
        stream.start()
        return stream.close

    def camera() -> Callable[[], None]:
        return cv2.VideoCapture(0, cv2.CAP_AVFOUNDATION).release

    good = True
    for which, ask in (("microphone", microphone), ("camera", camera)):
        if permission(which) == NOT_ASKED:
            name = subprocess.run(
                ["/bin/launchctl", "managername"], capture_output=True, text=True
            )
            if name.stdout.strip() != "Aqua":
                print(
                    f"macOS hasn't let this terminal use the {which} yet, and its"
                    " question can only be seen on the Mac's own screen. Run this there"
                    " once, or use --pretend."
                )
                return False
            print(f"macOS is asking whether this terminal may use the {which}.")
            close = ask()
            end = time.monotonic() + 60
            while permission(which) == NOT_ASKED and time.monotonic() < end:
                time.sleep(0.2)
            close()
        if permission(which) != ALLOWED:
            print(
                f"This terminal may not use the {which}. To change that:"
                f" System Settings, Privacy & Security, {which.capitalize()}."
                " Then start it again."
            )
            good = False
    return good


def live(fake: Fake, notes: deque[str]) -> None:
    """Keys in, face out, until he's told to stop."""
    screen = Screen(fake, notes, sys.stdout)
    before = termios.tcgetattr(sys.stdin)

    def going() -> bool:
        while select.select([sys.stdin], [], [], 0)[0]:
            typed = os.read(sys.stdin.fileno(), 100).decode(errors="ignore")
            for key in typed or "q":
                fake.press(key)
        fake.look()
        return not fake.over

    try:
        tty.setraw(sys.stdin)
        sys.stdout.write("\x1b[?1049h\x1b[?25l")
        screen.start()
        fake.run(going)
    finally:
        screen.stop()
        sys.stdout.write("\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, before)


def _real() -> tuple[Any, Any] | None:
    found: list[ModuleType] = []
    for name in ("sounddevice", "cv2"):
        try:
            found.append(__import__(name))
        except ImportError:
            print(f"{name} isn't here. Start it with `pixi run fake-body`, on a Mac.")
            return None
    return (found[0], found[1]) if allowed(*found) else None


def main() -> int:
    p = argparse.ArgumentParser(description="A body to talk to, on a Mac.")
    p.add_argument("--pretend", action="store_true", help="use made-up devices")
    p.add_argument("--wheels", action="store_true", help="and a pretend floor")
    p.add_argument("--port", type=int, help="call a Mac end that's running here")
    p.add_argument("--keys", type=Path, help="its folder of certificates, with --port")
    p.add_argument("--camera", type=int, default=0, help="which one, from 0")
    p.add_argument("--wake", type=Path, help="a wake word file, as well as the key")
    p.add_argument(
        "--speech", type=Path, help="with --pretend: what's said, a WAV file"
    )
    a = p.parse_args()
    if a.speech and not a.pretend:
        p.error("--speech needs --pretend")
    if bool(a.port) != bool(a.keys):
        p.error("--port and --keys go together")
    if a.wake and not a.wake.is_file():
        p.error(f"there's no {a.wake}")
    if not sys.stdin.isatty():
        p.error("it needs a terminal")
    pretend = PretendSound()
    said = speech(a.speech) if a.speech else b""
    sd: Any = pretend
    cv2: Any = None
    if not a.pretend:
        if (real := _real()) is None:
            return 1
        sd, cv2 = real

    def say() -> None:
        if said:
            pretend.hear(said, 0.5)
        else:
            pretend.say(0.5, 1.2)

    notes: deque[str] = deque(maxlen=8)
    with tempfile.TemporaryDirectory() as scratch:
        mac_id, me = keys(a.keys or Path(scratch))
        answer = None if a.port else mac_id
        mac = MacSide(answer, me.certificate, a.port or 0, notes.append)
        mac.begin()
        sound = LooseSoundCard(sd, BOARD if a.pretend else MAC)
        camera = LooseEyes() if a.pretend else Webcam(cv2, a.camera)
        fake = Fake(
            sound,
            camera,
            mac,
            me,
            mac_id.certificate,
            say if a.pretend else lambda: None,
            LiveKit(a.wake) if a.wake else None,
            LiveWheels() if a.wheels else None,
            pretend if a.pretend else None,
        )
        notes.append("Wear headphones." if not a.pretend else "Everything is made up.")
        try:
            live(fake, notes)
        finally:
            fake.ears.close()
            camera.close()
            sound.close()
            mac.end()
    if not a.port:
        print(summary(mac.delays))
        if a.pretend:
            print("But the devices were made up, so that says little.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
