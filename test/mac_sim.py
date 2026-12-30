"""A made-up network, and a Mac at the other end of it that answers as mac.py does."""

from collections import deque
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from listener_sim import Listener

from robin.body.gate import Picture
from robin.body.mac import Assembler
from robin.body.wire import (
    ALIVE,
    Alive,
    Channel,
    Charge,
    Counted,
    Decoder,
    Drive,
    FromMac,
    Hello,
    Kept,
    Message,
    Refused,
    Sound,
    Stage,
    Update,
    Updates,
    Welcome,
    Wheels,
    encode,
)

if TYPE_CHECKING:
    from body_sim import World


@dataclass
class Net:
    up: int = 5000  # bytes a ms, for each connection. 40 Mbit/s
    delay: int = 3  # ms, each way
    stalled: bool = False  # nothing moves, and nobody is told
    away: bool = False  # nothing connects either


class SimPipe:
    """A connection with the same promises as TlsPipe."""

    def __init__(self, world: World, channel: Channel) -> None:
        self._w = world
        self.channel = channel
        self.closed = ""
        self.sent = self._left = 0
        self._opens = world.ms + 3 * world.net.delay
        self._up: deque[tuple[int, bytes]] = deque()  # when it arrives, what
        self._down: deque[tuple[int, bytes]] = deque()
        self._waiting = bytearray()
        self._acks: deque[tuple[int, int]] = deque()
        self._gone = 0
        self._judge = Listener(world)
        self.decoder = Decoder()  # the Mac's
        self.unread = b""
        self.said = 0.0  # when the Mac last said something here

    @property
    def ready(self) -> bool:
        w = self._w
        return not self.closed and w.ms >= self._opens and not w.net.away

    @property
    def gone(self) -> int:
        return self._gone

    def send(self, data: bytes) -> None:
        if not self.closed:
            self._w.check_the_gate(data)
            self._waiting += data
            self.sent += len(data)

    @property
    def trip(self) -> float:
        return 2 * self._w.net.delay / 1000

    def receive(self) -> bytes:
        found = b""
        if self._w.net.stalled:
            return found
        while self._down and self._down[0][0] <= self._w.ms:
            found += self._down.popleft()[1]
        return found

    def cut(self) -> None:
        self.closed = self.closed or "cut"
        self._waiting.clear()

    def reply(self, data: bytes) -> None:
        self._down.append((self._w.ms + self._w.net.delay, data))

    def step(self) -> bytes:
        """1 ms. What arrives at the Mac."""
        net, ms = self._w.net, self._w.ms
        if net.stalled:
            return b""
        if part := bytes(self._waiting[: net.up]):
            del self._waiting[: net.up]
            self._left += len(part)
            self._judge.hear(part)
            self._up.append((ms + net.delay, part))
            self._acks.append((ms + 2 * net.delay, self._left))
        while self._acks and self._acks[0][0] <= ms:
            self._gone = self._acks.popleft()[1]
        found = b""
        while self._up and self._up[0][0] <= ms:
            found += self._up.popleft()[1]
        return found


class SimMac:
    """Answers as mac.py does, on the made-up clock."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.heard: list[Message | Picture] = []
        self.refuse = ""
        self.away = False
        self.staying = True  # say `stay` whenever it's due
        self._stay_at = 0.0
        self.updates = Updates((), False, "")  # what it answers
        self.kept: Kept | None = None  # of his battery
        self._pictures = Assembler()
        self.seen = 0.0  # `at` of the newest Wheels
        self.going: tuple[float, float] | None = None  # speed and turn, to ask for
        self.asked = -1.0  # `seen` of its newest request to move

    def drive(self) -> None:
        if self.going:
            self.say(Drive(self.seen, *self.going))
            if any(self.going):
                self.asked = self.seen

    def say(self, m: FromMac) -> None:
        if isinstance(m, Drive) and (m.speed or m.turn):
            self._w.outings.append(self._w.clock())
        for pipe in self._w.pipes:
            if pipe.channel is Channel.TALK and not pipe.closed:
                pipe.reply(encode(m))

    def step(self, pipe: SimPipe, data: bytes) -> None:
        pipe.unread += data
        if self.away:  # its program hangs. Its system still takes what comes
            return
        now = self._w.clock()
        data, pipe.unread = pipe.unread, b""
        for m in pipe.decoder.feed(data):
            if isinstance(m, Hello):
                pipe.reply(encode(Refused(self.refuse) if self.refuse else Welcome()))
                pipe.said = now
            elif isinstance(m, Alive):
                pass
            elif isinstance(m, Update):
                self.heard.append(m)
                noted = m.id if m.stage is Stage.STARTING else ""
                pipe.reply(encode(replace(self.updates, noted=noted)))
            elif isinstance(m, Charge):
                self.heard.append(m)
                if m.asking:
                    pipe.reply(encode(Counted(self.kept)))
                else:
                    self.kept = m.kept
            elif isinstance(m, Wheels):
                self.heard.append(m)
                self.seen = m.at
                self.drive()
            elif isinstance(m, Sound) or not hasattr(m, "picture"):
                self.heard.append(m)
            elif p := self._pictures.add(m):  # pyright: ignore[reportArgumentType]
                self.heard.append(p)
        if pipe.said and now - pipe.said >= ALIVE:
            pipe.said = now
            pipe.reply(encode(Alive()))
