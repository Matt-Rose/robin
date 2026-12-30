"""Does the Mac's own network hold things up? It pings the router all the while, and
keeps when the replies were late. Wi-Fi can stall for seconds with nothing else running,
and without this a slow answer looks like a slow Claude: agent/README.md, "Delay".

    stalls = Stalls(loop.time)
    pinging = asyncio.create_task(stalls.watch())
"""

import asyncio
import re
import subprocess
from collections.abc import Callable, Sequence
from contextlib import suppress

LATE = 0.1  # s. A reply from the router takes a few ms
EVERY = 0.2  # s. As often as anybody may who isn't the Mac's administrator
ROUTER = "route", "-n", "get", "default"


class Stalls:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.replies = 0
        self.found: list[tuple[float, float]] = []  # from when until when

    async def watch(self, router: Sequence[str] = ROUTER, ping: str = "ping") -> None:
        """Until it's cancelled. Without a router or `ping` it finds nothing."""
        with suppress(OSError):
            asked = await asyncio.to_thread(
                subprocess.run, router, capture_output=True, text=True, check=False
            )
            where = re.search(r"gateway: (\S+)", asked.stdout)
            if where is None:
                return
            pinging = await asyncio.create_subprocess_exec(
                *(ping, "-i", str(EVERY), where[1]),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                assert pinging.stdout is not None
                async for line in pinging.stdout:
                    self.hears(line.decode(errors="replace"))
            finally:
                with suppress(ProcessLookupError):
                    pinging.kill()

    def hears(self, line: str) -> None:
        """All the replies that a stall held up come at once at its end. The first of
        them was sent just after it began."""
        took = re.search(r"time=([\d.]+)", line)
        if took is None:
            return
        self.replies += 1
        now, late = self._clock(), float(took[1]) / 1000
        if late < LATE:
            return
        if self.found and now - late <= self.found[-1][1]:
            self.found[-1] = min(self.found[-1][0], now - late), now
        else:
            self.found.append((now - late, now))

    def between(self, start: float, end: float) -> float:
        """How many of those seconds were stalled."""
        each = (min(end, b) - max(start, a) for a, b in self.found)
        return sum(x for x in each if x > 0)

    def __str__(self) -> str:
        if not self.replies:
            return "The network: nobody knows, because the router didn't answer pings."
        if not self.found:
            return f"The network: no stalls, in {self.replies} pings to the router."
        long = [b - a for a, b in self.found]
        return (
            f"The network: {len(long)} stalls between the Mac and its router, "
            f"{max(long):.1f} s at worst and {sum(long):.0f} s together, "
            f"in {self.replies} pings."
        )
