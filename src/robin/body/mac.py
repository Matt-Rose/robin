"""The Mac's end of the connection, for the agent (work order 14). Never on the Pi.

    async with Mac(me, {"robin-1": Path("robin-1.pem")}, port=4747) as mac:
        body = await mac.next()             # one that has called, and shown who it is
        async for event in body:            # Woken, Sound, Picture, Asleep, ...
            if isinstance(event, Woken):
                body.say(Stay(30))
        # here the body has gone: wait for it to call again

Sound arrives in order and is never dropped. Video that nobody has read is replaced by
the newest. What the agent must do in return is in body/README.md,
"What order 14 must do".
"""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Any, Self

from robin.body.gate import Picture
from robin.body.tls import Identity, fingerprint, pinned
from robin.body.wire import (
    ALIVE,
    GREETING,
    SILENCE,
    Alive,
    Asleep,
    BadMessage,
    Channel,
    Charge,
    Chunk,
    Decoder,
    Gyro,
    Hello,
    InFront,
    Message,
    NoStill,
    Open,
    Ping,
    Pong,
    Pose,
    Refused,
    Slice,
    Sound,
    Speaking,
    Trouble,
    Update,
    Welcome,
    Wheels,
    Wish,
    Woken,
    encode,
)

type Event = (
    Pong
    | Woken
    | Asleep
    | Open
    | NoStill
    | Trouble
    | Pose
    | Speaking
    | Update
    | Charge
    | Wheels
    | Slice
    | Gyro
    | InFront
    | Sound
    | Picture
)


class Assembler:
    """Puts pictures back together. One that was given up halfway never comes out."""

    def __init__(self) -> None:
        self._number: int | None = None
        self._parts: list[bytes] = []

    def add(self, c: Chunk) -> Picture | None:
        if c.picture != self._number:
            self._number, self._parts = c.picture, []
        self._parts.append(c.data)
        if not c.last:
            return None
        whole, self._number = b"".join(self._parts), None
        self._parts = []
        return Picture(whole, c.taken, c.eye, c.still)


class Connected:
    """A body that's here now. Iterate over it for what it says, until it goes."""

    def __init__(
        self, hello: Hello, lines: dict[Channel, asyncio.StreamWriter]
    ) -> None:
        self.name = hello.body
        self.program = hello.program
        self._lines = lines
        self._events: deque[Event] = deque()
        self._news = asyncio.Event()
        self._pictures = Assembler()
        self.gone = ""  # why, once it has
        self.seen = 0.0  # `at` of the newest Wheels, for whatever asks him to move

    def say(self, m: Wish | Ping) -> None:
        self._write(Channel.TALK, m)

    def ping(self, m: Ping, channel: Channel) -> None:
        """On either of the two connections. The answer comes back on the same one."""
        self._write(channel, m)

    def _write(self, channel: Channel, m: Wish | Alive | Ping | Welcome) -> None:
        if not self.gone:
            self._lines[channel].write(encode(m))

    def welcome(self) -> None:
        for channel in self._lines:
            self._write(channel, Welcome())

    def alive(self) -> None:
        for channel in self._lines:
            self._write(channel, Alive())

    def hear(self, m: Message) -> None:
        match m:
            case Chunk():
                if p := self._pictures.add(m):
                    self._add(p)
            case Woken() | Asleep() | Open() | NoStill() | Trouble() | Pose():
                self._add(m)
            case Sound() | Speaking() | Update() | Charge() | Pong():
                self._add(m)
            case Slice() | Gyro() | InFront():
                self._add(m)
            case Wheels():
                self.seen = m.at
                self._add(m)
            case Alive():
                pass
            case _:
                raise BadMessage("the body sent something that only the Mac may")

    def _add(self, e: Event) -> None:
        if isinstance(e, Picture) and not e.still:
            for old in self._events:
                if isinstance(old, Picture) and not old.still:
                    self._events.remove(old)
                    break
        self._events.append(e)
        self._news.set()

    def close(self, why: str) -> None:
        if not self.gone:
            self.gone = why
            for writer in self._lines.values():
                writer.transport.abort()
            self._news.set()

    async def __aiter__(self) -> AsyncIterator[Event]:
        while True:
            while self._events:
                yield self._events.popleft()
            if self.gone:
                return
            self._news.clear()
            await self._news.wait()


class Mac:
    def __init__(
        self,
        me: Identity,
        bodies: Mapping[str, Path],  # each one's name, and its certificate
        port: int,
        host: str | None = None,  # every address of this machine
    ) -> None:
        self._context = pinned(True, me, bodies)
        self._names = {fingerprint(path): name for name, path in bodies.items()}
        self._address = host, port
        self._server: asyncio.Server | None = None
        self._halves: dict[tuple[str, str], dict[Channel, asyncio.StreamWriter]] = {}
        self._here: dict[str, Connected] = {}
        self._sessions: dict[tuple[str, str], asyncio.Future[Connected]] = {}
        self._new: asyncio.Queue[Connected] = asyncio.Queue()
        self._pulse: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        host, port = self._address
        self._server = await asyncio.start_server(
            self._answer,
            host,
            port,
            ssl=self._context,
            ssl_handshake_timeout=GREETING,
            ssl_shutdown_timeout=1,
        )
        self._pulse = asyncio.create_task(self._beat())
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._pulse:
            self._pulse.cancel()
        for body in list(self._here.values()):
            body.close("the Mac is stopping")
        if self._server:
            self._server.close()

    @property
    def port(self) -> int:
        assert self._server
        return self._server.sockets[0].getsockname()[1]

    async def next(self) -> Connected:
        """The next body to call. If one that was here calls again, it's a new one, and
        the old one ends."""
        while (body := await self._new.get()).gone:
            pass
        return body

    async def _beat(self) -> None:
        while True:
            await asyncio.sleep(ALIVE)
            for body in self._here.values():
                body.alive()

    async def _answer(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        body: Connected | None = None
        why = "it hung up"
        decoder = Decoder()
        try:
            hello, rest = await asyncio.wait_for(
                self._greeting(reader, decoder), GREETING
            )
            channel = self._check(hello, writer)
            body = await asyncio.wait_for(self._pair(hello, channel, writer), GREETING)
            for m in rest:
                body.hear(m)
            while data := await asyncio.wait_for(reader.read(1 << 16), SILENCE):
                for m in decoder.feed(data):
                    body.hear(m)
        except BadMessage as e:
            why = str(e)
            if body is None:
                writer.write(encode(Refused(why)))
                await asyncio.sleep(0.1)  # let it arrive before the line is cut
        except TimeoutError:
            why = "no answer"
        except OSError as e:
            why = str(e)
        finally:
            writer.transport.abort()
            if body:
                body.close(why)
                if self._here.get(body.name) is body:
                    del self._here[body.name]

    async def _greeting(
        self, reader: asyncio.StreamReader, decoder: Decoder
    ) -> tuple[Hello, list[Message]]:
        while data := await reader.read(1 << 16):
            if found := decoder.feed(data):
                if isinstance(found[0], Hello):
                    return found[0], found[1:]
                break
        raise BadMessage("it didn't say hello")

    def _check(self, hello: Hello, writer: asyncio.StreamWriter) -> Channel:
        tls: Any = writer.get_extra_info("ssl_object")
        name = self._names.get(tls.getpeercert(True))
        if name is None or name != hello.body:
            raise BadMessage(f"that isn't {hello.body}'s certificate")
        try:
            return Channel(hello.channel)
        except ValueError as e:
            raise BadMessage(str(e)) from e

    async def _pair(
        self, hello: Hello, channel: Channel, writer: asyncio.StreamWriter
    ) -> Connected:
        """Wait for the body's other connection. The second one to come joins them."""
        key = hello.body, hello.session
        whole = self._sessions.setdefault(key, asyncio.Future())
        half = self._halves.setdefault(key, {})
        half[channel] = writer
        try:
            if len(half) == len(Channel) and not whole.done():
                body = Connected(hello, half)
                if old := self._here.get(body.name):
                    old.close("it called again")
                self._here[body.name] = body
                whole.set_result(body)
                body.welcome()
                self._new.put_nowait(body)
            return await asyncio.shield(whole)
        finally:
            self._sessions.pop(key, None)
            self._halves.pop(key, None)
