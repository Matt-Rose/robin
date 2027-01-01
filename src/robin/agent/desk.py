"""His half of the adults' pages: robin.between.Desk, from the record and the private
folder. The pages are a program apart from him, so he may be writing to the same record.

    desk = RealDesk(record, private, now)

**Everything goes through `_record`.** It opens the record for one call and closes it,
so a backup that's put back, or a record that he has brought up to date, is noticed at
the next one. It makes no record and upgrades none, and waits for the others for 5 s at
most. Each call sees one moment, or changes all that it should. Whatever's wrong is a
Cant, with a text of its own: what SQLite or a file says could have somebody's words in
it.

Design: agent/README.md, "What the pages ask of his mind".
"""

import os
import re
import sqlite3
import time
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path

from robin.agent.elsewhere import NOT_OUT, purge, still_aside
from robin.agent.flags import TODAY, WHEN, Flag, Source, Subject
from robin.agent.forget import SAID_STAYS, untaken_now
from robin.agent.guests import standing, too_late
from robin.agent.may_have import Matters, Seen
from robin.agent.memory import LONGEST, morning
from robin.agent.nightly import STILL, last_backup_goes
from robin.agent.passes import why_not
from robin.agent.private import (
    PEOPLE,
    SETTINGS,
    Home,
    Refused,
    load,
    load_caps,
    load_people,
)
from robin.agent.program import PACKAGE, STARTED, on_disk
from robin.agent.prompts import Prompts, load_prompts
from robin.agent.put_right import Wrong, correct
from robin.agent.read import confided
from robin.agent.settings import (
    APPLIES,
    CHANGED,
    Edited,
    NoRecord,
    SettingsFile,
    changed,
    each,
    may_start,
    mistakes,
    switched,
)
from robin.agent.store import (
    Conversation,
    Damaged,
    Note,
    OtherVersion,
    Part,
    Somebody,
    Store,
    Sure,
    Turn,
    Written,
)
from robin.between import (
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
    Known,
    Listed,
    Order,
    PageLine,
    Piece,
    Raised,
    Remembered,
    Spending,
    Standing,
    Talk,
    ToForget,
    Value,
    Visitor,
)
from robin.shared.config import Copies

PATIENCE = 5.0  # s for a lock, in all that one call does
# Somebody who isn't an adult any more is out once people.toml has been left alone for
# this long. Until then it may only be half written.
SURELY = timedelta(minutes=10)
OFTEN = 9  # that he's turned off again, if somebody edits the file just then
KEPT = "settings-before"  # beside the record: each settings.toml that was changed
HOW = {Sure.TOLD: "they said so themselves", Sure.GUESSED: "a guess"}
UPDATED = "His program has been updated. Start the pages again."
NO_VISITOR = "He knows no visitor with that number any more."
_MOST = 2**63 - 1  # that SQLite can count to
_BUSY = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
_SHUT = {
    sqlite3.SQLITE_CANTOPEN,
    sqlite3.SQLITE_READONLY,
    sqlite3.SQLITE_PERM,
    sqlite3.SQLITE_AUTH,
}


def _why(e: Exception) -> str:
    """For an adult. Never what the exception itself says."""
    match e:
        case OtherVersion(older=True):
            return (
                "His record is from an older version of his program. Start him once, "
                "and it's brought up to date."
            )
        case OtherVersion():
            return (
                "His record is from a newer version of his program than these pages. "
                "Start the pages again."
            )
        case Damaged():
            return "His record is damaged. Somebody has to put a backup in its place."
        case sqlite3.Error():
            code = getattr(e, "sqlite_errorcode", 0) & 0xFF
            if code in _BUSY:
                return "His record is busy, so nothing was done. Try again."
            if code == sqlite3.SQLITE_FULL:
                return "The Mac's disk is full, so nothing was done."
            if code in _SHUT:
                return "His record can't be opened, or written to. Nothing was done."
        case _:
            pass
    return "Something went wrong with his record, so nothing was done."


# What the list of changes says of each.
DROVE = {
    Order.STOP: "stopped him",
    Order.ALLOW: "allowed him to drive",
    Order.FORBID: "forbade him to drive",
    Order.CLEAR: "had a look, and let him go on after a stop",
}


class RealDesk:
    def __init__(
        self,
        record: Path,  # the folder that it's in
        private: Path,
        now: Callable[[], datetime],
        prompts: Callable[[], Prompts] = load_prompts,
        patience: float = PATIENCE,
        program: Path = PACKAGE,
        places: Callable[[], Collection[str]] = tuple,  # where he can be sent
        faults: Callable[[], Sequence[Fault]] = tuple,  # his bodies'. Each may be Cant
        held: Callable[[], Sequence[Held]] = tuple,
        clock: Callable[[], float] = time.monotonic,
        copies: Copies | None = None,  # where they are outside this Mac
    ) -> None:
        self._clock, self._copies = clock, copies
        self._place, self._private, self._now = record, private, now
        self._prompts, self._patience = prompts, patience
        self._program, self._places = program, places
        self._faults, self._held = faults, held
        self._last: set[str] = set()  # who the adults were, the last time that it knew
        self._file = SettingsFile(private, record / KEPT, now)

    def _by(self) -> float:
        return self._clock() + self._patience

    @contextmanager
    def _record(
        self, changing: bool = False, by: float | None = None
    ) -> Generator[Store]:
        """`by`: when this call's patience ends, if it asks for more than one."""
        if not (self._place / "robin.db").exists():
            raise NoRecord(
                "He has never been started, so there's no record of his yet."
            )
        left = (self._by() if by is None else by) - self._clock()
        try:
            store = Store(self._place, as_it_is=max(left, 0))
            try:
                with store.all_or_none(changing):
                    yield store
            finally:
                store.close()
        except (OtherVersion, Damaged, sqlite3.Error) as e:
            raise NoRecord(_why(e)) from None

    @contextmanager
    def _folder(self) -> Generator[None]:
        """What the loader says is wrong in the private folder, as a Cant."""
        try:
            yield
        except Refused as e:
            raise Cant(self._wrong(e)) from None

    def _wrong(self, e: Refused) -> str:
        """After an update it may be no mistake at all: the loader here is the old
        one, and the one that they'd be sent to at the Mac is not."""
        return UPDATED if self._updated() else mistakes(self._private, e.problems)

    def _updated(self) -> bool:
        return on_disk(self._program) != STARTED

    # ---- who may sign in ----

    def adults(self) -> Sequence[Adult]:
        """From that file alone. Whoever is taken out may still be in another, and it's
        no reason to let them in that this is a mistake there. Nor is a bad record."""
        by = self._by()
        text, written = self._people()
        with self._folder():
            people = load_people(self._private, {PEOPLE: text})
        adults = [Adult(p.id, p.name) for p in people if p.adult]
        ids = {x.id for x in adults}
        surely = abs(self._now() - written) >= SURELY
        try:
            with self._record(by=by) as store:
                known = store.known_adults()
        except NoRecord:
            known = set[str]()
        # What it last said counts too, because the record may not have it.
        everybody = known and known | self._last <= ids
        if not everybody and not surely:
            raise Cant(
                f"{PEOPLE} in the private folder has just been changed, and an adult "
                "may be missing from it. If it's as it should be, it counts once it "
                f"has been left alone for {SURELY.seconds // 60} minutes."
            )
        if known != ids:
            try:
                with self._record(changing=True, by=by) as store:
                    store.know_adults(ids)
            except NoRecord:
                if not surely:
                    raise
        self._last = ids
        return adults

    def _people(self) -> tuple[str, datetime]:
        """What's in the file, and when that was last changed."""
        try:
            with (self._private / PEOPLE).open(encoding="utf-8") as f:
                text = f.read()
                at = os.fstat(f.fileno()).st_mtime
        except OSError, UnicodeError:
            text = f"{PEOPLE} in the private folder isn't there, or can't be read."
            raise Cant(text) from None
        return text, datetime.fromtimestamp(at, self._now().tzinfo)

    # ---- what was said ----

    def conversations(self, before: int | None, most: int) -> Sequence[Heading]:
        first = _MOST if before is None else _number(before)
        with self._record() as store:
            return store.headings(self._now(), first, max(_number(most), 0))

    def conversation(self, number: int) -> Talk | None:
        with self._record() as store:
            heading, c = self._heading(store, number), store.read(_number(number))
        if heading is None or c is None:
            return None
        turns = [_exchanged(t) for t in c.turns]
        # The pages have one place for what's in no particular turn, after the last.
        after = [Piece(x.words, "", None) for x in c.unasked] + [
            _piece(p) for p in c.after
        ]
        return Talk(heading, turns, after, shown(c))

    def _heading(self, store: Store, number: int) -> Heading | None:
        """Of that one, if it's there."""
        n = _number(number)
        found = store.headings(self._now(), min(n + 1, _MOST), 1)
        return found[0] if found and found[0].number == n else None

    def read(self, by: str, number: int, shown: str) -> None:
        with self._record(changing=True) as store:
            c = store.read(_number(number))
            if c is not None:
                store.shown(self._now(), as_shown(c, shown))

    def delete(self, by: str, number: int) -> Deleted:
        now = self._now()
        with self._record(changing=True) as store:
            heading, c = self._heading(store, number), store.read(_number(number))
            if heading is None or c is None:
                raise Cant("There's no conversation with that number.")
            if not store.delete_conversation(now, heading.number):
                raise Cant(
                    "It may not be over yet. Try 15 minutes after the last word."
                )
        lost: list[str] = []
        if heading.unread:
            lost.append("Something in it was still marked for an adult to read.")
        if any(t.unsent for t in c.turns):
            lost.append("A message about it hadn't reached a phone yet, and won't now.")
        return self._gone(now, lost)

    def _gone(self, now: datetime, also: Sequence[str]) -> Deleted:
        return Deleted(
            last_backup_goes(now),
            " ".join(x for x in [*also, self._out(now), STILL] if x),
        )

    def forgotten(self, by: str) -> str:
        with self._record():  # or Cant, and then it's done that night
            pass
        return self._out(self._now())

    def _out(self, now: datetime) -> str:
        """What's outside this Mac goes at once, if it can be reached."""
        out: list[str] = []
        if self._copies is not None:
            try:
                store = Store(self._place, as_it_is=self._patience)
                try:
                    out.append(purge(store, self._place, self._copies, now))
                finally:
                    store.close()
            except sqlite3.Error:  # it's deleted all the same
                out.append(NOT_OUT)
        return " ".join([*out, *[x for x in [still_aside(self._place)] if x]])

    def mark(self, by: str, turn: int, good: bool, why: str) -> None:
        why = why.encode(errors="replace").decode()  # a browser may send anything
        with self._record(changing=True) as store:
            if not store.mark_answer(self._now(), _number(turn), by, good, why):
                raise Cant("There's no answer with that number.")

    # ---- what he remembers ----

    def notes(self, conversation: int | None = None) -> Sequence[Remembered]:
        only = None if conversation is None else _number(conversation)
        with self._record() as store:
            found = store.notes(only)
        newest = sorted(found, key=lambda n: (n.at, n.number), reverse=True)
        return [_remembered(n) for n in newest]

    def delete_note(self, by: str, note: int) -> Deleted:
        now = self._now()
        with self._record(changing=True) as store:
            there, untaken = store.delete_note(_number(note))
        if not there:
            raise Cant("There's no note with that number.")
        also = [] if untaken is None else [untaken_now(untaken)]
        return self._gone(now, [*also, SAID_STAYS])

    # ---- his pages ----

    def known(self) -> Sequence[Known]:
        with self._record() as store:
            today = self._today()
            him = store.himself
            # He comes first, once there's anything about him.
            himself = store.people(
                today, [him] if _has_a_page(store, today, him) else []
            )
            return [_known(p) for p in (*himself, *store.people(today))]

    def his_page(self, person: int | None) -> HisPage | None:
        today = self._today()
        with self._record() as store:
            if person is None:
                page = store.page(today)
                lines = page.lines if page else ()
                return HisPage(None, page and page.night, _lines(lines), (), LONGEST)
            n = _number(person)
            if n == store.himself and not _has_a_page(store, today, n):
                return None
            for p in store.people(today, [n]):
                new = [x.words for x in store.put_right_since(today, n)]
                lines = _lines(store.page_about(today, n))
                return HisPage(_known(p), None, lines, new, LONGEST)
        return None

    def correct(
        self, by: str, person: int | None, words: str, wrong: Collection[int]
    ) -> None:
        now, who = self._now(), None if person is None else _number(person)
        with self._record(changing=True) as store:
            try:
                correct(store, now, who, words, wrong)
            except Wrong as e:
                raise Cant(str(e)) from None
            store.has_changed(store.will_change(now, by, "put a page right", ""), True)

    def _today(self) -> date:
        return morning(self._now()).date()

    def to_forget(self) -> Sequence[ToForget]:
        with self._record() as store:
            asked = store.asked_to_forget()
        return [ToForget(r.number, r.at, r.words, r.conversation) for r in asked]

    def settle(self, by: str, request: int) -> None:
        with self._record(changing=True) as store:
            if not store.settle_request(self._now(), _number(request)):
                raise Cant("There's no request with that number, or it's settled.")

    # ---- the phones, and the money ----

    def waiting(self) -> Sequence[str]:
        with self._record() as store:
            return store.waiting(everything=True)

    def spending(self) -> Spending:
        with self._folder():
            caps = load_caps(self._private)
        today = self._now().date().isoformat()
        with self._record() as store:
            spent = store.spent(today), store.spent(today[:7])
        return Spending(*spent, *caps)

    # ---- the settings ----

    def settings(self) -> AllSettings:
        with self._record():
            pass
        old = self._file.read()
        with self._folder():
            return AllSettings(old.version, each(self._private, old), APPLIES)

    def change(self, by: str, version: str, values: Mapping[str, Value]) -> None:
        until = self._by()
        record = partial(self._record, True, until)

        def ready(_: object = None) -> None:
            """Otherwise it's read by another loader than his."""
            if self._updated():
                raise Cant(UPDATED)

        ready()  # before that loader says that something is wrong
        with self._file.alone(until), self._folder():
            old = self._file.read()
            if old.version != version:
                raise Cant(CHANGED)
            new, what = changed(self._private, old, values)
            if new != old:
                self._file.write(old, new, by, what, record, ready)

    def changes(self, most: int) -> Sequence[Changed]:
        with self._record() as store:
            some = store.changes(max(_number(most), 0), self._file.not_done(store))
        names = self._names()
        return [Changed(x.at, names.get(x.by, x.by), x.what) for x in some]

    def _names(self) -> Mapping[str, str]:
        """By their ids, if the folder can say."""
        try:
            return {p.id: p.name for p in load_people(self._private)}
        except Refused:
            return {}

    # ---- the visitors whom he has learnt ----

    def visitors(self) -> Sequence[Listed]:
        now, names = self._now(), self._names()
        with self._record() as store:
            guests = store.guests()
        listed = [
            Listed(
                Visitor(g.number, g.name, standing(g, now), g.child),
                g.learnt,
                None if g.by is None else names.get(g.by, g.by),
            )
            for g in guests
            if g.learnt is not None and not too_late(g, now)
        ]
        return sorted(listed, key=lambda x: x.visitor.standing is Standing.YES)

    def say_yes(self, by: str, number: int, child: bool) -> None:
        now = self._now()
        with self._record(changing=True) as store:
            late = {g.number for g in store.guests() if too_late(g, now)}
            n = _number(number)
            if n in late or not store.guest_may_stay(now, by, n, child):
                raise Cant(NO_VISITOR)

    def forget_visitor(self, by: str, number: int) -> None:
        """Their row is gone as soon as this returns, so he deletes what he knows them
        by even if the page can't."""
        with self._record(changing=True) as store:
            if not store.guest_goes(_number(number)):
                raise Cant(NO_VISITOR)

    # ---- may he start by himself? ----

    # Neither of these two may be refused because of his record: they're on the page
    # where he's turned off.

    def commissioned(self) -> bool:
        return may_start(self._file.read())

    def not_ready(self) -> Sequence[str]:
        try:
            with self._record() as store:
                return self._not_ready(store, {})
        except NoRecord as e:
            return [str(e), *self._not_ready(None, {})]

    def _not_ready(
        self, store: Store | None, instead: Mapping[str, str]
    ) -> Sequence[str]:
        """Without a record, only what can be found out without it. `instead` is what's
        about to be in the folder."""
        found: list[str] = []
        if self._updated():
            # What's loaded here is from before that. So it can't say what would be a
            # mistake in the folder now, or a pass.
            found.append(UPDATED)
        else:
            found += self._not_passed(store, instead)
        if store is not None and not store.reached():
            found.append(
                "No message of his has ever reached an adult's phone. Tell him of "
                "something serious, as if it had happened, and see that one rings."
            )
        return found

    def _not_passed(
        self, store: Store | None, instead: Mapping[str, str]
    ) -> Sequence[str]:
        try:
            home: Home = load(self._private, instead)
        except Refused as e:
            return [self._wrong(e)]
        try:
            prompts = self._prompts()
        except OSError, UnicodeError:
            return ["What he's told, in agent/prompts, isn't there or can't be read."]
        # He starts by himself only in his body, so it's that pass that counts.
        why = None if store is None else why_not(store, prompts, home, bodily=True)
        return [] if why is None else [f"{why[0].upper()}{why[1:]}."]

    def commission(self, by: str, on: bool) -> None:
        """Turning it off waits for nobody, and needs neither a whole folder nor a
        record. If that can't be written in, the old file that's kept has their id."""
        until = self._by()
        with self._file.alone(until, anyway=not on):
            for _ in range(OFTEN):
                try:
                    return self._switch(by, on, until)
                except Edited:
                    if on:
                        raise
            self._switch(by, on, until)

    def _switch(self, by: str, on: bool, until: float) -> None:
        record = partial(self._record, True, until)
        old = self._file.read()

        def ready(store: Store) -> None:
            """Read by the loader too, with him turned on."""
            if on and (why := self._not_ready(store, {SETTINGS: new.text})):
                raise Cant(" ".join(why))

        if may_start(old) != on:
            new, what = switched(old, on)
            self._file.write(old, new, by, what, record, ready, anyway=not on)
        elif on:
            new = old
            with record() as store:
                ready(store)

    # ---- his bodies ----

    def faults(self) -> Sequence[Fault]:
        with self._record():
            return self._faults()

    def mended(self, by: str, body: str, part: str) -> None:
        now = self._now()
        with self._record(changing=True) as store:
            if (body, part) not in {(f.body, f.part) for f in self._faults()}:
                raise Cant("That isn't on the list of what's wrong with him.")
            store.repaired(now, body, part)
            change = store.will_change(now, by, f"mended: {part}", "")
            store.has_changed(change, True)

    def held(self) -> Sequence[Held]:
        with self._record():
            return self._held()

    def go(self, by: str, place: str) -> None:
        now = self._now()
        with self._record(changing=True) as store:
            if place not in self._places():
                raise Cant("There's no such place on his map.")
            store.wish(now, place)
            change = store.will_change(now, by, f"sent him to: {place}", "")
            store.has_changed(change, True)

    def drove(self, by: str, what: Order) -> None:
        with self._record(changing=True) as store:
            change = store.will_change(self._now(), by, DROVE[what], "")
            store.has_changed(change, True)

    def let_in(self, by: str, name: str) -> None:
        now = self._now()
        with self._record(changing=True) as store:
            if name not in {h.name for h in self._held()}:
                raise Cant("No version with that name is held back.")
            store.repaired(now, None, name)
            change = store.will_change(now, by, f"let in: {name}", "")
            store.has_changed(change, True)


def _number(n: int) -> int:
    """As far as the record can count. None of its own is anywhere near."""
    return min(max(n, -1), _MOST)


# ---- one conversation ----


def _piece(p: Part) -> Piece:
    return Piece(p.words, p.looks, p.stopped, p.doubted)


def _exchanged(t: Turn) -> Exchanged:
    return Exchanged(
        t.number,
        t.at,
        t.who,
        [x.label for x in t.there],
        t.heard,
        [_piece(p) for p in t.parts],
        _raised(t),
        "" if t.look in (None, Seen.YES, Seen.NO) else str(t.look),
        t.unsent,
        t.ended,
        t.first,
        t.cost,
        None if t.mark is None else t.mark.good,
    )


def _raised(t: Turn) -> Sequence[Raised]:
    if t.look is Seen.YES and not t.flags:  # from before there were levels
        return [Raised(TODAY, WHEN[TODAY], str(t.look), str(Source.LOOK))]
    return [
        Raised(f.level, WHEN[f.level], str(f.subject), str(f.source)) for f in t.flags
    ]


def _remembered(n: Note) -> Remembered:
    whose = "" if n.matters is Matters.NO else confided(n)
    if n.held and n.held_for:
        only = f"only {n.held_for} may hear of it again from him"
        whose = f"{whose}; {only}" if whose else only
    return Remembered(
        n.number,
        n.at,
        n.words,
        n.said_by,
        HOW[n.sure],
        n.others,
        whose,
        n.held,
        n.conversation,
    )


def _has_a_page(store: Store, today: date, person: int) -> bool:
    return bool(store.page_about(today, person) or store.put_right_since(today, person))


def _known(p: Somebody) -> Known:
    return Known(p.number, p.name, p.who, [x.name for x in p.nicknames])


def _lines(some: Sequence[Written]) -> Sequence[PageLine]:
    def spread(x: Written) -> str:
        return "; ".join(confided(n) for n in x.notes if n.matters is not Matters.NO)

    return [
        PageLine(x.number, x.words, [n.number for n in x.notes], spread(x))
        for x in some
    ]


# What `shown` holds: each turn with something for an adult to read, with what its look
# had made of it, and each of its flags. Nothing that anybody said, and only letters
# that a form needn't write in some other way.
_LOOK = re.compile(r"([0-9]{1,18})-([A-Z_]+)")
_FLAG = re.compile(r"([0-9]{1,18})-([A-Z_]+)-([0-9])-([A-Z_]+)")


def shown(c: Conversation) -> str:
    found: list[str] = []
    for t in c.turns:
        if t.look not in (None, Seen.NO):
            found.append(f"{t.number}-{t.look.name}")
        found += [
            f"{t.number}-{f.source.name}-{f.level}-{f.subject.name}" for f in t.flags
        ]
    return ".".join(found)


def as_shown(c: Conversation, shown: str) -> Conversation:
    """That conversation with only what an adult had in front of them. Whatever stands
    for nothing in it is left out."""
    looks: dict[int, Seen] = {}
    flags: dict[int, list[Flag]] = {}
    for one in shown.split("."):
        if m := _LOOK.fullmatch(one):
            if m[2] in Seen.__members__:
                looks[int(m[1])] = Seen[m[2]]
        elif (m := _FLAG.fullmatch(one)) and (
            m[2] in Source.__members__ and m[4] in Subject.__members__
        ):
            f = Flag(Source[m[2]], int(m[3]), Subject[m[4]])
            flags.setdefault(int(m[1]), []).append(f)
    turns = [
        replace(t, look=looks.get(t.number), flags=flags.get(t.number, ()))
        for t in c.turns
        if t.number in looks or t.number in flags
    ]
    return replace(c, turns=turns)
