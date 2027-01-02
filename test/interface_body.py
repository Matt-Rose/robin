"""A pretend body for the tests of his senses, on a pretend clock. How he speaks, stops
and falls asleep is the Pi's own code, and so is the Mac's end of the connection. The
network, the lights and the room are left out: test/body_sim.py has those."""

import asyncio
from collections import deque
from collections.abc import Callable
from typing import Any

import numpy as np
from interface_ears import Ears, quiet
from speaker_sim import SimSpeaker

from robin.body.attention import Attention, State
from robin.body.mac import Connected
from robin.body.voice import Mouth
from robin.body.wire import (
    PIECE,
    RATE,
    Asleep,
    Channel,
    Chunk,
    Decoder,
    Eye,
    Eyes,
    Hello,
    Hush,
    Message,
    Move,
    NoStill,
    Ping,
    Pong,
    Pose,
    Rest,
    Said,
    Sleep,
    Sound,
    Speak,
    SpeakEnd,
    Stay,
    Still,
    Three,
    Voice,
    Woken,
)
from robin.interface.hearing import Samples

LATE = 0.03  # s each way
SEES = 0.4  # s to take a still


class _Wire:
    """What Connected writes to, instead of a socket."""

    def __init__(self, body: PretendBody) -> None:
        self._body, self._decoder, self.transport = body, Decoder(), self

    def write(self, data: bytes) -> None:
        for m in self._decoder.feed(data):
            self._body.later(self._body.down, self._body.obey, m)

    def abort(self) -> None: ...


class PretendBody:
    def __init__(self, ears: Ears, name: str = "robin-1", voice: float = 100.0) -> None:
        self._loop = asyncio.get_running_loop()
        self._ears = ears
        self.start = voice  # his clock isn't the Mac's
        self.attention = Attention(self.clock)
        self.speaker = SimSpeaker(self.clock)
        self.mouth = Mouth(self.speaker, self.clock)
        lines: Any = {c: _Wire(self) for c in Channel}
        self.connected = Connected(Hello(name, "talk", "s", "1"), lines)
        self.got: list[tuple[float, Message]] = []  # all that the Mac said, and when
        self.started: list[float] = []  # when each was first heard
        self.spoke: list[int] = []  # Speak.number of each that was begun
        self._room = np.zeros(0, np.float32)
        self.stills = True  # his camera works
        self.still = b"a still"  # what it takes
        self.neck: float | None = None  # where his head is turned to, if it can
        self.nod = -10.0  # and that
        self.direction: float | None = 12.0  # where what he hears comes from
        self.answers = True  # he says how far he got, when he's stopped
        self._told = State.ASLEEP
        self.others: Callable[[Message], None] = lambda _: None  # his wheels, say
        self.watching: Eye | None = None
        self._up: deque[Message] = deque()  # on their way, to the Mac and from it
        self.down: deque[Message] = deque()
        self.on = True
        self._task = asyncio.create_task(self._live())

    def clock(self) -> float:
        return self.start + self._loop.time()

    def later(self, way: deque[Any], what: Any, m: Any) -> None:
        """In order, even those of one moment: a connection never swaps two."""
        way.append(m)
        self._loop.call_later(LATE, lambda: what(way.popleft()))

    def tell(self, m: Message) -> None:
        if self.on:
            self.later(self._up, self.connected.hear, m)

    # ---- people ----

    def call(self) -> None:
        """Somebody says "Hello Robin"."""
        awake = self.attention.state is State.AWAKE
        self.mouth.hush()
        if awake:
            self.tell(Woken(12.0, 0.9))
        self.attention.name(self.clock())

    def hear(self, words: str) -> None:
        """Somebody says it now, one word every 0.32 s."""
        self._room = np.concatenate([self._room, self._ears.say(words)])

    def play(self, sound: Samples) -> None:
        """A recording of somebody, at RATE."""
        self._room = np.concatenate([self._room, sound])

    def pause(self, seconds: float) -> None:
        self._room = np.concatenate([self._room, quiet(seconds)])

    def vanish(self) -> None:
        """Switched off, or out of the Wi-Fi's reach."""
        self.on = False
        self._task.cancel()
        self.connected.close("no answer")

    # ---- his own part ----

    async def _live(self) -> None:
        size = round(PIECE * RATE)
        while True:
            self.attention.tick(True)
            now = self.attention.state
            if now is not self._told:
                if now is State.AWAKE:
                    self.tell(Woken(None, 0.8))
                elif now is State.ASLEEP and self._told is State.AWAKE:
                    self.tell(Asleep(self.attention.why))
                self._told = State.AWAKE if now is State.AWAKE else State.ASLEEP
            self.mouth.tick()
            for m in self.mouth.news():
                if m.what is Said.STARTED:
                    self.started.append(self._loop.time())
                if self.answers:
                    self.tell(m)
            piece, self._room = self._room[:size], self._room[size:]
            if piece.any():
                self.attention.speech()
            if now is State.AWAKE:
                piece = np.pad(piece, (0, size - len(piece)))
                data = (piece * 32768).astype("<i2").tobytes()
                sound = data, self.clock(), self.mouth.busy, None, self.direction
                self.tell(Sound(*sound))
            busy = now is not State.ASLEEP or self.mouth.busy or len(self._room)
            await asyncio.sleep(PIECE if busy else 5 * PIECE)

    def obey(self, m: Message) -> None:
        if not self.on:
            return
        self.got.append((self._loop.time(), m))
        self.others(m)
        match m:
            case Stay():
                self.attention.stay(m.seconds)
            case Sleep() | Rest():
                self.attention.rest("the Mac said so")
            case Speak():
                self.spoke.append(m.number)
                self.mouth.speak(m.number, m.answers, m.named)
            case Voice():
                self.mouth.add(m.data)
            case SpeakEnd():
                self.mouth.end()
            case Hush():
                self.mouth.hush()
            case Eyes():
                self.watching = m.eye
            case Move() if self.neck is not None:
                self._turning = asyncio.create_task(self._turns(m.angle))
            case Still():
                self._loop.call_later(SEES, self._see, m.eye)
            case Ping():
                self.tell(Pong(m.number, self.clock()))
            case _:
                pass

    def _see(self, eye: Eye) -> None:
        if not self.stills:
            self.tell(NoStill(eye, "its light went out"))
            return
        self.picture(eye, True, self.still)

    async def _turns(self, to: Three) -> None:
        """At 40 degrees a second, and he says where it is five times a second."""
        while self.neck is not None and (self.nod, self.neck) != (to[0], to[2]):
            await asyncio.sleep(0.2)
            self.nod += max(-8.0, min(8.0, to[0] - self.nod))
            self.neck += max(-8.0, min(8.0, to[2] - self.neck))
            self.holds(self.neck)

    def holds(self, turn: float, by_hand: bool = False) -> None:
        joints = "holding", "holding", "holding"
        self.tell(Pose(self.clock(), (self.nod, 0, turn), joints, True, by_hand))

    def picture(self, eye: Eye, still: bool, jpeg: bytes) -> None:
        self.tell(Chunk(jpeg, self.clock(), 1, eye, still, True))

    # ---- what a test asks ----

    def told[T](self, kind: type[T]) -> list[T]:
        return [m for _, m in self.got if isinstance(m, kind)]

    def when(self, kind: type[Any]) -> list[float]:
        return [t for t, m in self.got if isinstance(m, kind)]
