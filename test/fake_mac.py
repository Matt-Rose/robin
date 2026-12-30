"""The Mac's end for `fake_body.py`: the network, which can be pulled or worsened, and a
parrot that says back what it heard."""

import asyncio
import math
import random
import threading
import time
from array import array
from collections import deque
from collections.abc import Callable
from pathlib import Path

from robin.body.gate import Picture, Pipe
from robin.body.mac import Connected, Event, Mac
from robin.body.sound import Talking
from robin.body.tls import Identity
from robin.body.wire import (
    PIECE,
    Asleep,
    Blinks,
    Eye,
    EyeLook,
    Eyes,
    Look,
    Move,
    Movement,
    NoStill,
    Said,
    Sound,
    Speak,
    SpeakEnd,
    Speaking,
    Stay,
    Still,
    Trouble,
    Voice,
    Woken,
)
from robin.head_link import Rgb

NAME = "robin-1"  # what the body is called

type Note = Callable[[str], None]

# s until the first stall, and between two. Measured on a real Mac's Wi-Fi: nothing
# passes either way for a while, even to the router, and then all of it at once.
SOON, EVERY = 0.5, 17.0


class Cable:
    """The network between them, which can be pulled. Then nothing moves, and nobody is
    told, as with real Wi-Fi."""

    def __init__(self, to: int) -> None:
        self._to = to
        self.whole = asyncio.Event()
        self.whole.set()
        self._server: asyncio.Server | None = None
        self._how: frozenset[str] = frozenset()  # "poor", as in HARDWARE.md, "stalls"
        self.lasts = 0.6, 2.3  # s that a stall takes: from, to
        self._random = random.Random(1)
        self._quiet = 0.0, 0.0  # from when until when nothing at all gets through
        self._now = 0  # which connections still are: those since the last vanish()
        # Kept here, or Python would throw away what waits for it, and so close it.
        self._never = asyncio.Event()

    def vanish(self) -> None:
        """One end has lost its power. The other isn't told, now or later. From any
        thread, at once: whatever that end does next, such as closing, stays with it."""
        self._now += 1

    def be(self, how: str, on: bool) -> None:
        """ "poor" or "stalls", or no more so."""
        self._how = self._how | {how} if on else self._how - {how}
        begins, ends = self._quiet
        if not begins <= time.monotonic() < ends:  # that one goes on to its end
            self._quiet = self._next(SOON) if self._how else (0.0, 0.0)

    def _next(self, wait: float) -> tuple[float, float]:
        between, lasts = (2, 20), (1, 3)
        if "stalls" in self._how:
            between, lasts = (wait, wait), self.lasts
        begins = time.monotonic() + self._random.uniform(*between)
        return begins, begins + self._random.uniform(*lasts)

    @property
    def blocked(self) -> bool:
        """Does nothing at all get through at this moment?"""
        begins, ends = self._quiet
        return not self.whole.is_set() or begins <= time.monotonic() < ends

    async def _air(self) -> None:
        """It waits as long as such Wi-Fi would keep this back."""
        if not self._how:
            return
        if time.monotonic() >= self._quiet[1]:
            self._quiet = self._next(EVERY)
        if "poor" in self._how and self._random.random() < 0.05:
            await asyncio.sleep(self._random.uniform(0.15, 0.4))
        begins, ends = self._quiet
        if begins <= time.monotonic() < ends:
            await asyncio.sleep(ends - time.monotonic())

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._join, "127.0.0.1", 0)
        return self._server.sockets[0].getsockname()[1]

    def stop(self) -> None:
        if self._server:
            self._server.close()

    async def _join(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            await self.whole.wait()
            r2, w2 = await asyncio.open_connection("127.0.0.1", self._to)
        except OSError:
            w.transport.abort()
            return
        try:
            async with asyncio.TaskGroup() as both:
                both.create_task(self._pass_on(r, w2))
                both.create_task(self._pass_on(r2, w))
        except* OSError:
            pass
        finally:
            w.transport.abort()
            w2.transport.abort()

    async def _pass_on(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        since, data = self._now, b"-"
        while data:
            try:
                data = await r.read(1 << 16)
            except OSError:
                data = b""
            await self._air()
            await self.whole.wait()
            if since != self._now:
                await self._never.wait()  # until all of this ends
            w.write(data)
            await w.drain()
        raise ConnectionResetError("one end has gone, so the other goes too")


class ByAir:
    """A connection of his, for which nothing has arrived while the network is blocked.
    This Mac's own system says at once that it has, since it's all inside this Mac."""

    def __init__(self, pipe: Pipe, blocked: Callable[[], bool]) -> None:
        self._pipe = pipe
        self._blocked = blocked
        self._gone = 0
        self.send, self.receive, self.cut = pipe.send, pipe.receive, pipe.cut

    @property
    def ready(self) -> bool:
        return self._pipe.ready

    @property
    def closed(self) -> str:
        return self._pipe.closed

    @property
    def sent(self) -> int:
        return self._pipe.sent

    @property
    def gone(self) -> int:
        if self.closed or not self._blocked():
            self._gone = self._pipe.gone
        return self._gone

    @property
    def trip(self) -> float | None:
        return self._pipe.trip


def _eyes(colour: Rgb, bright: float = 1, upper: float = 0, left: float = 0) -> EyeLook:
    return EyeLook(colour, bright, upper, left=left)


# Plain ones, to see that they work. His own character isn't in this repository.
_GOLD, _GREEN, _PINK = (220, 154, 0), (20, 110, 30), (130, 30, 50)
LOOKS = [
    ("plain", Look(blinks=Blinks(4))),
    ("wide", Look(_eyes(_GOLD), _eyes(_GOLD), blinks=Blinks(6), brows=(20, 20))),
    ("sleepy", Look(_eyes(_GOLD, 1, 0.5), _eyes(_GOLD, 1, 0.5), blinks=Blinks(3))),
    ("aside", Look(_eyes(_GREEN, left=1), _eyes(_GREEN, left=1), brows=(-15, 15))),
    ("shimmering", Look(_eyes(_PINK), _eyes(_PINK), Movement.SHIMMERING, 0.8)),
]


def higher(data: bytes) -> bytes:
    """From the microphone's rate to the voice's, three times as many."""
    found = array("h")
    last = 0
    for x in array("h", data):
        found.extend((last + (x - last) // 3, last + (x - last) * 2 // 3, x))
        last = x
    return found.tobytes()


class Parrot:
    """Says back what it heard, with a new look each time. It thinks about nothing."""

    BEFORE, AFTER = 5, 5  # pieces around a sentence to repeat as well
    ENOUGH = 3  # pieces of talk, or it was only a noise
    OVER = 30  # pieces of silence, and the sentence has ended
    LONGEST = 1000  # pieces to repeat: 20 s

    def __init__(self, body: Connected, note: Note) -> None:
        self._body = body
        self._note = note
        self._talking = Talking()
        self._pieces: deque[Sound] = deque(maxlen=self.BEFORE)
        self._loud = 0
        self._end = (0.0, 0.0, 0)  # the last loud piece: the Pi's end of it, when it
        # came here, and how many pieces there were by then
        self._number = 0
        self._own: dict[int, float] = {}  # s that each answer took here
        self.delays: list[float] = []  # s that the Pi's side added to each
        self.pictures = 0

    async def run(self) -> None:
        async for e in self._body:
            self._hear(e)
        self._note(f"the Mac: the body has gone: {self._body.gone}")

    def still(self) -> None:
        self._body.say(Still(Eye.RIGHT))

    def _hear(self, e: Event) -> None:
        match e:
            case Woken():
                self._forget()
                self._body.say(Stay(30))
                self._body.say(Eyes(Eye.RIGHT))
                self._look()
                self._note("the Mac: he's awake. Say something")
            case Asleep():
                self._note(f"the Mac: he went to sleep: {e.why}")
            case Sound():
                self._listen(e)
            case Picture():
                self.pictures += 1
                if e.still:
                    self._note(f"the Mac: got a still, {len(e.jpeg) // 1000} KB")
            case NoStill():
                self._note(f"the Mac: no still: {e.why}")
            case Trouble():
                now = [
                    f"{s.side} {s.part}: {s.what}".strip() for s in e.seen if s.there
                ]
                self._note(f"the Mac: wrong with him: {', '.join(now) or 'nothing'}")
            case Speaking():
                self._spoken(e)
            case _:
                pass

    def _forget(self) -> None:
        self._pieces = deque(maxlen=self.BEFORE)
        self._loud = 0

    def _listen(self, s: Sound) -> None:
        if s.while_speaking:
            self._forget()
            return
        self._pieces.append(s)
        if self._talking.hears(s.data):
            if not self._loud:
                self._pieces = deque(self._pieces, maxlen=self.LONGEST)
            self._loud += 1
            self._end = s.taken + PIECE, time.monotonic(), len(self._pieces)
        elif self._loud and len(self._pieces) - self._end[2] >= self.OVER:
            if self._loud >= self.ENOUGH:
                self._answer()
            self._forget()
        elif self._loud and len(self._pieces) == self.LONGEST:
            self._answer()
            self._forget()

    def _answer(self) -> None:
        ended, came, n = self._end
        self._number += 1
        self._body.say(Stay(30))
        self._look()
        self._body.say(Speak(self._number, ended, named=False))
        for s in list(self._pieces)[: n + self.AFTER]:
            self._body.say(Voice(higher(s.data)))
        self._body.say(SpeakEnd())
        self._own[self._number] = time.monotonic() - came

    def _look(self) -> None:
        name, look = LOOKS[self._number % len(LOOKS)]
        self._body.say(look)
        turn = 15 * math.sin(self._number)
        self._body.say(Move((0, 0, turn), (40, 40, 40)))
        self._note(f"the Mac: looks {name}")

    def _spoken(self, e: Speaking) -> None:
        if e.what is Said.STOPPED:
            self._note(f"the Mac: he stopped after {e.played:.1f} s")
        if e.delay is None:
            return
        ours = e.delay - self._own.pop(e.number)
        self.delays.append(ours)
        self._note(
            f"delay: {e.delay * 1000:.0f} ms from the end of your sentence, of which"
            f" this side added {ours * 1000:.0f}"
        )


class MacSide(threading.Thread):
    """The cable, and the parrot if nobody else is there to answer."""

    def __init__(self, me: Identity | None, body: Path, port: int, note: Note) -> None:
        super().__init__(daemon=True, name="mac")
        self._me, self._certificate, self._port = me, body, port
        self._note = note
        self._loop = asyncio.new_event_loop()
        self._over = asyncio.Event()
        self._cable: Cable | None = None
        self._parrot: Parrot | None = None
        self._ready = threading.Event()
        self.port = 0  # to call
        self.delays: list[float] = []
        self.pulled = False

    def begin(self) -> None:
        self.start()
        if not self._ready.wait(10):
            raise RuntimeError("the Mac's end didn't start")

    def run(self) -> None:
        with asyncio.Runner(loop_factory=lambda: self._loop) as runner:
            runner.run(self._main())  # and then stops whatever is left

    async def _main(self) -> None:
        if self._me is None:
            await self._until_over(self._port)
            return
        async with Mac(self._me, {NAME: self._certificate}, 0, "127.0.0.1") as mac:
            answering = asyncio.create_task(self._answer(mac))
            await self._until_over(mac.port)
            answering.cancel()

    async def _until_over(self, port: int) -> None:
        self._cable = Cable(port)
        self.port = await self._cable.start()
        self._ready.set()
        await self._over.wait()
        self._cable.stop()

    async def _answer(self, mac: Mac) -> None:
        while True:
            body = await mac.next()
            self._note("the Mac: the body has called")
            self._parrot = Parrot(body, self._note)
            self._parrot.delays = self.delays
            await self._parrot.run()

    # ---- from the other thread ----

    def pull(self, pulled: bool) -> None:
        self.pulled = pulled
        if self._cable:
            whole = self._cable.whole
            self._loop.call_soon_threadsafe(whole.clear if pulled else whole.set)

    def worsen(self, how: str, on: bool) -> None:
        """Its Wi-Fi is "poor", or "stalls". Or no more so."""
        if self._cable:
            self._cable.be(how, on)

    def stalls_last(self, least: float, most: float) -> None:
        """In s. Over about 1 s he hangs up, and sleeps."""
        if self._cable:
            self._cable.lasts = least, most

    @property
    def blocked(self) -> bool:
        return self._cable is not None and self._cable.blocked

    def vanish(self) -> None:
        if self._cable:
            self._cable.vanish()

    def still(self) -> None:
        if self._parrot:
            self._loop.call_soon_threadsafe(self._parrot.still)

    def end(self) -> None:
        self._loop.call_soon_threadsafe(self._over.set)
        self.join(3)
