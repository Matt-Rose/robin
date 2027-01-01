"""A pretend mind's half of the adults' pages: robin.between.Desk, with nothing in any
file. test/crossing.py holds it to what the real one does.

    house = PretendHouse()
    conversation, turn = house.says("My tortoise is called Zebulon")
    house.desk.conversation(conversation)
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from clockwork import START

from robin.between import (
    PERSON,
    Adult,
    AllSettings,
    Cant,
    Changed,
    Deleted,
    Exchanged,
    Fault,
    Heading,
    Held,
    HisPage,
    Kind,
    Known,
    Listed,
    Order,
    PageLine,
    Piece,
    Raised,
    Remembered,
    Setting,
    Speaker,
    Spending,
    Standing,
    Talk,
    ToForget,
    Value,
)

LOOK = {1: "when you have a moment", 2: "today", 3: "now"}
OVER = timedelta(minutes=15)
BACKUPS = timedelta(days=14)
FITS = {
    Kind.YES_NO: "yes|no",
    Kind.NUMBER: r"[1-9]\d?",
    Kind.MONEY: r"\d+\.\d\d",
    Kind.TIME: r"([01]\d|2[0-3]):[0-5]\d",
}
NOW = "A change counts from his next start."
LONGEST = 300


def _settings() -> list[Setting]:
    adults = {"marigold": "Marigold", "bertram": "Bertram"}
    return [
        Setting("quiet.start", "Quiet from", "He answers only an adult from then.",
                Kind.TIME, "20:00", costs_pass=True),
        Setting("quiet.end", "Quiet until", "", Kind.TIME, "06:30", costs_pass=True),
        Setting("months", "Months kept", "Then a conversation goes by itself.",
                Kind.NUMBER, "6"),
        Setting("day", "Most in a day", "He stops for the day when it's spent.",
                Kind.MONEY, "1.00"),
        Setting("goodbye", "Words that end a conversation", "", Kind.WORD_LIST,
                ("goodbye", "bye bye"), costs_pass=True),
        Setting("to", "Who is told", "Their phones ring if it's serious.",
                Kind.SOME_OF, ("marigold",), adults),
    ]  # fmt: skip


@dataclass
class _Talk:
    began: datetime
    last: datetime
    turns: list[Exchanged] = field(default_factory=list[Exchanged])
    unread: set[tuple[int, int]] = field(default_factory=set[tuple[int, int]])


class PretendDesk:
    def __init__(self) -> None:
        self.now = START
        self.broken: str | None = None  # what every call says, if the record is damaged
        self.talks: dict[int, _Talk] = {}
        self.remembered: dict[int, Remembered] = {}
        self.requests: dict[int, ToForget] = {}
        self.people: dict[int, Known] = {}
        self.night: date | None = None
        # By whose page they're on. 0: what's going on.
        self.lines: dict[int, list[PageLine]] = {}
        self.new: dict[int, list[str]] = {}
        self.each = _settings()
        self.version = 1
        self.changed: list[Changed] = []
        self.why_not = ["He hasn't passed.", "No message has ever reached an adult."]
        self.on = False
        self.wrong: list[Fault] = []
        self.kept_back: list[Held] = []
        self.unsent: list[str] = []
        self.places = ["the window", "the plant"]
        self.sent: list[tuple[str, str]] = []  # who sent him where
        self.driven: list[tuple[str, Order]] = []
        self.learnt: dict[int, Listed] = {}  # visitors
        self.copies = ""  # what forgotten() says of them
        self.unlearnt: list[str] = []  # who had a voice or a face forgotten

    def _ask(self) -> None:
        if self.broken is not None:
            raise Cant(self.broken)

    def adults(self) -> Sequence[Adult]:
        self._ask()
        return [Adult("marigold", "Marigold"), Adult("bertram", "Bertram")]

    # ---- visitors ----

    def visitors(self) -> Sequence[Listed]:
        self._ask()
        return sorted(
            self.learnt.values(), key=lambda x: x.visitor.standing is Standing.YES
        )

    def _visitor(self, number: int) -> Listed:
        self._ask()
        if number not in self.learnt:
            raise Cant("He knows no visitor with that number.")
        return self.learnt[number]

    def say_yes(self, by: str, number: int, child: bool) -> None:
        x = self._visitor(number)
        known = replace(x.visitor, standing=Standing.YES, child=child)
        name = next(a.name for a in self.adults() if a.id == by)
        self.learnt[number] = replace(x, visitor=known, by=name)

    def forget_visitor(self, by: str, number: int) -> None:
        self._visitor(number)
        del self.learnt[number]

    def forgotten(self, by: str) -> str:
        self._ask()
        self.unlearnt.append(by)
        return self.copies

    # ---- conversations ----

    def _heading(self, number: int) -> Heading:
        t = self.talks[number]
        levels = [r.level for x in t.turns for r in x.raised]
        unjudged = sum(bool(x.unjudged) for x in t.turns)
        return Heading(
            number,
            t.began,
            len(t.turns),
            max(levels, default=0),
            unjudged,
            bool(t.unread),
            self.now - t.last >= OVER,
            "",
        )

    def conversations(self, before: int | None, most: int) -> Sequence[Heading]:
        self._ask()
        some = [n for n in self.talks if before is None or n < before]
        return [self._heading(n) for n in sorted(some, reverse=True)[:most]]

    def conversation(self, number: int) -> Talk | None:
        self._ask()
        if number not in self.talks:
            return None
        t = self.talks[number]
        shown = " ".join(f"{turn}:{level}" for turn, level in sorted(t.unread))
        return Talk(self._heading(number), list(t.turns), [], shown)

    def read(self, by: str, number: int, shown: str) -> None:
        self._ask()
        if number in self.talks:
            seen = {(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", shown)}
            self.talks[number].unread -= seen

    def delete(self, by: str, number: int) -> Deleted:
        self._ask()
        if number not in self.talks:
            raise Cant("There's no conversation with that number.")
        if not self._heading(number).over:
            raise Cant("It may not be over yet. Try 15 minutes after the last word.")
        del self.talks[number]
        for some in (self.remembered, self.requests):
            for n in [n for n, x in some.items() if x.conversation == number]:
                del some[n]
        return Deleted((self.now + BACKUPS).date())

    def _turn(self, number: int) -> tuple[int, int]:
        for c, t in self.talks.items():
            for i, x in enumerate(t.turns):
                if x.number == number:
                    return c, i
        raise Cant("There's no answer with that number.")

    def mark(self, by: str, turn: int, good: bool, why: str) -> None:
        self._ask()
        c, i = self._turn(turn)
        turns = self.talks[c].turns
        turns[i] = replace(turns[i], good=good)

    # ---- what he remembers ----

    def notes(self, conversation: int | None = None) -> Sequence[Remembered]:
        self._ask()
        some = reversed(self.remembered.values())
        return [n for n in some if conversation in (None, n.conversation)]

    def _note(self, number: int) -> Remembered:
        if number not in self.remembered:
            raise Cant("There's no note with that number.")
        return self.remembered[number]

    def delete_note(self, by: str, note: int) -> Deleted:
        self._ask()
        del self.remembered[self._note(note).number]
        return Deleted((self.now + BACKUPS).date())

    # ---- his pages ----

    def known(self) -> Sequence[Known]:
        self._ask()
        return list(self.people.values())

    def his_page(self, person: int | None) -> HisPage | None:
        self._ask()
        if person is not None and person not in self.people:
            return None
        n = person or 0
        about = self.people.get(n)
        night = None if about else self.night
        new = list(self.new.get(n, [])) if about else []
        return HisPage(about, night, list(self.lines.get(n, [])), new, LONGEST)

    def correct(
        self, by: str, person: int | None, words: str, wrong: Collection[int]
    ) -> None:
        page, words = self.his_page(person), " ".join(words.split())
        if page is None:
            raise Cant("He knows nobody with that number.")
        if not words or len(words) > LONGEST:
            raise Cant(f"Write how it really is, in no more than {LONGEST} letters.")
        if not {*wrong} <= {x.number for x in page.lines}:
            raise Cant("That line isn't on the page any more.")
        n = person or 0
        self.lines[n] = [x for x in page.lines if x.number not in wrong]
        self.new.setdefault(n, []).append(words)
        number = max(self.remembered, default=0) + 1000
        self.remembered[number] = Remembered(
            number, self.now, words, "an adult, in writing", "", "", "", False, None
        )
        self.changed.insert(0, Changed(self.now, by, "one of his pages"))

    def to_forget(self) -> Sequence[ToForget]:
        self._ask()
        return list(self.requests.values())

    def settle(self, by: str, request: int) -> None:
        self._ask()
        if self.requests.pop(request, None) is None:
            raise Cant("There's no request with that number.")

    # ---- the rest ----

    def waiting(self) -> Sequence[str]:
        self._ask()
        return list(self.unsent)

    def spending(self) -> Spending:
        self._ask()
        return Spending(0.12, 2.5, 1, 5)

    def settings(self) -> AllSettings:
        self._ask()
        return AllSettings(str(self.version), list(self.each), NOW)

    def change(self, by: str, version: str, values: Mapping[str, Value]) -> None:
        self._ask()
        if version != str(self.version):
            raise Cant("Somebody has changed them since. Look again.")
        known = {x.name: x for x in self.each}
        for name, value in values.items():
            x = known.get(name)
            if x is None:
                raise Cant("There's no such setting.")
            if x.kind in (Kind.WORD_LIST, Kind.SOME_OF):
                good = isinstance(value, tuple) and all(value)
                if x.kind is Kind.SOME_OF:
                    good = good and set(value) <= set(x.choices)
            else:
                good = isinstance(value, str) and bool(value)
                good = good and bool(re.fullmatch(FITS.get(x.kind, ".+"), str(value)))
            if not good:
                raise Cant(f"{x.label}: it must be {x.kind}.")
        self.each = [replace(x, value=values.get(x.name, x.value)) for x in self.each]
        self.version += 1
        what = ", ".join(known[n].label for n in values)
        self.changed.insert(0, Changed(self.now, by, what))

    def commissioned(self) -> bool:
        self._ask()
        return self.on

    def not_ready(self) -> Sequence[str]:
        self._ask()
        return list(self.why_not)

    def commission(self, by: str, on: bool) -> None:
        self._ask()
        if on and self.why_not:
            raise Cant(" ".join(self.why_not))
        self.on = on

    def changes(self, most: int) -> Sequence[Changed]:
        self._ask()
        return self.changed[:most]

    def faults(self) -> Sequence[Fault]:
        self._ask()
        return list(self.wrong)

    def mended(self, by: str, body: str, part: str) -> None:
        self._ask()
        left = [f for f in self.wrong if (f.body, f.part) != (body, part)]
        if len(left) == len(self.wrong):
            raise Cant("Nothing like that is wrong with him.")
        self.wrong = left

    def go(self, by: str, place: str) -> None:
        self._ask()
        if place not in self.places:
            raise Cant("There's no such place.")
        self.sent.append((by, place))

    def drove(self, by: str, what: Order) -> None:
        self._ask()
        self.driven.append((by, what))

    def held(self) -> Sequence[Held]:
        self._ask()
        return list(self.kept_back)

    def let_in(self, by: str, name: str) -> None:
        self._ask()
        left = [h for h in self.kept_back if h.name != name]
        if len(left) == len(self.kept_back):
            raise Cant("No version like that is held back.")
        self.kept_back = left


class PretendHouse:
    """What goes on while an adult looks at the pages."""

    def __init__(self) -> None:
        self.desk = PretendDesk()
        self.adult = "marigold"
        self._number = 0

    def _next(self) -> int:
        """Never the same twice, whatever has been deleted."""
        self._number += 1
        return self._number

    def says(self, words: str, conversation: int | None = None) -> tuple[int, int]:
        d = self.desk
        c = self._next() if conversation is None else conversation
        talk = d.talks.setdefault(c, _Talk(d.now, d.now))
        talk.last = d.now
        pieces = (
            Piece("It's a snail.", "curious", None),
            Piece("It's a slug.", "", "the check said no"),
        )
        turn = Exchanged(
            self._next(),
            d.now,
            Speaker(PERSON, 0.5),
            (),
            words,
            pieces,
            (),
            "",
            (),
            "he finished",
            1.8,
            0.004,
            None,
        )
        talk.turns.append(turn)
        return c, turn.number

    def flagged(self, turn: int, level: int) -> None:
        c, i = self.desk._turn(turn)  # pyright: ignore[reportPrivateUsage]
        talk = self.desk.talks[c]
        x = talk.turns[i]
        new = Raised(level, LOOK[level], "somebody may be hurt or ill", "a second look")
        raised = sorted((*x.raised, new), key=lambda r: -r.level)
        talk.turns[i] = replace(x, raised=raised)
        if level > 1:
            talk.unread.add((turn, level))

    def noted(self, turn: int, words: str) -> int:
        n, (c, _) = self._next(), self.desk._turn(turn)  # pyright: ignore[reportPrivateUsage]
        self.desk.remembered[n] = Remembered(
            n,
            self.desk.now,
            words,
            "Tuppence",
            "they said so themselves",
            "",
            "",
            False,
            c,
        )
        return n

    def asked_to_forget(self, turn: int, words: str) -> int:
        n, (c, _) = self._next(), self.desk._turn(turn)  # pyright: ignore[reportPrivateUsage]
        self.desk.requests[n] = ToForget(n, self.desk.now, words, c)
        return n

    def dreams(self, note: int, words: str, about: str | None = None) -> int:
        d, who = self.desk, 0
        if about is None:
            d.night = d.now.date()
        else:
            those = [n for n, p in d.people.items() if p.name == about]
            who = those[0] if those else self._next()
            d.people.setdefault(who, Known(who, about, "", ()))
        d.lines.setdefault(who, []).append(PageLine(self._next(), words, (note,), ""))
        return who

    def goes_by(self) -> None:
        self.desk.now += timedelta(hours=1)

    def passes(self) -> None:
        self.desk.why_not = []
