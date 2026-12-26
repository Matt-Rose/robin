"""What the Mac remembers about the bodies' updates, for the agent. Never on the Pi.

    versions = Versions(Path("versions.json"))
    async for event in body:
        if isinstance(event, Update):
            body.say(versions.hear(body.name, event))
    # and every minute or so, whether or not a body is there:
    for said in versions.look():                # something that the owner should know
        ...

An update is written down before it begins. If that body isn't back in time, comes back
on a fresh card, or says that it failed, those versions aren't installed again: a later
one is. If it was only slow, they're let in again.
"""

import json
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from robin.body.update import PROGRAM, REPAIR
from robin.body.wire import Held, Stage, Update, Updates

BACK = 1800.0  # s to come back in. Installing may take 20 minutes, and saving it 8
WAITED = 7 * 86400.0  # s. One that has waited so long goes in as soon as he's asleep
LOOKED = 7 * 86400.0  # s without having looked for any


class Versions:
    def __init__(self, file: Path, clock: Callable[[], float] = time.time) -> None:
        self._file, self._clock = file, clock
        # Each version that's held, and the bodies that it failed on.
        self._held: dict[tuple[str, str], set[str]] = {}
        # By body. begun: what it was about to install. failed: which failure was dealt
        # with. ready: since when one waits. looked: when it last looked for any.
        self._begun: dict[str, dict[str, Any]] = {}
        self._failed: dict[str, str] = {}
        self._ready: dict[str, float] = {}
        self._looked: dict[str, float] = {}
        self._why: dict[str, str] = {}  # what last kept it from looking
        self._warned: set[str] = set()
        self._news: list[str] = []
        if file.exists():
            x = json.loads(file.read_text())
            self._held = {(n, v): set(bodies) for n, v, bodies in x["held"]}
            self._begun, self._ready = x["begun"], x["ready"]
            self._failed, self._looked = x["failed"], x["looked"]

    @property
    def held(self) -> list[Held]:
        return [Held(*x) for x in sorted(self._held)]

    def lift(self, name: str) -> None:
        """The owner says that it may go in after all."""
        self._held = {x: b for x, b in self._held.items() if x[0] != name}
        self._save()

    def hear(self, body: str, u: Update) -> Updates:
        """The answer to send, always."""
        now = self._clock()
        self._looked.setdefault(body, now)
        id = u.id.removeprefix(REPAIR)
        if b := self._begun.get(body):
            if u.card and u.card != b["card"]:
                del self._begun[body]
                self._hold(body, b["packages"], "came back on a fresh card")
            elif u.last == b["id"]:
                self._ready.pop(body, None)
                self._forgive(body)
            elif u.id == b["id"] and u.stage in (Stage.READY, Stage.WAITING):
                self._forgive(body)  # he says that it didn't begin
            elif id != b["id"] and u.card:
                # A card remembers what it began. One that was written again from the
                # same image has the same number, but remembers nothing.
                del self._begun[body]
                if b["applied"] and not b["late"] and u.stage is not Stage.TROUBLE:
                    self._hold(body, b["packages"], "came back without the update")
        if u.stage is Stage.TROUBLE and id and self._failed.get(body) != id:
            self._failed[body] = id
            self._begun.pop(body, None)
            packages = [asdict(p) for p in u.packages]
            self._hold(body, packages, f"couldn't be updated ({u.why})")
        if u.looked >= 0:
            self._looked[body] = max(self._looked[body], now - u.looked)
        if now - self._looked[body] < LOOKED:
            self._warned.discard(body)
        if u.stage is Stage.WAITING and u.why:
            self._why[body] = u.why
        if u.stage is Stage.FINE:
            self._ready.pop(body, None)
        elif u.stage is Stage.READY:
            self._ready.setdefault(body, now)
        noted = ""
        if u.stage in (Stage.STARTING, Stage.APPLYING) and id:
            # He may have fetched it before it failed on another body.
            bad = any((p.name, p.new) in self._held for p in u.packages)
            if not bad or u.stage is Stage.APPLYING:
                self._begin(body, id, u, now)
                noted = u.id
        self._save()  # before the answer: he begins as soon as he has it
        waited = now - self._ready.get(body, now) >= WAITED
        return Updates(tuple(self.held), waited, noted)

    def look(self) -> list[str]:
        now = self._clock()
        for body, b in self._begun.items():
            if now - b["at"] >= BACK and not b["late"]:
                b["late"] = True
                self._hold(body, b["packages"], "hasn't come back after an update")
        for body, at in self._looked.items():
            if now - at >= LOOKED and body not in self._warned:
                self._warned.add(body)
                why = f". It said: {self._why[body]}" if body in self._why else ""
                self._news.append(f"{body} hasn't looked for updates for 7 days{why}")
        news, self._news = self._news, []
        if news:
            self._save()
        return news

    def _begin(self, body: str, id: str, u: Update, now: float) -> None:
        if body not in self._begun or self._begun[body]["id"] != id:
            packages = [asdict(p) for p in u.packages]
            b = {"id": id, "card": u.card, "packages": packages}
            self._begun[body] = {**b, "applied": False, "late": False}
        self._begun[body]["at"] = now
        if u.stage is Stage.APPLYING:
            self._begun[body]["applied"] = True
        if self._failed.get(body) == id:
            del self._failed[body]  # another try, which may fail again

    def _hold(self, body: str, packages: list[dict[str, str]], why: str) -> None:
        """His own program never is: it only comes when somebody sends it."""
        self._ready.pop(body, None)
        them = [(p["name"], p["new"]) for p in packages if p["name"] != PROGRAM]
        for x in them:
            self._held.setdefault(x, set()).add(body)
        names = ", ".join(f"{p['name']} {p['new']}" for p in packages)
        held = ". That's held back" if them else ""
        self._news.append(f"{body} {why}: {names}{held}")

    def _forgive(self, body: str) -> None:
        """What it began isn't to blame, or not any more. Another body may still have
        something against it."""
        b = self._begun.pop(body)
        if not b["late"]:
            return
        free: list[str] = []
        for p in b["packages"]:
            x = (p["name"], p["new"])
            if x in self._held:
                self._held[x].discard(body)
                if not self._held[x]:
                    del self._held[x]
                    free.append(" ".join(x))
        again = f". Let in again: {', '.join(free)}" if free else ""
        self._news.append(f"{body} is back after all{again}")

    def _save(self) -> None:
        x = {
            "held": [[*x, sorted(bodies)] for x, bodies in sorted(self._held.items())],
            "begun": self._begun,
            "failed": self._failed,
            "ready": self._ready,
            "looked": self._looked,
        }
        part = self._file.with_suffix(".part")
        part.write_text(json.dumps(x, indent=1))
        part.replace(self._file)
