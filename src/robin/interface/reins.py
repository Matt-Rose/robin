"""The three things that an adult may ask of his wheels from the page: stop, allow and
clear. They go straight to his program, over a socket in a folder that only the owner's
account can open, so that a stop waits for no record, no mind and no Claude.

His program says how he stands, in a line of JSON, as soon as somebody connects. Then it
takes one order at most, and says whether it was done. It takes nothing else. Whoever is
on the page has been checked there.
"""

import asyncio
import json
import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from robin.between import Going, Order, Why
from robin.interface.legs import HisLegs

NAME = "wheels"
MOST = 1000  # bytes in a line
WAITS = 1.0  # s that the page waits for him


class Silent(Exception):
    """His program doesn't answer. So nobody knows if he has stopped."""


@dataclass(frozen=True)
class Now:
    """How he stands, for the page."""

    here: bool  # is a body connected?
    allowed: bool
    going: bool
    stop: int  # for Clear. 0: he isn't stopped
    needs: str  # what has to happen before that works
    last: str  # how the last trip ended, in Why's words. "": he arrived, or none has


class Reins:
    """At his program's end."""

    def __init__(self, legs: HisLegs) -> None:
        self._legs = legs
        self._last = ""
        legs.tells(self.went)

    def went(self, going: Going) -> None:
        self._last = going.why.value if going.why else ""

    def now(self) -> Now:
        w = self._legs.told
        return Now(
            w is not None,
            w is not None and self._legs.cant() is not Why.NOT_ALLOWED,
            self._legs.going,
            self._legs.stop_number,
            w.needs if w else "",
            self._last,
        )

    def obey(self, line: bytes) -> bool:
        """Was it done? ValueError, if it's anything else than one of the three."""
        match json.loads(line):
            case {"order": Order.STOP}:
                self._legs.stopped(Why.PAGE)
                return self._legs.told is not None
            case {"order": Order.ALLOW}:
                return self._legs.allow(True)
            case {"order": Order.FORBID}:
                return self._legs.allow(False)
            case {"order": Order.CLEAR, "stop": int(stop)}:
                return self._legs.clear(stop)
            case _:
                raise ValueError("that isn't an order")

    async def _serve(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            w.write(json.dumps(asdict(self.now())).encode() + b"\n")
            async with asyncio.timeout(WAITS):
                line = await r.readline()
            if line:
                w.write(json.dumps({"done": self.obey(line)}).encode() + b"\n")
                await w.drain()
        except OSError, ValueError, TimeoutError:
            pass  # whoever asked hears nothing, and says so
        finally:
            w.close()

    @asynccontextmanager
    async def listening(self, folder: Path) -> AsyncGenerator[None]:
        path = _path(folder)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.parent.chmod(0o700)
        path.unlink(missing_ok=True)  # from before a crash
        server = await asyncio.start_unix_server(self._serve, path, limit=MOST)
        try:
            yield
        finally:
            server.close()
            path.unlink(missing_ok=True)


def _path(folder: Path) -> Path:
    return folder / "run" / NAME


def ask(folder: Path, order: Order | None = None, stop: int = 0) -> tuple[Now, bool]:
    """From the page: how he stood just before, and whether it was done. Silent, if
    he doesn't say so within 1 s."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(WAITS)
            s.connect(str(_path(folder)))
            with s.makefile("rb") as lines:
                now = Now(**_line(lines.readline()))
                if order is None:
                    return now, True
                s.sendall(json.dumps({"order": order, "stop": stop}).encode() + b"\n")
                return now, _line(lines.readline())["done"] is True
    except OSError, ValueError, KeyError, TypeError:
        raise Silent("he doesn't answer") from None


def _line(line: bytes) -> dict[str, Any]:
    if not line:
        raise ValueError
    return json.loads(line)
