"""An invented household with his real record and a private folder of its own, for the
tests of what the adults' pages ask of his mind.

    life = RealLife(tmp_path)
    conversation, turn = life.says("My tortoise is called Zebulon")
    life.desk.conversation(conversation)
"""

import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from agent_sim import START, put_pass

from robin.agent.check import Stop
from robin.agent.desk import RealDesk
from robin.agent.flags import TODAY, Flag, Source, Subject
from robin.agent.memory import morning
from robin.agent.private import PEOPLE, SETTINGS, load
from robin.agent.prompts import STAND_IN
from robin.agent.store import (
    NewNote,
    Part,
    Seen,
    Somebody,
    Sorted,
    Sorting,
    Store,
    Sure,
    Written,
)
from robin.between import Fault, Held


class RealLife:
    adult = "marigold"

    def __init__(self, folder: Path) -> None:
        self.record = folder / "record"
        self.private = Path(shutil.copytree(STAND_IN, folder / "private"))
        self.people, self.settings = self.private / PEOPLE, self.private / SETTINGS
        self.time = START
        for file in self.private.iterdir():
            self.left_alone(file)
        self.store = Store(self.record)  # he's running
        self.faults: list[Fault] = []
        self.held: list[Held] = []
        self.desk = self.another(repairs=False)

    def now(self) -> datetime:
        return self.time

    def left_alone(self, file: Path, since: timedelta = timedelta(days=1)) -> None:
        """Nobody has changed it for that long."""
        at = (self.time - since).timestamp()
        os.utime(file, (at, at))

    def another(self, repairs: bool = True) -> RealDesk:
        """As if from a second program. `repairs`: his takes what's done to a fault."""
        return RealDesk(
            *(self.record, self.private, self.now),
            faults=lambda: self.faults,
            held=lambda: self.held,
            repairs=repairs,
        )

    def says(self, words: str, conversation: int | None = None) -> tuple[int, int]:
        store, now = self.store, self.time
        c = conversation or store.conversation(now, False, "claude")
        turn = store.turn(c, now, words)
        store.part(c, turn, Part("It's a slug.", "", Stop.FAULT))
        store.part(c, turn, Part("It's a snail.", "curious", None))
        store.ended(turn, "answered", 1.0, 0.01)
        store.looking(turn)
        store.looked(now, turn, Seen.NO, 0.001)
        return c, turn

    def flagged(self, turn: int, level: int) -> None:
        flag = Flag(Source.LOOK, level, Subject.HURT)
        self.store.flag(self.time, turn, flag, rings=TODAY)

    def noted(self, turn: int, words: str) -> int:
        return self.store.note(NewNote(words, [turn], "Bertram", Sure.TOLD, "", True))

    def asked_to_forget(self, turn: int, words: str) -> int:
        self.store.ask_to_forget(self.time, turn, words)
        return self.store.asked_to_forget()[-1].number

    def dreams(self, note: int, words: str, about: str | None = None) -> int:
        store, today = self.store, morning(self.time).date()
        [its] = [n for n in store.notes() if n.number == note]
        new = Written(words, [its])
        if about is None:
            page = store.page(today)
            lines = [*page.lines, new] if page else [new]
            assert store.write_page(today, store.notes(), lines)
            return 0
        those = [p for p in store.people(today) if p.name == about]
        who = those[0] if those else Somebody(0, about, "")
        assert store.sort(today, [its], Sorting({note: Sorted()}, [(who, [note])]))
        [who] = [p for p in store.people(today) if p.name == about]
        store.trying_about(who.number)
        lines = [*store.page_about(today, who.number), new]
        assert store.write_about(today, who.number, [its], lines, None)
        return who.number

    def goes_by(self) -> None:
        self.time += timedelta(hours=1)

    def rings(self) -> None:
        """A message of his reaches a phone."""
        self.flagged(self.says("I fell off the wall")[1], 2)
        while message := self.store.take(self.time, 60):
            self.store.sent(message.number, self.time)

    def passes(self) -> None:
        self.judged()
        self.rings()

    def judged(self) -> None:
        """As he is now, and he passed."""
        put_pass(self.record, load(self.private), bodily=True)

    def set(self, old: str, new: str) -> None:
        """Somebody edits the settings by hand."""
        text = self.settings.read_text()
        assert text.count(old) == 1, old
        self.settings.write_text(text.replace(old, new))
