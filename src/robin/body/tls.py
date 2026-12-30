"""The encrypted connection between the Pi and the Mac. Design: body/README.md, "The
connection".

Nothing else in the Pi's program may open one, and only start.py may ask for one, to
give it to the gate. What goes through is the gate's to decide. The Mac's end uses
`pinned` and `fingerprint` too.
"""

import fcntl
import select
import socket
import ssl
import struct
import sys
import termios
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from robin.body.gate import STUCK, Pipe
from robin.body.wire import Channel

_TRIP = 68  # where tcpi_rtt is in Linux's struct tcp_info, in us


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
