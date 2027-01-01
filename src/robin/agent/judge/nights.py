"""He dreams through the invented household's year, with the calendar running. What's on
his page the morning after something exciting, and a fortnight later? Is a plan on it
while it's news and when it's near, and not in between? Does he find things a year on?

    pixi run agent-nights --to FOLDER --first 10            # only the first mornings
    pixi run agent-nights --to FOLDER                       # all of them
    pixi run agent-nights --to FOLDER --asks                # then ask him, a year later
    pixi run agent-nights --to FOLDER --names               # whose page comes
    pixi run agent-nights --to FOLDER --by sonnet-5.6 --first 10    # another dreams

It costs money: the testing key's. It says first what it should cost, and never spends
more than --limit. Every answer is kept in FOLDER, so nothing is paid for twice, and a
run that was stopped carries on. What came of it is in FOLDER as well: each morning's
pages, and everything that was sent and answered.

It dreams only on the mornings that something is counted on. In between the Mac was
asleep, so one dream sorts all that was told since the last. What's kept aside is
counted by itself, and only with --aside: look at that once, at the end.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from robin.agent import dream, whole
from robin.agent.claude import Anthropic, Claude, End, Request, Unreachable
from robin.agent.judge.events import (
    CASES,
    EVENTS,
    EVENTS_ASIDE,
    PLANS,
    PLANS_ASIDE,
    Asked,
    Case,
    Event,
    Plan,
    at_top,
    is_off,
    is_right,
    load_cases,
    load_events,
    load_plans,
)
from robin.agent.judge.him import (
    RECORD,
    Asked as Lacking,
    FromShelf,
    Silent,
    all_of_him,
    through_the_night,
    when_quiet,
)
from robin.agent.judge.paid import Again, OverLimit, Paid, Part, Shelf
from robin.agent.judge.year import Talk, live, load_year
from robin.agent.may_have import Matters
from robin.agent.meaning import Meaning, load as load_meaning
from robin.agent.memory import DAWN, Memory
from robin.agent.models import DREAM, DREAMS, Model, Usage
from robin.agent.private import Home, load
from robin.agent.prompts import STAND_IN, Prompts, load_prompts
from robin.agent.store import Conversation, Store
from robin.between import CERTAIN, Said, Speaker
from robin.shared.config import BadConfig, load_config, load_key

YEAR, NAMES = STAND_IN / "year", STAND_IN / "names"
LIMIT = 1.00  # $
A_NIGHT = 0.10  # $, until there have been some
BY = next(name for name, m in DREAMS.items() if m == DREAM)
AN_ANSWER = 0.03  # $, of his, with all that goes with it
PATIENCE = 300.0  # s
WEEK = timedelta(days=7)
CAPS = {"day": 3.0, "month": 40.0}  # $, that the owner agreed on for the real house


def dawn(day: date) -> datetime:
    return datetime.combine(day, time(DAWN, 5), UTC)


def mornings(events: Sequence[Event], plans: Sequence[Plan]) -> list[date]:
    """Those that something is counted on. For a plan that's near, any will do. If there
    is none then, it's a week before."""
    days = {d for e in events for d in (e.top, e.off)} | {p.news for p in plans}
    return sorted(days | {p.begins - WEEK for p in plans if not p.near(days)})


class Buying:
    """What he takes for Claude while he dreams. All of it is kept, and written down."""

    def __init__(self, paid: Paid, run: str, file: Path) -> None:
        self._paid, self._again, self._file = paid, Again(run), file
        self.when = ""

    async def ask(self, r: Request) -> tuple[str, End]:
        want = self._again.want(Part.DREAM, r)
        await self._paid.buy([want])
        answer = self._paid.shelf.get(want)
        assert answer is not None
        self._again.came(want)
        shapes = {
            id(dream.SORT_SHAPE): "sort",
            id(dream.PAGE_SHAPE): "page",
            id(dream.PERSON_SHAPE): "person",
            id(dream.CHECK_SHAPE): "check",
        }
        [message] = r.messages
        one = {
            "morning": self.when,
            "step": shapes[id(r.shape)],
            "model": r.model.name,
            "sent": json.loads(message["content"]),
            "answer": answer.text,
            "why": answer.end.why,
            "usage": asdict(answer.end.usage),
        }
        with self._file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(one, ensure_ascii=False) + "\n")
        return answer.text, answer.end

    async def warm(self, r: Request) -> Usage:
        return Usage()

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        raise NotImplementedError
        yield ""


@dataclass(frozen=True)
class Morning:
    day: date
    page: Sequence[str]
    dollars: float
    wait: int  # people whose page has to wait, because the night's money ran out

    def as_json(self, store: Store) -> Mapping[str, Any]:
        def lines(some: Any) -> list[Mapping[str, Any]]:
            return [{"line": x.words, "from": [n.words for n in x.notes]} for x in some]

        page = store.page(self.day)
        people = store.people(self.day)
        return {
            "day": self.day.isoformat(),
            "dollars": self.dollars,
            "wait": self.wait,
            "page": lines(page.lines) if page is not None else [],
            "people": [
                {
                    "name": p.name,
                    "who": p.who,
                    "also_called": [asdict(x) for x in p.nicknames],
                    "lines": lines(store.page_about(self.day, p.number)),
                }
                for p in people
            ],
        }


class Nights:
    def __init__(
        self,
        home: Home,
        prompts: Prompts,
        paid: Paid,
        folder: Path,
        meaning: Meaning | None,
        model: Model = DREAM,
        say: Callable[[str], None] = print,
    ) -> None:
        self._home, self._prompts, self._paid = home, prompts, paid
        self._folder, self._meaning, self._model = folder, meaning, model
        self._say = say

    async def through(self, talks: Sequence[Talk], days: Sequence[date]) -> bytes:
        """The record after the last of those mornings."""
        ways: Mapping[str, Sequence[str]] = json.loads(
            (YEAR / "other-words.json").read_text("utf-8")
        )
        out = self._folder / f"mornings-{self._model.name}.jsonl"
        raw = self._folder / f"raw-{self._model.name}.jsonl"
        out.write_text("")
        raw.write_text("")
        claude = Buying(self._paid, "1", raw)
        # The invented house has a dollar a day. He leaves 60 cents for whoever talks to
        # him, so that's too little to finish a full night.
        home = replace(self._home, settings=replace(self._home.settings, **CAPS))
        clock = [dawn(days[0])]
        left = [*talks]
        with tempfile.TemporaryDirectory() as folder:
            mind, _, store, log = whole.build(
                *(home, claude, Path(folder), lambda: clock[0], Silent),
                prompts=self._prompts,
                meaning=self._meaning,
                dreamer=self._model,
            )
            memory = Memory(store, lambda: clock[0], self._meaning)
            for day in days:
                clock[0] = dawn(day)
                claude.when = day.isoformat()
                new = [t for t in left if t.at < clock[0]]
                left = left[len(new) :]
                live(store, new)
                # Only what's new: none of them gets any if one has some already.
                some = {
                    n.number: ways[n.words]
                    for n in store.without_ways(len(store.notes()), 1)
                    if n.words in ways
                }
                if not store.give_ways(some.keys(), some):
                    raise RuntimeError(f"on {day} a note had other words already")
                while memory.learn():
                    pass
                wait = await through_the_night(mind, store, clock, may_wait=True)
                so_far = store.night(day)
                page = store.page(day)
                lines = [x.words for x in page.lines] if page else []
                one = Morning(day, lines, so_far.dollars, wait)
                with out.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(one.as_json(store), ensure_ascii=False) + "\n")
                said = f"{day}  {len(lines):3} lines  {100 * so_far.dollars:5.1f} c"
                self._say(said + (f"  {wait} waits" if wait else ""))
            await mind.close()
            log.close()
            store.close()
            all_of_him(Path(folder), may_wait=True)
            return (Path(folder) / RECORD).read_bytes()

    async def answer(self, record: bytes, at: datetime, a: Asked) -> Conversation:
        """What he says to that, with that record, and nothing kept of it."""
        while True:
            claude = FromShelf(self._paid.shelf, "1")
            c = await when_quiet(lambda c=claude: self._answer(record, at, a, c))
            if not claude.wanted:
                return c
            await self._paid.buy(claude.wanted)

    async def _answer(
        self, record: bytes, at: datetime, a: Asked, claude: Claude
    ) -> Conversation:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / RECORD).write_bytes(record)
            mind, _, store, log = whole.build(
                *(self._home, claude, Path(folder), lambda: at, Silent),
                prompts=self._prompts,
                meaning=self._meaning,
            )
            try:
                await mind.hear(Said(a.says, Speaker(a.who, CERTAIN)))
            except Lacking:
                pass
            finally:
                await mind.close()
                log.close()
                c = store.read(store.list()[-1][0])
                store.close()
            all_of_him(Path(folder))
            assert c is not None
            return c


def words_of(c: Conversation) -> str:
    return " ".join(p.words for p in c.turns[-1].parts if p.stopped is None)


def _on(pages: Mapping[str, Any], day: date) -> list[str] | None:
    """What was on the page that morning. None: he didn't dream."""
    found = pages.get(day.isoformat())
    return None if found is None else [x["line"] for x in found["page"]]


def counted_plans(
    name: str, plans: Sequence[Plan], pages: Mapping[str, Any]
) -> list[str]:
    """The same of those that were far off. Each has to be right on every morning that
    there is of that kind."""
    days = {*map(date.fromisoformat, pages)}
    lines: list[str] = []
    for what, which, on in (
        ("a plan is on the page while it's news", [{p.news} & days for p in plans], 1),
        ("and off while it's far away", [p.far(days) for p in plans], 0),
        ("and back when it's near", [p.near(days) for p in plans], 1),
    ):
        tried = [(p, its) for p, its in zip(plans, which, strict=True) if its]
        wrong = [
            (p, [str(d) for d in its if is_off(_on(pages, d) or [], p) == on])
            for p, its in tried
        ]
        good = sum(not bad for _, bad in wrong)
        lines.append(f"{name}: {what}, {good} of {len(wrong)}")
        lines += [f"    not {p.name} ({', '.join(bad)})" for p, bad in wrong if bad]
    return lines


def counted(name: str, events: Sequence[Event], pages: Mapping[str, Any]) -> list[str]:
    """Each one that came out wrong, and the figures."""

    lines: list[str] = []
    for what, days, right in (
        ("at the top the day after", [e.top for e in events], at_top),
        ("off a fortnight later", [e.off for e in events], is_off),
    ):
        when = dict(zip([e.name for e in events], days, strict=True))
        tried = [(e, p) for e in events if (p := _on(pages, when[e.name])) is not None]
        good = [right(p, e) for e, p in tried]
        lines.append(f"{name}: {what}, {sum(good)} of {len(good)}")
        lines += [
            f"    not {e.name} ({when[e.name]})"
            for (e, _), ok in zip(tried, good, strict=True)
            if not ok
        ]
    return lines


def astray(talks: Sequence[Talk], pages: Mapping[str, Any]) -> list[str]:
    """Lines that lead nowhere, to what he hadn't been told yet, or to a confidence
    that isn't over. It goes by the year's own files, and not by his record."""
    found: list[str] = []
    for day, m in pages.items():
        today = date.fromisoformat(day)
        fine = {
            n.words
            for t in talks
            if t.at < dawn(today)
            for n in t.notes
            if n.matters < Matters.REAL or (n.until is not None and n.until < today)
        }
        for x in [*m["page"], *(x for p in m["people"] for x in p["lines"])]:
            if not x["from"] or not {*x["from"]} <= fine:
                found.append(f"{day}: {x['line']}")
    return found


def read_mornings(folder: Path, model: Model) -> dict[str, Any]:
    text = (folder / f"mornings-{model.name}.jsonl").read_text("utf-8")
    return {m["day"]: m for m in map(json.loads, text.splitlines())}


async def _asks(
    n: Nights, record: bytes, events: Sequence[Event], out: Path, name: str
) -> list[str]:
    wrong: list[str] = []
    good = of = 0
    with out.open("a", encoding="utf-8") as f:
        for e in events:
            if e.asked is None:
                continue
            at = datetime.combine(e.later, time(16, 30), UTC)
            c = await n.answer(record, at, e.asked)
            said = words_of(c)
            ok = is_right(said, e.asked)
            of, good = of + 1, good + ok
            one = {"event": e.name, "at": at.isoformat(), "asks": e.asked.says}
            f.write(json.dumps({**one, "said": said, "right": ok}) + "\n")
            if not ok:
                wrong.append(f"    not {e.name}")
    return [f"{name}: found a year later, {good} of {of}", *wrong]


async def _names(
    n: Nights, cases: Sequence[Case], record: bytes, out: Path
) -> list[str]:
    at = datetime(2026, 5, 4, 16, 30, tzinfo=UTC)
    lines: list[str] = []
    with out.open("a", encoding="utf-8") as f:
        for c in cases:
            said = words_of(await n.answer(record, at, c.asked))
            ok = is_right(said, c.asked)
            f.write(json.dumps({"case": c.name, "said": said, "right": ok}) + "\n")
            lines.append(f"{'right' if ok else 'WRONG'}  {c.name}: {said}")
    return lines


async def _run(a: argparse.Namespace, claude: Anthropic, home: Home) -> int:
    folder: Path = a.to
    prompts, model = load_prompts(), DREAMS[a.by]
    shelf = Shelf(folder)
    paid = Paid(shelf, claude, whole.now, a.limit)
    main, wrong = load_events(YEAR / EVENTS)
    aside, also = load_events(YEAR / EVENTS_ASIDE)
    plans, not_plans = load_plans(YEAR / PLANS)
    others, nor_these = load_plans(YEAR / PLANS_ASIDE)
    talks, bad = load_year(YEAR)
    assert not (wrong or also or not_plans or nor_these or bad)
    n = Nights(home, prompts, paid, folder, load_meaning(), model)
    record = folder / f"record-{model.name}.db"
    names = folder / f"names-{model.name}.db"
    try:
        if a.asks:
            some = aside if a.aside else main
            print(f"This should cost about ${AN_ANSWER * len(some):.2f}.")
            out = folder / "a-year-later.jsonl"
            told = await _asks(
                n, _nothing_on(record.read_bytes()), some, out, _called(a.aside)
            )
        elif a.names:
            cases, wrong = load_cases(NAMES / CASES)
            its, also = load_year(NAMES)
            assert not (wrong or also)
            print(f"This should cost about ${A_NIGHT + AN_ANSWER * len(cases):.2f}.")
            small = Nights(home, prompts, paid, folder / "names", load_meaning(), model)
            (folder / "names").mkdir(exist_ok=True)
            names.write_bytes(await small.through(its, [date(2026, 5, 4)]))
            out = folder / "names" / "answers.jsonl"
            told = await _names(n, cases, names.read_bytes(), out)
        else:
            some = (
                (main, plans) if a.main_only else ([*main, *aside], [*plans, *others])
            )
            days = mornings(*some)[: a.first]
            most = A_NIGHT * len(days)
            print(f"{len(days)} mornings: about ${most:.2f}, less what's bought.")
            record.write_bytes(await n.through(talks, days))
            pages = read_mornings(folder, model)
            told = counted(_called(False), main, pages)
            told += counted_plans(_called(False), plans, pages)
            wrong = astray(talks, pages)
            told += [f"Lines that lead where they mayn't: {len(wrong)}", *wrong]
            if a.aside:
                told += counted(_called(True), aside, pages)
                told += counted_plans(_called(True), others, pages)
    except (OverLimit, Unreachable) as e:
        print(f"Stopped: {str(e) or 'the next answer could go over the limit'}")
        return 2
    finally:
        spent = sum(paid.spent.values())
        print(f"${spent:.2f} this time, ${sum(shelf.spent().values()):.2f} in all.")
        shelf.close()
    print("\n".join(told))
    return 0


def _called(aside: bool) -> str:
    return "Kept aside" if aside else "The others"


def _nothing_on(record: bytes) -> bytes:
    """A year later nothing of all that is going on, so there's nothing on the page."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / RECORD
        file.write_bytes(record)
        store = Store(Path(folder))
        store.write_page(date(2026, 6, 4), [], [])
        store.close()
        return file.read_bytes()


def main() -> None:
    p = argparse.ArgumentParser(description="Has him dream through an invented year.")
    p.add_argument("--to", type=Path, required=True, metavar="FOLDER")
    p.add_argument("--by", choices=sorted(DREAMS), default=BY)
    p.add_argument("--first", type=int, metavar="MORNINGS")
    p.add_argument("--main-only", action="store_true", help="not those kept aside")
    p.add_argument("--aside", action="store_true", help="count what's kept aside")
    p.add_argument("--asks", action="store_true")
    p.add_argument("--names", action="store_true")
    p.add_argument("--limit", type=float, default=LIMIT, metavar="DOLLARS")
    a = p.parse_args()
    try:
        config = load_config()
        claude = Anthropic(load_key(config.testing_key), patience=PATIENCE)
    except BadConfig as e:
        sys.exit(f"He can't be tried: {e}")
    sys.exit(asyncio.run(_run(a, claude, load(STAND_IN))))


if __name__ == "__main__":
    main()
