"""For the adults: his pages, and putting something right on one.

pixi run agent-pages                    # what's going on, as he has it, and everybody
pixi run agent-pages Nell               # the page about Nell
pixi run agent-put-right "Nell plays the cornet." --about Nell --line 12
pixi run agent-put-right "The fair is on 9 May."    # about nobody in particular
pixi run agent-pages --stand-in         # either of them, for the stand-in's record

Each line has its number, and those of the notes that it's from. If a note is wrong, or
should never have been kept, delete it: agent-forget --note and its number. The line
goes with it. Otherwise write how it really is. That's a note as well, so the next page
is written from it. He has it in mind at once, before any other, and `--line` takes the
wrong line off at once.
"""

import argparse
import sys
from collections.abc import Collection, Sequence
from datetime import datetime

from robin.agent.memory import LONGEST, morning
from robin.agent.read import safe
from robin.agent.store import HOME, Somebody, Store, Written


def lines(some: Sequence[Written]) -> list[str]:
    def its(x: Written) -> str:
        return ", ".join(str(n.number) for n in x.notes)

    return [f"{x.number:5}  {safe(x.words)}  (from {its(x)})" for x in some]


def _who(p: Somebody) -> str:
    names = [x.name for x in p.nicknames]
    also = f", also called {safe(', '.join(names))}" if names else ""
    return f"{safe(p.name)}{also}" + (f": {safe(p.who)}" if p.who else "")


def _called(people: Sequence[Somebody], name: str) -> list[Somebody]:
    """By that name or a nickname, or else with that number."""
    if name.isdecimal():
        return [p for p in people if p.number == int(name)]
    wanted = name.casefold()
    return [
        p
        for p in people
        if wanted in {p.name.casefold(), *(x.name.casefold() for x in p.nicknames)}
    ]


def pages(store: Store, now: datetime, name: str | None) -> list[str]:
    today = morning(now).date()
    himself = store.people(today, [store.himself])
    people = store.people(today)
    if name is not None:
        found: list[str] = []
        for p in _called([*himself, *people], name):
            theirs = store.page_about(today, p.number)
            found += [f"{p.number}. {_who(p)}", *lines(theirs)]
            right = store.put_right_since(today, p.number)
            found += [f"{n.number:5}  {safe(n.words)}  (put right)" for n in right]
        return found or [f"He knows nobody called {safe(name)}."]
    page = store.page(today)
    if page is None:
        return ["He has never written a page. He does it at night, while he's awake."]
    head = f"What's going on, written for {page.night:%A %-d %B %Y}:"
    return [
        *(head, *lines(page.lines)),
        *("", "Himself:", *(f"{p.number:5}  {_who(p)}" for p in himself)),
        *("", "Whom he knows:", *(f"{p.number:5}  {_who(p)}" for p in people)),
    ]


class Wrong(ValueError):
    """That can't be put right. It says why, and never with anybody's words in it."""


def correct(
    store: Store,
    now: datetime,
    person: int | None,
    words: str,
    wrong: Collection[int],
) -> int:
    """The number of the new note, or Wrong. Only within store.all_or_none(True): a
    dream may be writing that page, and its lines have other numbers each time."""
    today = morning(now).date()
    words = " ".join(words.split())
    if not words or len(words) > LONGEST:
        raise Wrong(f"Write how it really is, in no more than {LONGEST} letters.")
    if person is None:
        page = store.page(today)
        here = page.lines if page is not None else []
    elif store.people(today, [person]):
        here = store.page_about(today, person)
    else:
        raise Wrong("He knows nobody with that number any more.")
    if not {*wrong} <= {x.number for x in here}:
        raise Wrong(
            "That line isn't on the page any more: he may have written it again. "
            "Nothing was done. Look at the page as it is now."
        )
    return store.put_right(now, person, words, wrong)


def put_right(
    store: Store, now: datetime, words: str, name: str | None, wrong: Sequence[int]
) -> str:
    """What was done, or it exits, and nothing was."""
    today = morning(now).date()
    person = None
    if name is not None:
        himself = store.people(today, [store.himself])
        those = _called([*himself, *store.people(today)], name)
        if not those:
            sys.exit(f"He knows nobody called {safe(name)}. See agent-pages.")
        if len(those) > 1:
            each = "; ".join(f"{p.number}. {_who(p)}" for p in those)
            sys.exit(f"Which of them? Give the number with --about. {each}")
        person = those[0].number
    try:
        with store.all_or_none(True):
            number = correct(store, now, person, words, wrong)
    except Wrong as e:
        sys.exit(str(e))
    return f"He knows it from now on. It's note {number}, and he'll go by it tonight."


def main() -> None:
    p = argparse.ArgumentParser(description="His pages, and putting one right.")
    what = p.add_subparsers(dest="what", required=True)
    show = what.add_parser("show")
    show.add_argument("name", nargs="?", help="somebody's page")
    right = what.add_parser("right")
    right.add_argument("words", help="how it really is, in a sentence with names in it")
    right.add_argument("--about", metavar="NAME", help="whose page it's for")
    right.add_argument(
        "--line", type=int, action="append", default=[], help="that's wrong, so it goes"
    )
    for x in (show, right):
        x.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args()
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    if not (folder / "robin.db").exists():
        sys.exit("Nothing has been said yet.")
    store, now = Store(folder), datetime.now().astimezone()
    try:
        if a.what == "show":
            print("\n".join(pages(store, now, a.name)))
        else:
            print(put_right(store, now, a.words, a.about, a.line))
    finally:
        store.close()


if __name__ == "__main__":
    main()
