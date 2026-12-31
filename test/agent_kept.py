"""The real Claude, for a trial that costs money: all that's asked of it is kept, and it
never costs more than so much.

    claude = Kept(Anthropic(key), folder, limit=0.30)
    claude.spent, claude.full

**Each call is counted before it's made,** at the most that it can cost, whatever it's
for. That one that only has his instructions read too, though he says nothing of it.
"""

import asyncio
import hashlib
import json
from collections.abc import AsyncGenerator, Generator
from contextlib import aclosing, contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from robin.agent.aside import at_most
from robin.agent.claude import Claude, End, Request, Unreachable
from robin.agent.models import Usage, cost
from robin.agent.sight import LARGEST
from robin.between import Trouble


def _at_most(r: Request) -> float:
    """A picture is written as letters, but isn't counted by them."""
    messages: list[Any] = []
    pictures = 0
    for m in r.messages:
        said = m["content"]
        if not isinstance(said, str):
            pictures += sum(b["type"] == "image" for b in said)
            said = [b for b in said if b["type"] != "image"]
        messages.append({**m, "content": said})
    tokens = LARGEST * pictures
    return at_most(replace(r, messages=messages)) + tokens * r.model.price.stored / 1e6


class Kept:
    """A Claude, with all that's asked and answered written to a file, and a limit on
    what the whole of it costs, however many runs it's from."""

    def __init__(self, claude: Claude, folder: Path, limit: float) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._claude, self._folder, self._limit = claude, folder, limit
        self._file = folder / "calls.jsonl"
        old = self._file.read_text().splitlines() if self._file.exists() else []
        self.spent = sum(json.loads(x)["dollars"] for x in old)
        self.calls: list[dict[str, Any]] = []  # of this run
        self.full = False  # has it said no to anything?
        self._held = 0.0

    @contextmanager
    def _call(self, kind: str, r: Request) -> Generator[dict[str, Any]]:
        most = _at_most(r)
        if self.spent + self._held + most > self._limit:
            self.full = True
            left = f"${self.spent:.2f} of ${self._limit:.2f} is spent"
            print(f"No more is asked: {left}.", flush=True)
            raise Unreachable(Trouble.CREDIT, billed=False)
        clock = asyncio.get_running_loop().time
        system = hashlib.sha256(r.system.encode()).hexdigest()[:16]
        (self._folder / f"system-{system}.txt").write_text(r.system)
        one: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "kind": kind}
        one |= {"begun": clock(), "model": r.model.name, "system": system}
        one |= {"messages": r.messages, "words": "", "dollars": most}  # till it's known
        self._held += most
        try:
            yield one
        except Exception as e:
            one["failed"] = repr(e)
            raise
        finally:
            one["took"] = clock() - one["begun"]
            self._held -= most
            self.spent += one["dollars"]
            self.calls.append(one)
            with self._file.open("a") as f:
                f.write(json.dumps(one, default=str) + "\n")

    def _ends(self, one: dict[str, Any], r: Request, end: End) -> None:
        one |= {"why": end.why, "content": end.content, "usage": asdict(end.usage)}
        one["dollars"] = cost(r.model, end.usage)

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        with self._call("him", r) as one:
            async with aclosing(self._claude.stream(r)) as pieces:
                async for x in pieces:
                    if isinstance(x, End):
                        self._ends(one, r, x)
                    else:
                        now = asyncio.get_running_loop().time()
                        one.setdefault("first", now - one["begun"])
                        one["words"] += x
                    yield x

    async def ask(self, r: Request) -> tuple[str, End]:
        with self._call("ask", r) as one:
            text, end = await self._claude.ask(r)
            one["words"] = text
            self._ends(one, r, end)
            return text, end

    async def warm(self, r: Request) -> Usage:
        with self._call("warm", r) as one:
            usage = await self._claude.warm(r)
            one |= {"usage": asdict(usage), "dollars": cost(r.model, usage)}
            return usage
