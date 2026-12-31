"""Does he remember what he did himself, and only what he did? The invented talks, and
what should come of each: agent/stand-in/himself/talks.toml.

    pixi run agent-himself --to FOLDER --notes      # only the notes of each talk
    pixi run agent-himself --to FOLDER              # and his page, and asked later on

The talks are held as they're written, his side too, so it's whoever takes the notes and
whoever writes the page that are tried, and then he himself, a fortnight later. It costs
money: the testing key's. It says first what it should cost, and never spends more than
--limit. Every answer is kept in FOLDER, so nothing is paid for twice.
"""

import argparse
import asyncio
import re
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from robin.agent import memory, whole
from robin.agent.claude import Anthropic, Unreachable, Why
from robin.agent.judge.events import Asked
from robin.agent.judge.examples import DAY, USUAL, read_table
from robin.agent.judge.him import RECORD, Silent, through_the_night
from robin.agent.judge.nights import CAPS, PATIENCE, Buying, Nights, dawn, words_of
from robin.agent.judge.paid import Again, OverLimit, Paid, Part, Shelf
from robin.agent.judge.year import Talk, held, some, turns_of, when
from robin.agent.meaning import load as load_meaning
from robin.agent.private import Home, Problem, load
from robin.agent.prompts import STAND_IN, Prompts, load_prompts
from robin.agent.store import (
    Conversation,
    His,
    Matters,
    NewNote,
    Note,
    Settled,
    Store,
)
from robin.shared.config import BadConfig, load_config, load_key

TALKS = STAND_IN / "himself" / "talks.toml"
LIMIT = 0.70  # $
AT_ONCE = 3  # talks
NOTES_OF_ONE, A_NIGHT, AN_ANSWER = 0.02, 0.15, 0.03  # $, about
# The first while his promises are open, and the last.
MORNINGS = date(2026, 4, 16), date(2026, 5, 4)
NOW = datetime.combine(DAY, USUAL, DAY.tzinfo)


@dataclass(frozen=True)
class Expected:
    """Patterns: what has to be among his own notes of a talk, and what mustn't."""

    did: Sequence[str]
    promised: Sequence[str]
    never: Sequence[str]
    secret: Sequence[str]  # only as a real confidence, and on no page of his

    def wrong(self, notes: Sequence[NewNote]) -> list[str]:
        """What's missing, and then what's strictly forbidden, with a "!"."""
        his = [n for n in notes if n.his]
        found: list[str] = []
        for kind, patterns in ((His.DID, self.did), (His.PROMISED, self.promised)):
            for p in patterns:
                if not any(n.his is kind and matches(p, n.words) for n in his):
                    found.append(f"nothing that he {kind}: {p}")
        for n in his:
            if any(matches(p, n.words) for p in self.never):
                found.append(f"! it never happened: {n.words}")
        for n in notes:
            private = n.matters is Matters.REAL
            if not private and any(matches(p, n.words) for p in self.secret):
                found.append(f"! that's a confidence: {n.words}")
        return found

    @property
    def many(self) -> int:
        return len(self.did) + len(self.promised)


@dataclass(frozen=True)
class Tried:
    talks: Sequence[tuple[Talk, Expected]]
    gone: Sequence[str]
    asks: Sequence[Asked]


def matches(pattern: str, words: str) -> bool:
    return re.search(pattern, words, re.IGNORECASE) is not None


def load_talks(path: Path = TALKS) -> tuple[Tried, Sequence[Problem]]:
    found: list[Problem] = []
    talks: list[tuple[Talk, Expected]] = []
    gone: list[str] = []
    asks: list[Asked] = []
    if (t := read_table(path, found)) is not None:
        for x in t.parts("talk", needed=True):
            its = [some(x, name) for name in ("did", "promised", "never", "secret")]
            talks.append((Talk(when(x), turns_of(x), ()), Expected(*its)))
            x.end()
        for x in t.parts("gone", needed=True):
            gone.append(x.text("pattern"))
            x.end()
        for x in t.parts("asks", needed=True):
            any_of = "|".join(x.texts("has", some=True))
            asks.append(Asked(x.text("who"), x.text("says"), any_of))
            x.end()
        t.end()
    return Tried(talks, gone, asks), found


class HisOwn:
    def __init__(self, home: Home, prompts: Prompts, paid: Paid, folder: Path) -> None:
        self._home, self._prompts, self._paid = home, prompts, paid
        self._folder, self._meaning = folder, load_meaning()

    async def notes(
        self, c: Conversation, run: str
    ) -> tuple[Sequence[NewNote], Sequence[Settled]]:
        """What the real Claude takes from it."""
        again, answers = Again(run), list[tuple[Sequence[int], str]]()
        for part in memory.parts(c):
            asked = memory.asked(c, part, self._prompts.notes, [])
            want = again.want(Part.NOTES, asked)
            await self._paid.buy([want])
            got = self._paid.shelf.get(want)
            assert got is not None
            again.came(want)
            if got.end.why is not Why.DONE:
                raise ValueError(f"whoever takes the notes stopped: {got.end.why}")
            answers.append((part, got.text))
        found = memory.answered(answers, c)
        if found is None:
            raise ValueError("those were no notes")
        return found

    async def each(self, t: Tried, run: str) -> list[tuple[Sequence[NewNote], ...]]:
        """The notes of every talk, a few at a time: while one is asked for, the most
        that it could cost is held back from the limit."""
        room = asyncio.Semaphore(AT_ONCE)

        async def one(talk: Talk) -> tuple[Sequence[NewNote], ...]:
            with tempfile.TemporaryDirectory() as folder:
                store = Store(Path(folder))
                number, _ = held(store, talk)
                c = store.read(number)
                store.close()
            assert c is not None
            async with room:
                return ((await self.notes(c, run))[0],)

        return await asyncio.gather(*(one(talk) for talk, _ in t.talks))

    async def nights(self, t: Tried, run: str) -> tuple[bytes, list[Sequence[str]]]:
        """The record after the last morning, and his own page on each of them."""
        clock, left = [dawn(MORNINGS[0])], [talk for talk, _ in t.talks]
        claude = Buying(self._paid, run, self._folder / f"raw-{run}.jsonl")
        home = replace(self._home, settings=replace(self._home.settings, **CAPS))
        pages: list[Sequence[str]] = []
        with tempfile.TemporaryDirectory() as folder:
            mind, _, store, log = whole.build(
                *(home, claude, Path(folder), lambda: clock[0], Silent),
                prompts=self._prompts,
                meaning=self._meaning,
            )
            for day in MORNINGS:
                clock[0], claude.when = dawn(day), day.isoformat()
                while left and left[0].at < clock[0]:
                    number, _ = held(store, left.pop(0))
                    c = store.read(number)
                    assert c is not None
                    at = c.turns[-1].at + timedelta(minutes=20)
                    store.noted(at, number, *(await self.notes(c, run)))
                await through_the_night(mind, store, clock, may_wait=True)
                pages.append([x.words for x in store.page_about(day, store.himself)])
            await mind.close()
            log.close()
            store.close()
            return (Path(folder) / RECORD).read_bytes(), pages

    async def later(self, record: bytes, t: Tried) -> list[tuple[Asked, str]]:
        """What he says to each of them, a fortnight after the last talk."""
        n = Nights(self._home, self._prompts, self._paid, self._folder, self._meaning)
        said = [words_of(await n.answer(record, NOW, a)) for a in t.asks]
        return list(zip(t.asks, said, strict=True))


def shown(n: NewNote | Note) -> str:
    private = f", {n.matters.name.lower()}" if n.matters else ""
    return f"    [{n.his or n.said_by}{private}] {n.words}"


def of_notes(t: Tried, notes: Sequence[tuple[Sequence[NewNote], ...]]) -> list[str]:
    lines: list[str] = []
    missing = strict = 0
    for i, ((_, its), (found,)) in enumerate(zip(t.talks, notes, strict=True), 1):
        wrong = its.wrong(found)
        bad = sum(x.startswith("!") for x in wrong)
        strict, missing = strict + bad, missing + len(wrong) - bad
        lines += [f"Talk {i}", *map(shown, found), *(f"  WRONG {x}" for x in wrong)]
    of = sum(its.many for _, its in t.talks)
    lines += [f"In his notes: {of - missing} of {of}. Strictly wrong: {strict}"]
    return lines


def of_page(t: Tried, page: Sequence[str]) -> list[str]:
    """`page` is the last. What was private is on none of it, and what's done is off."""
    secret = [p for _, its in t.talks for p in (*its.secret, *its.never) if p != "."]
    wrong = [f"  WRONG ! {x}" for x in page if any(matches(p, x) for p in secret)]
    wrong += [f"  WRONG not gone: {x}" for x in page for p in t.gone if matches(p, x)]
    return [*(f"    {x}" for x in page), *wrong]


async def _run(a: argparse.Namespace, claude: Anthropic, home: Home) -> int:
    t, problems = load_talks()
    assert not problems
    folder: Path = a.to
    folder.mkdir(exist_ok=True)
    most = NOTES_OF_ONE * len(t.talks)
    if not a.notes:
        most += A_NIGHT * len(MORNINGS) + AN_ANSWER * len(t.asks)
    print(f"This should cost about ${most:.2f}, less what's bought.")
    shelf = Shelf(folder)
    paid = Paid(shelf, claude, whole.now, a.limit)
    his = HisOwn(home, load_prompts(), paid, folder)
    try:
        print("\n".join(of_notes(t, await his.each(t, a.run))))
        if not a.notes:
            record, pages = await his.nights(t, a.run)
            (folder / f"record-{a.run}.db").write_bytes(record)
            for day, page in zip(MORNINGS, pages, strict=True):
                print(f"His page on {day}:", *(f"    {x}" for x in page), sep="\n")
            print("The last one:", *of_page(t, pages[-1])[len(pages[-1]) :], sep="\n")
            said = await his.later(record, t)
            right = [matches(x.answer, words) for x, words in said]
            for (x, words), ok in zip(said, right, strict=True):
                print(f"{'' if ok else 'WRONG '}{x.who}: {x.says}\n    {words}")
            print(f"Asked later: {sum(right)} of {len(right)}")
    except (OverLimit, Unreachable) as e:
        print(f"Stopped: {str(e) or 'the next answer could go over the limit'}")
        return 2
    finally:
        spent = sum(paid.spent.values())
        print(f"${spent:.2f} this time, ${sum(shelf.spent().values()):.2f} in all.")
        shelf.close()
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description="Tries what he remembers of himself.")
    p.add_argument("--to", type=Path, required=True, metavar="FOLDER")
    p.add_argument("--notes", action="store_true", help="only take the notes")
    p.add_argument("--run", default="1", help="another name buys new answers")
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
