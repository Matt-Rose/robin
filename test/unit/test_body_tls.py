"""The real connection, on this machine: who may connect, and what a cut throws away."""

import asyncio
import socket
import ssl
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from body_sim import certificate

from robin.body.attention import Attention
from robin.body.gate import (
    Deadman,
    Dialler,
    Gate,
    Identity,
    Picture,
    TlsPipe,
    fingerprint,
    pinned,
)
from robin.body.mac import Connected, Event, Mac
from robin.body.wire import (
    VERSION,
    Asleep,
    Decoder,
    Eye,
    Eyes,
    Hello,
    Look,
    Move,
    Pose,
    Refused,
    Sleep,
    Sound,
    Stay,
    Woken,
    encode,
)


@pytest.fixture(scope="module")
def keys(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Identity]:
    folder = tmp_path_factory.mktemp("keys")
    names = ("mac", "robin-1", "robin-2", "stranger")
    found = {name: certificate(folder, name) for name in names}
    for name in ("old-mac", "old-robin"):
        found[name] = certificate(folder, name, (2020, 2021))
    return found


class Pi:
    """The gate alone, with every light on and a clock that's real."""

    def __init__(self, port: int, me: Identity, mac: Path, name: str) -> None:
        self.attention = Attention()
        dial = Dialler("127.0.0.1", port, me, mac)
        self.gate = Gate(name, "0", self.attention, lambda signs: True, dial)
        self.obeyed: list[object] = []

    async def go(self, until: Callable[[], object], seconds: float = 5) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.obeyed += self.gate.receive()
            self.attention.tick(True)
            self.gate.flush()
            if until():
                return True
            await asyncio.sleep(0.002)
        return False


async def collect(body: Connected, into: list[Event]) -> None:
    async for e in body:
        into.append(e)


def test_a_conversation_over_the_real_thing(keys: dict[str, Identity]) -> None:
    async def talk() -> None:
        bodies = {n: keys[n].certificate for n in ("robin-1", "robin-2")}
        async with Mac(keys["mac"], bodies, 0, "127.0.0.1") as mac:
            pi = Pi(mac.port, keys["robin-2"], keys["mac"].certificate, "robin-2")
            assert await pi.go(lambda: pi.gate.connected)
            body = await mac.next()
            assert body.name == "robin-2"
            events: list[Event] = []
            listening = asyncio.create_task(collect(body, events))

            pi.attention.name(time.monotonic())
            now = time.monotonic()
            sound = [
                Sound(bytes([i] * 640), now + i / 1000, False, i % 2 > 0, i - 50.0)
                for i in range(100)
            ]
            jpeg = bytes(range(256)) * 12_000  # 3 MB
            pi.gate.tell(Woken(1.5, 1))
            for s in sound:
                pi.gate.offer(s)
            await pi.go(lambda: False, 0.01)
            still = Picture(jpeg, time.monotonic(), Eye.LEFT, True)
            pi.gate.offer(still)
            assert await pi.go(lambda: any(isinstance(e, Picture) for e in events))
            assert events[0] == Woken(1.5, 1)
            heard = [e for e in events if isinstance(e, Sound)]
            assert [(h.data, h.speech, h.direction) for h in heard] == [
                (s.data, s.speech, s.direction) for s in sound
            ]
            [p] = [e for e in events if isinstance(e, Picture)]
            assert p.jpeg == jpeg and p.still and p.eye is Eye.LEFT
            assert abs(p.taken - still.taken) < 1e-5

            pose = Pose(0, (0, 0, 1), ("limp", "limp", "limp"), False, False)
            pi.gate.tell(pose)
            assert await pi.go(lambda: pose in events)
            wishes = [Stay(5), Eyes(None), Look(), Move((1, 2, 3), (9, 9, 9)), Sleep()]
            for m in wishes:
                body.say(m)
            assert await pi.go(lambda: len(pi.obeyed) == len(wishes))
            assert pi.obeyed == wishes
            # Both ends say something often enough to keep the line up.
            assert not await pi.go(lambda: not pi.gate.connected, 2)
            pi.gate.tell(Asleep("bye"))
            await pi.go(lambda: Asleep("bye") in events)
            pi.gate.hang_up("test")
            await asyncio.wait_for(listening, 1)
            assert body.gone
            # and it calls again by itself
            assert await pi.go(lambda: pi.gate.connected)

    asyncio.run(talk())


def attempt(keys: dict[str, Identity], pi: str, name: str, mac: str) -> str:
    """Why the Pi couldn't connect. The Mac knows robin-1, robin-2 and old-robin, and
    the Pi expects `mac`, or the old one when that's who answers."""

    async def call() -> str:
        known = {n: keys[n].certificate for n in ("robin-1", "robin-2", "old-robin")}
        expected = keys["old-mac" if mac == "old-mac" else "mac"].certificate
        async with Mac(keys[mac], known, 0, "127.0.0.1") as it:
            it_is = Pi(it.port, keys[pi], expected, name)
            done = await it_is.go(lambda: it_is.gate.connected or it_is.gate.trouble)
            assert done
            return "" if it_is.gate.connected else it_is.gate.trouble

    return asyncio.run(call())


def test_only_the_right_two_can_talk(keys: dict[str, Identity]) -> None:
    assert attempt(keys, "robin-1", "robin-1", "mac") == ""
    # Python's server hangs up without saying why. old-robin differs from robin-1 only
    # in its dates.
    assert attempt(keys, "stranger", "stranger", "mac") == "the Mac hung up"
    assert attempt(keys, "old-robin", "old-robin", "mac") == "the Mac hung up"
    assert "verify failed" in attempt(keys, "robin-1", "robin-1", "stranger")
    assert "expired" in attempt(keys, "robin-1", "robin-1", "old-mac").lower()
    named = attempt(keys, "robin-2", "robin-1", "mac")
    assert named == "refused: that isn't robin-1's certificate"


def raw(keys: dict[str, Identity], me: str | None, data: bytes) -> bytes:
    """Connect to the Mac without this project's code, and say `data`."""
    answers: list[bytes] = []

    def client(port: int) -> None:
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        c.check_hostname = False
        c.load_verify_locations(keys["mac"].certificate)
        if me:
            c.load_cert_chain(keys[me].certificate, keys[me].key)
        try:
            with socket.create_connection(("127.0.0.1", port), 3) as s:
                with c.wrap_socket(s) as t:
                    t.sendall(data)
                    while found := t.recv(4096):
                        answers.append(found)
        except OSError as e:
            answers.append(repr(e).encode())

    async def serve() -> None:
        known = {"robin-1": keys["robin-1"].certificate}
        async with Mac(keys["mac"], known, 0, "127.0.0.1") as mac:
            await asyncio.wait_for(asyncio.to_thread(client, mac.port), 8)

    asyncio.run(serve())
    return b"".join(answers)


def test_another_version_is_told_why_but_only_with_a_certificate(
    keys: dict[str, Identity],
) -> None:
    hello = bytearray(encode(Hello("robin-1", "talk", "x", "0")))
    hello[1] = VERSION + 1
    answer = raw(keys, "robin-1", bytes(hello))
    [refused] = Decoder().feed(answer[: answer.index(b"}") + 1])
    assert isinstance(refused, Refused) and f"version {VERSION + 1}" in refused.why
    for nobody in (None, "stranger"):
        assert b"version" not in raw(keys, nobody, bytes(hello))


# ---- what hasn't left is thrown away ----


class Deaf:
    """A Mac that shakes hands and then reads nothing until told to."""

    def __init__(self, keys: dict[str, Identity]) -> None:
        self._context = pinned(True, keys["mac"], {"r": keys["robin-1"].certificate})
        self._listening = socket.create_server(("127.0.0.1", 0))
        self._listening.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 14)
        self.port: int = self._listening.getsockname()[1]
        self._listen = threading.Event()
        self.received = 0
        self.ended = ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        plain, _ = self._listening.accept()
        plain.settimeout(10)
        try:
            with self._context.wrap_socket(plain, server_side=True) as s:
                self._listen.wait(10)
                while data := s.recv(1 << 16):
                    self.received += len(data)
                self.ended = "in full"
        except OSError as e:
            self.ended = type(e).__name__

    def listen(self) -> None:
        self._listen.set()
        self._thread.join(10)
        self._listening.close()


FILL = """
import sys, time
from pathlib import Path
from robin.body.gate import Identity, TlsPipe, fingerprint, pinned

def fill(port, certificate, key, mac):
    me, mac = Identity(Path(certificate), Path(key)), Path(mac)
    context = pinned(False, me, {"mac": mac})
    pipe = TlsPipe(("127.0.0.1", int(port)), context, fingerprint(mac))
    while not pipe.ready:
        pipe.receive()
        assert not pipe.closed, pipe.closed
        time.sleep(0.002)
    total = 0
    while pipe.sent - pipe.gone < 50_000:  # until the Mac's side is full
        pipe.send(bytes(10_000))
        total += 10_000
        time.sleep(0.002)
    return pipe, total
"""


def arguments(keys: dict[str, Identity], port: int) -> list[str]:
    me = keys["robin-1"]
    return [str(x) for x in (port, me.certificate, me.key, keys["mac"].certificate)]


def test_a_cut_throws_away_what_had_not_left(keys: dict[str, Identity]) -> None:
    mac = Deaf(keys)
    space: dict[str, Callable[..., tuple[TlsPipe, int]]] = {}
    exec(FILL, space)
    pipe, total = space["fill"](*arguments(keys, mac.port))
    pipe.cut()
    mac.listen()
    assert 0 < mac.received < total - 20_000
    assert mac.ended == "ConnectionResetError"


def test_so_does_a_crash(keys: dict[str, Identity]) -> None:
    """Killed outright, with no chance to tidy up."""
    mac = Deaf(keys)
    script = FILL + "pipe, total = fill(*sys.argv[1:])\nprint(total, flush=True)\n"
    script += "time.sleep(30)\n"
    child = subprocess.Popen(
        [sys.executable, "-c", script, *arguments(keys, mac.port)],
        stdout=subprocess.PIPE,
    )
    assert child.stdout
    total = int(child.stdout.readline())
    child.kill()
    child.wait()
    mac.listen()
    assert 0 < mac.received < total - 20_000


def test_so_does_the_deadman_if_the_loop_hangs(keys: dict[str, Identity]) -> None:
    async def hang() -> None:
        known = {"robin-1": keys["robin-1"].certificate}
        async with Mac(keys["mac"], known, 0, "127.0.0.1") as mac:
            pi = Pi(mac.port, keys["robin-1"], keys["mac"].certificate, "robin-1")
            deadman = Deadman(pi.gate)
            deadman.start()
            assert await pi.go(lambda: pi.gate.connected)
            pi.attention.name(time.monotonic())
            await pi.go(lambda: False, 0.05)
            # Hang the Mac as well, so that what's sent stays on its way.
            pi.gate.offer(Picture(bytes(10**7), time.monotonic(), Eye.LEFT, True))
            for _ in range(200):
                pi.gate.flush()
                if pi.gate.holding and _ > 100:
                    break
            assert pi.gate.holding
            time.sleep(0.19)
            pi.gate.receive()
            assert not pi.gate.connected
            assert pi.gate.trouble == "cut"
            deadman.stop()

    asyncio.run(hang())


def test_the_deadman_can_cut_while_the_loop_is_in_the_middle_of_a_send(
    keys: dict[str, Identity],
) -> None:
    mac = Deaf(keys)
    space: dict[str, Callable[..., tuple[TlsPipe, int]]] = {}
    exec(FILL, space)
    pipe, total = space["fill"](*arguments(keys, mac.port))
    # What a send that hasn't returned does to the buffer it was given.
    unsent = pipe._unsent  # pyright: ignore[reportPrivateUsage]
    unsent += b"more"
    with memoryview(unsent):
        pipe.cut()
    assert pipe.closed
    mac.listen()
    assert mac.received < total - 20_000


def test_the_certificate_itself_is_checked_not_only_who_signed_it(
    keys: dict[str, Identity],
) -> None:
    mac = Deaf(keys)
    context = pinned(False, keys["robin-1"], {"mac": keys["mac"].certificate})
    wrong = fingerprint(keys["stranger"].certificate)
    pipe = TlsPipe(("127.0.0.1", mac.port), context, wrong)
    end = time.monotonic() + 3
    while not pipe.closed and time.monotonic() < end:
        pipe.receive()
        time.sleep(0.002)
    assert pipe.closed == "that isn't our Mac"
    assert not pipe.ready
    mac.listen()
