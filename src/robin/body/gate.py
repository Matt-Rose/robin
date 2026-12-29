"""The one way out of the Pi. Design: body/README.md, "The gate".

Nothing else in this program may open a connection, and a test reads the imports to be
sure. Every piece of sound, and every part of a picture, is asked about here just
before it leaves, and again if it has to wait.

    gate.receive()   # what the Mac says
    gate.flush()     # what may leave now, leaves
    gate.holding     # keep these signs on: something is still on its way

Both are called every 10 ms by the one loop that decides everything. `Deadman` is the
only thing here that runs beside it.
"""

import fcntl
import math
import secrets
import select
import socket
import ssl
import struct
import sys
import termios
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol as Interface

from robin.body.attention import HELD, Attention, State
from robin.body.wire import (
    ALIVE,
    CHUNK,
    MORE,
    SILENCE,
    Alive,
    Allow,
    Arm,
    Around,
    BadMessage,
    Channel,
    Chunk,
    Claude,
    Clear,
    Counted,
    Decoder,
    Drive,
    Eye,
    Eyes,
    FromPi,
    Gyro,
    Hello,
    Hush,
    InFront,
    Look,
    Message,
    Move,
    NoStill,
    Ping,
    Pong,
    Refused,
    Sleep,
    Slice,
    Sound,
    Speak,
    SpeakEnd,
    Stay,
    Still,
    Updates,
    Voice,
    Welcome,
    Wish,
    encode,
)
from robin.head_link import Sign

# Bytes that may be on their way at once. Past this gate they can't be called back,
# except by cutting the connection.
ROOM = {Channel.TALK: 1 << 13, Channel.PICTURES: 1 << 15}
FILLER = 16  # Pings that may wait for what they asked for. More, and some are lost
STUCK = 1.0  # s. Sound or a picture on its way for longer than this is cut off
# s without a flush before the deadman cuts off what's on its way. A confirmation may be
# 0.3 s old already, and the head's light lasts 0.5 s without commands. So this and the
# deadman's own pace must fit in the 0.2 s between them.
STALLED = 0.12
PACE = 0.02
_TRIP = 68  # where tcpi_rtt is in Linux's struct tcp_info, in us
SOON, LATER = 0.5, 2.0  # s before calling the Mac again: the first time, and after that
GREETING = 5.0  # s for the Mac to answer a new connection
NOTHING = Sign(0)
SINGLE: tuple[Sign, ...] = (Sign.EARS, Sign.EYES, Sign.STILL_LEFT, Sign.STILL_RIGHT)


class Pipe(Interface):
    """An encrypted connection. TlsPipe is the real one; the simulator has another."""

    @property
    def ready(self) -> bool: ...  # both sides have shown who they are
    @property
    def closed(self) -> str: ...  # why, or "" while it's open
    @property
    def sent(self) -> int: ...  # bytes given to it so far, as it counts them
    @property
    def gone(self) -> int: ...  # how many of those have reached the Mac
    def send(self, data: bytes, /) -> None: ...
    @property
    def trip(self) -> float | None: ...  # s to the Mac and back, if anybody knows
    def receive(self) -> bytes: ...
    def cut(self) -> None: ...  # at once, throwing away whatever hasn't left


type Dial = Callable[[Channel], Pipe | None]  # None: the Mac's address isn't known yet


@dataclass(frozen=True)
class Picture:
    jpeg: bytes
    taken: float  # when it began to be taken, not when it arrived
    eye: Eye
    still: bool = False

    @property
    def sign(self) -> Sign:
        if not self.still:
            return Sign.EYES
        return Sign.STILL_LEFT if self.eye is Eye.LEFT else Sign.STILL_RIGHT


class Verdict(Enum):
    SEND = 0
    WAIT = 1
    DROP = 2


class Line:
    """One connection, and what's still on its way through it."""

    def __init__(self, pipe: Pipe, room: int, now: float) -> None:
        self.pipe = pipe
        self.room = room
        self.greeted = self.welcomed = False
        self.heard = self.said = now
        self._decoder = Decoder()
        self._going: deque[tuple[int, Sign, float]] = (
            deque()
        )  # up to where, what, since

    @property
    def waiting(self) -> int:
        return self.pipe.sent - self.pipe.gone

    def send(self, data: bytes, now: float, sign: Sign = NOTHING) -> None:
        self.pipe.send(data)
        self.said = now
        if sign:
            self._going.append((self.pipe.sent, sign, now))

    def holding(self) -> Sign:
        """The signs of what hasn't reached the Mac yet."""
        gone = self.pipe.gone
        while self._going and self._going[0][0] <= gone:
            self._going.popleft()
        signs = NOTHING
        for _, sign, _ in self._going:
            signs |= sign
        return signs

    def oldest(self) -> float:
        return self._going[0][2] if self._going else math.inf

    def read(self, now: float) -> list[Message]:
        data = self.pipe.receive()
        if data:
            self.heard = now
        return self._decoder.feed(data)


class Gate:
    def __init__(
        self,
        body: str,
        program: str,
        attention: Attention,
        showing: Callable[[Sign], bool],  # HeadLink.confirmed
        dial: Dial,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._body = body
        self._program = program
        self._attention = attention
        self._showing = showing
        self._dial = dial
        self._clock = clock
        self._lines: dict[Channel, Line] = {}
        self._call_at = -math.inf
        self._pause = SOON
        self._session = ""
        # When each light was seen to come on. A picture must be younger than its own.
        self._lit = dict.fromkeys(SINGLE, math.inf)
        self._sound: deque[Sound] = deque()
        self._next: dict[bool, Picture] = {}  # waiting its turn: a still, a frame
        self._filler: deque[tuple[Channel, Ping]] = deque(maxlen=FILLER)
        self._current: Picture | None = None
        self._at = 0  # how much of it has been sent
        self._number = 0
        self._flushed = -math.inf
        self.holding = NOTHING
        self.trouble = ""  # why there's no connection
        self.signal: int | None = None  # dBm of the Wi-Fi, for a Pong

    # ---- the connection ----

    @property
    def connected(self) -> bool:
        return bool(self._lines) and all(x.welcomed for x in self._lines.values())

    @property
    def trip(self) -> float | None:
        """s to the Mac and back, over the slower of the two."""
        if not self.connected:
            return None
        known = [line.pipe.trip for line in self._lines.values()]
        return max((t for t in known if t is not None), default=None)

    @property
    def calling(self) -> bool:
        """Is there a connection, or the start of one?"""
        return bool(self._lines)

    def _call(self, now: float) -> None:
        if now < self._call_at:
            return
        lines: dict[Channel, Line] = {}
        for channel in Channel:
            pipe = self._dial(channel)
            if pipe is None:
                self._call_at = now + SOON
                break
            lines[channel] = Line(pipe, ROOM[channel], now)
        else:
            self._session = secrets.token_hex(8)
            self._lines = lines
            return
        for line in lines.values():
            line.pipe.cut()

    def hang_up(self, why: str) -> None:
        now = self._clock()
        self._pause = SOON if self.connected else LATER
        self._call_at = now + self._pause
        self.trouble = why
        self._cut()
        self._lines = {}
        self._sound.clear()
        self._next.clear()
        self._filler.clear()
        self._current = None
        self.holding = NOTHING

    def _cut(self) -> None:
        for line in self._lines.values():
            line.pipe.cut()

    def receive(self) -> list[Wish]:
        """What the Mac says. Also calls it, greets it, and notices when it has gone."""
        now = self._clock()
        if not self._lines:
            self._call(now)
        found: list[Wish] = []
        for channel, line in self._lines.items():
            try:
                messages = line.read(now)
            except BadMessage as e:
                self.hang_up(str(e))
                return []
            for m in messages:
                match m:
                    case Welcome():
                        line.welcomed = True
                    case Refused():
                        self.hang_up(f"refused: {m.why}")
                        return []
                    case Alive():
                        pass
                    case Ping():
                        if m.more > 0:
                            self._filler.append((channel, m))
                        else:
                            pong = Pong(m.number, now, self.signal)
                            line.send(encode(pong, now), now)
                    case Stay() | Sleep() | Eyes() | Still() | Look() | Move():
                        found.append(m)
                    case (
                        Speak() | Voice() | SpeakEnd() | Hush() | Updates() | Counted()
                    ):
                        found.append(m)
                    case Drive() | Arm() | Clear() | Allow() | Claude():
                        found.append(m)
                    case _:
                        self.hang_up("the Mac sent something that only the Pi may")
                        return []
            if line.pipe.closed:
                self.hang_up(line.pipe.closed)
                return []
            if now - line.heard > (SILENCE if line.welcomed else GREETING):
                self.hang_up("no answer")
                return []
            if line.pipe.ready and not line.greeted:
                line.greeted = True
                hello = Hello(self._body, channel, self._session, self._program)
                line.send(encode(hello, now), now)
            if line.welcomed and now - line.said >= ALIVE:
                line.send(encode(Alive(), now), now)
        return found

    def tell(self, m: FromPi) -> None:
        """A message that has no sound or picture in it. Lost if the Mac isn't there."""
        if isinstance(m, Sound | Chunk):
            raise TypeError("sound and pictures go through offer()")
        if isinstance(m, Slice | Gyro | InFront):
            raise TypeError("what's around him goes through sense()")
        if self.connected:
            now = self._clock()
            self._lines[Channel.TALK].send(encode(m, now), now)

    def sense(self, m: Around) -> None:
        """Where things and people are around him is private too. It goes only while
        he's awake or out, and all but the gyro's only while his eyes are lit. They stay
        lit until the Mac has it. Nothing waits here: what a slow link has no room for
        is lost, and never in the way of his hearing."""
        a = self._attention
        if not self.connected or not a.may_see(m.at):
            return
        # The gyro says no more than his ears' light does, while that's lit.
        by_ears = isinstance(m, Gyro) and a.may_hear(m.at)
        sign = Sign.EARS if by_ears else Sign.EYES
        if not self._showing(sign):
            return
        line, data = self._lines[Channel.TALK], encode(m)
        # What's in front of him is the first to go: his lidar is what he finds his
        # way by. With 0.3 here, a delay of 20 ms each way already costs a quarter.
        share = 0.4 if isinstance(m, InFront) else 0.5
        if line.waiting + len(data) <= share * line.room:
            self.holding |= sign  # first, for the deadman to see
            line.send(data, self._clock(), sign)

    # ---- what needs a light ----

    def offer(self, what: Sound | Picture) -> None:
        """Something that may leave, if and when flush() finds that it may. Only the
        newest frame of video waits: a slow link means fewer, not later."""
        if isinstance(what, Sound):
            self._sound.append(what)
        else:
            self._next[what.still] = what

    @property
    def waiting(self) -> bool:
        """Is there a picture, or part of one, or a long Pong, that hasn't left?"""
        return self._current is not None or bool(self._next) or bool(self._filler)

    def give_up(self, sign: Sign) -> None:
        """Send no more of this. What's on its way still needs its light."""
        if sign is Sign.EARS:
            self._sound.clear()
        self._next = {k: p for k, p in self._next.items() if p.sign != sign}
        if self._current and self._current.sign == sign:
            self._current = None

    def busy(self, sign: Sign) -> bool:
        """Is there still something of this kind to send, or on its way?"""
        pictures = [*self._next.values(), *([self._current] if self._current else [])]
        return bool(self.holding & sign) or any(p.sign == sign for p in pictures)

    def _verdict(self, sign: Sign, taken: float, size: int, line: Line) -> Verdict:
        """May this leave, at this moment? The numbers are the design's."""
        a = self._attention
        if sign is not Sign.EARS:  # 1
            if not a.may_see(taken):
                return Verdict.DROP
        elif a.state is State.ASLEEP or taken < a.since:
            return Verdict.DROP
        elif a.state is State.WAKING:  # his ears' light is still on its way
            return Verdict.WAIT
        if not self._showing(sign):  # 2
            return Verdict.DROP
        if sign is not Sign.EARS and taken < self._lit[sign]:  # 3
            return Verdict.DROP
        if line.waiting + size > line.room:  # 4
            return Verdict.WAIT
        return Verdict.SEND

    def flush(self) -> None:
        now = self._flushed = self._clock()
        for sign in SINGLE:
            on = self._showing(sign)
            self._lit[sign] = min(self._lit[sign], now) if on else math.inf
        for line in self._lines.values():
            signs = line.holding()
            if signs and not self._showing(signs):
                self.hang_up("a light went out with something on its way")
                return
            if line.oldest() < now - STUCK:
                self.hang_up("something on its way was stuck")
                return
        if not self.connected:
            self._sound.clear()
            self._next.clear()
            return
        self._flush_sound(now)
        self._flush_pictures(now)
        self._flush_filler(now)
        self._hold()

    def _hold(self) -> None:
        signs = NOTHING
        for line in self._lines.values():
            signs |= line.holding()
        self.holding = signs

    def _flush_filler(self, now: float) -> None:
        """What a Ping asked for leaves as pictures do, a little at a time and between
        two ticks too, so that it shows how much of them would fit."""
        while self._filler:
            channel, m = self._filler[0]
            line = self._lines[channel]
            pong = Pong(m.number, now, self.signal, "x" * min(m.more, MORE))
            data = encode(pong, now)
            if line.waiting and line.waiting + len(data) > line.room:
                return
            self._filler.popleft()
            line.send(data, now)

    def _flush_sound(self, now: float) -> None:
        line = self._lines[Channel.TALK]
        while self._sound:
            piece = self._sound[0]
            if piece.taken < now - HELD:
                self._sound.popleft()
                continue
            data = encode(piece)
            verdict = self._verdict(Sign.EARS, piece.taken, len(data), line)
            if verdict is Verdict.WAIT:
                return
            self._sound.popleft()
            if verdict is Verdict.SEND:
                self.holding |= Sign.EARS  # first, for the deadman to see
                line.send(data, now, Sign.EARS)

    def _flush_pictures(self, now: float) -> None:
        line = self._lines[Channel.PICTURES]
        while True:
            if self._current is None:
                if not self._next:
                    return
                self._current = self._next.pop(max(self._next))  # a still goes first
                self._at = 0
                self._number = (self._number + 1) & 0xFFFFFFFF
            p = self._current
            part = p.jpeg[self._at : self._at + CHUNK]
            last = self._at + len(part) >= len(p.jpeg)
            data = encode(Chunk(part, p.taken, self._number, p.eye, p.still, last))
            verdict = self._verdict(p.sign, p.taken, len(data), line)
            if verdict is Verdict.WAIT:
                return
            if verdict is Verdict.SEND:
                self.holding |= p.sign
                line.send(data, now, p.sign)
                self._at += len(part)
            if verdict is Verdict.DROP or last:
                self._current = None
            if verdict is Verdict.DROP and p.still:
                self.tell(NoStill(p.eye, "its light went out, or came on too late"))

    def guard(self) -> None:
        """From another thread, or by the simulator. If the loop has stalled, the head
        will soon show a face of its own, and the light mustn't go before the sound."""
        if self.holding and self._clock() - self._flushed > STALLED:
            self._cut()


class Deadman(threading.Thread):
    """Calls guard() even if the loop hangs. A crash needs no help: see SO_LINGER."""

    def __init__(self, gate: Gate) -> None:
        super().__init__(daemon=True, name="deadman")
        self._gate = gate
        self._over = threading.Event()

    def run(self) -> None:
        while not self._over.wait(PACE):
            self._gate.guard()

    def stop(self) -> None:
        self._over.set()


# ---- the real connection ----


@dataclass(frozen=True)
class Identity:
    certificate: Path
    key: Path


def pinned(server: bool, me: Identity, others: Mapping[str, Path]) -> ssl.SSLContext:
    """TLS 1.3 with a certificate on both sides, and these others only."""
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    c.minimum_version = ssl.TLSVersion.TLSv1_3
    c.check_hostname = False  # it's known by its key, not by its address
    c.verify_mode = ssl.CERT_REQUIRED
    c.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c.load_cert_chain(me.certificate, me.key)
    for path in others.values():
        c.load_verify_locations(path)
    if server:
        c.num_tickets = 0  # nobody comes back without showing who they are
    return c


def fingerprint(path: Path) -> bytes:
    """The certificate itself, as the other side presents it."""
    return ssl.PEM_cert_to_DER_cert(path.read_text())


class TlsPipe:
    """Encrypts here, and gives the system only bytes that the gate has let through, so
    that what's on its way can be counted and thrown away."""

    def __init__(
        self, address: tuple[str, int], context: ssl.SSLContext, pin: bytes
    ) -> None:
        family = socket.AF_INET6 if ":" in address[0] else socket.AF_INET
        s = socket.socket(family, socket.SOCK_STREAM)
        s.setblocking(False)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        # However this socket is closed, by a crash too, whatever the system still
        # holds is thrown away. Without this the system goes on sending it.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        if sys.platform == "linux":
            # If the whole program is frozen, the deadman too, only the system can still
            # give up. It counts from its first retry, and only while nothing at all
            # is answered. See "Accepted" in body/README.md. Not tried yet: Linux only.
            ms = round(STUCK * 1000)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, ms)
        self._socket = s
        self._in, self._out = ssl.MemoryBIO(), ssl.MemoryBIO()
        self._tls = context.wrap_bio(self._in, self._out)
        self._pin = pin
        self._connected = False
        self._unsent = bytearray()
        self.ready = False
        self.closed = ""
        self.sent = 0
        try:
            s.connect(address)
        except BlockingIOError:
            pass
        except OSError as e:
            self._close(str(e))

    def _close(self, why: str) -> None:
        # The deadman may be here while the loop is stuck in the middle of a send. So
        # the socket goes first, and nothing is changed that the loop may be holding.
        self.closed = self.closed or why
        self.ready = False
        try:
            self._socket.close()
        except OSError:
            pass  # it's closed all the same
        self._unsent = bytearray()

    def cut(self) -> None:
        self._close("cut")

    @property
    def gone(self) -> int:
        if self.closed:
            return self.sent
        try:
            if sys.platform == "darwin":
                n = self._socket.getsockopt(socket.SOL_SOCKET, 0x1024)  # SO_NWRITE
            else:
                answer = fcntl.ioctl(self._socket, termios.TIOCOUTQ, bytes(4))
                n = int.from_bytes(answer, sys.byteorder)
        except (OSError, ValueError) as e:
            self._close(str(e))
            return self.sent
        return self.sent - len(self._unsent) - n

    @property
    def trip(self) -> float | None:
        """As Linux measures it, on what it sends anyway, and smoothed."""
        if sys.platform != "linux" or self.closed:
            return None
        try:
            info = self._socket.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 104)
            return struct.unpack_from("<I", info, _TRIP)[0] / 1e6 or None
        except OSError, struct.error:
            return None

    def _push(self) -> None:
        data = self._out.read()
        self.sent += len(data)
        self._unsent += data
        try:
            while self._unsent:
                del self._unsent[: self._socket.send(self._unsent)]
        except BlockingIOError:
            pass

    def send(self, data: bytes) -> None:
        if self.closed:
            return
        try:
            self._tls.write(data)
            self._push()
        except (OSError, ValueError) as e:  # ssl's errors are OSErrors
            self._close(str(e))

    def receive(self) -> bytes:
        found = b""
        if self.closed:
            return found
        try:
            if not self._connected:
                if not select.select([], [self._socket], [], 0)[1]:
                    return found
                if error := self._socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
                    raise OSError(error, "can't connect")
                self._connected = True
            ended = False
            try:
                while not ended:
                    data = self._socket.recv(1 << 16)
                    self._in.write(data)
                    ended = not data
            except BlockingIOError:
                pass
            try:
                if not self.ready:
                    self._tls.do_handshake()
                    if self._tls.getpeercert(True) != self._pin:
                        raise OSError("that isn't our Mac")
                    self.ready = True
                while data := self._tls.read(1 << 16):
                    found += data
            except ssl.SSLWantReadError:
                pass
            self._push()
            if ended:
                self._close("the Mac hung up")
        except (OSError, ValueError) as e:
            self._close(str(e))
        return found


class Dialler:
    """Calls the Mac by name. Looking it up can take seconds, so a thread does it."""

    def __init__(self, host: str, port: int, me: Identity, mac: Path) -> None:
        self._host, self._port = host, port
        self._context = pinned(False, me, {"mac": mac})
        self._pin = fingerprint(mac)
        self._address: tuple[str, int] | None = None
        self._thread: threading.Thread | None = None

    def _look(self) -> None:
        try:
            found = socket.getaddrinfo(self._host, self._port, type=socket.SOCK_STREAM)
        except OSError:
            return
        # IPv4 first: an IPv6 address on the home network needs more than the address.
        found.sort(key=lambda f: f[0] != socket.AF_INET)
        self._address = (str(found[0][4][0]), self._port)

    def __call__(self, channel: Channel) -> Pipe | None:
        address = self._address
        if address is None:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._look, daemon=True)
                self._thread.start()
            return None
        if channel is list(Channel)[-1]:
            self._address = None  # look again next time: it may have moved
        return TlsPipe(address, self._context, self._pin)
