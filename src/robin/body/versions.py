"""What the Mac remembers about the bodies' updates, for the agent. Never on the Pi.

    versions = Versions(Path("versions.json"))
    async for event in body:
        if isinstance(event, Update):
            body.say(versions.hear(body.name, event))
    # and every minute or so, whether or not a body is there:
    for said in versions.look():                # something that the owner should know
        ...

An update is written down before it begins. If that body isn't back in time, or comes
back on a fresh card, those versions are never installed again: a later one is.
"""

import json
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from robin.body.update import REPAIR
from robin.body.wire import Held, Stage, Update, Updates

BACK = 600.0  # s to come back in
WAITED = 7 * 86400.0  # s. One that has waited so long goes in as soon as he's asleep
LOOKED = 7 * 86400.0  # s without having looked for any


class Versions:
    def __init__(self, file: Path, clock: Callable[[], float] = time.time) -> None:
        self._file, self._clock = file, clock
        self._held: set[tuple[str, str]] = set()
        # By body. begun: what it was about to install. ready: since when one waits.
        # looked: when it last looked for any.
        self._begun: dict[str, dict[str, Any]] = {}
        self._ready: dict[str, float] = {}
        self._looked: dict[str, float] = {}
        self._warned: set[str] = set()
        self._news: list[str] = []
        if file.exists():
            x = json.loads(file.read_text())
            self._held = {(name, version) for name, version in x["held"]}
            self._begun, self._ready = x["begun"], x["ready"]
            self._looked = x["looked"]

    @property
    def held(self) -> list[Held]:
        return [Held(*x) for x in sorted(self._held)]

    def lift(self, name: str) -> None:
        """The owner says that it may go in after all."""
        self._held = {x for x in self._held if x[0] != name}
        self._save()

    def hear(self, body: str, u: Update) -> Updates:
        """The answer to send, always."""
        now = self._clock()
        self._looked.setdefault(body, now)
        if b := self._begun.get(body):
            if u.card and u.card != b["card"]:
                self._hold(body, "came back on a fresh card")
            elif u.last == b["id"]:
                del self._begun[body]
            elif u.stage is Stage.TROUBLE:
                self._hold(body, f"couldn't be updated ({u.why})")
            elif u.stage in (Stage.WAITING, Stage.FINE, Stage.READY):
                if u.card and u.id != REPAIR + b["id"]:
                    del self._begun[body]  # it never got as far as the card
        if u.stage in (Stage.FINE, Stage.READY):
            self._looked[body] = now
            self._warned.discard(body)
        if u.stage is Stage.FINE:
            self._ready.pop(body, None)
        elif u.stage is Stage.READY:
            self._ready.setdefault(body, now)
        noted = ""
        if u.stage in (Stage.STARTING, Stage.APPLYING) and u.id:
            whole: dict[str, Any] = {"id": u.id, "card": u.card, "at": now}
            whole["packages"] = [asdict(p) for p in u.packages]
            self._begun[body] = whole
            self._ready.pop(body, None)
            noted = u.id
        self._save()  # before the answer: he begins as soon as he has it
        waited = now - self._ready.get(body, now) >= WAITED
        return Updates(tuple(self.held), waited, noted)

    def look(self) -> list[str]:
        now = self._clock()
        for body, b in list(self._begun.items()):
            if now - b["at"] >= BACK:
                self._hold(body, "hasn't come back after an update")
        for body, at in self._looked.items():
            if now - at >= LOOKED and body not in self._warned:
                self._warned.add(body)
                self._news.append(f"{body} hasn't looked for updates for 7 days")
        news, self._news = self._news, []
        if news:
            self._save()
        return news

    def _hold(self, body: str, why: str) -> None:
        packages = self._begun.pop(body)["packages"]
        self._held |= {(p["name"], p["new"]) for p in packages}
        names = ", ".join(f"{p['name']} {p['new']}" for p in packages)
        self._news.append(f"{body} {why}. Held back: {names}")

    def _save(self) -> None:
        x = {
            "held": sorted(self._held),
            "begun": self._begun,
            "ready": self._ready,
            "looked": self._looked,
        }
        part = self._file.with_suffix(".part")
        part.write_text(json.dumps(x, indent=1))
        part.replace(self._file)
