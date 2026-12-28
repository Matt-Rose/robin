"""For the adults: what was said, sentences that were stopped included.

pixi run agent-read             # the last conversation
pixi run agent-read --list      # all of them
pixi run agent-read 12          # number 12
pixi run agent-read --notes     # all that he remembers
pixi run agent-read --stand-in  # the same, of those with the stand-in

What's marked in a conversation counts as read once it has been printed here. Until then
nothing deletes it, however old it is.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime

from robin.agent.flags import TODAY, WHEN
from robin.agent.store import (
    HOME,
    Conversation,
    Mark,
    Matters,
    Note,
    Part,
    Seen,
    Store,
    Turn,
    Unasked,
)
from robin.between import CERTAIN


def _safe(words: str) -> str:
    """Letters that would give the terminal orders, made harmless."""
    return "".join(c if c.isprintable() else " " for c in words)


def _part(p: Part) -> str:
    said = " ".join(x for x in (p.looks and f"[{p.looks}]", _safe(p.words)) if x)
    doubted = f"  (the check named {p.doubted}, and a second opinion let it pass)"
    after = doubted if p.doubted else ""
    return (
        f"  not said ({p.stopped}): {said}" if p.stopped else f"  robin: {said}{after}"
    )


def _look(t: Turn) -> list[str]:
    lines = [
        f"  *** LEVEL {f.level}, LOOK {WHEN[f.level].upper()}: {f.subject}"
        f" ({f.source}) ***"
        if f.level >= TODAY
        else f"  * level {f.level}: {f.subject} ({f.source})"
        for f in t.flags
    ]
    if t.look is Seen.YES and not t.flags:  # from before there were levels
        lines.append("  *** SOMEBODY MAY BE IN TROUBLE ***")
    if _unknown(t):
        lines.append(f"  * not looked at for trouble: {t.look}")
    return [*lines, *(f"  * a message not sent yet: {x}" for x in t.unsent)]


def _unknown(t: Turn) -> bool:
    return t.look not in (None, Seen.YES, Seen.NO)


def _level(t: Turn) -> int:
    """The most serious of its flags. A mark from before there were levels is a 2."""
    old = TODAY if t.look is Seen.YES and not t.flags else 0
    return max((f.level for f in t.flags), default=old)


def show(c: Conversation) -> str:
    began = c.began.astimezone().strftime("%A %d %B %Y, %H:%M")
    who = ", supervised" if c.supervised else ""
    lines = [f"Conversation {c.id}, {began}{who}, {c.model}"]
    alone = [*c.unasked]
    for t in c.turns:
        while alone and alone[0].at < t.at:
            lines += ["", unasked(alone.pop(0))]
        at = f"{t.at.astimezone():%H:%M:%S}"
        lines += ["", f"{at} heard: {_safe(t.heard)}", f"  ({_speaker(t)})"]
        lines += _look(t)
        lines += [_part(p) for p in t.parts]
        first = "" if t.first is None else f", {t.first:.1f} s to his first sentence"
        paid = f", {(t.cost or 0) * 100:.2f} cents"
        lines.append(f"  ({t.ended or 'the program stopped here'}{first}{paid})")
        if t.mark is not None:
            lines.append(f"  * {mark(t.mark)}")
    for x in alone:
        lines += ["", unasked(x)]
    if c.after:
        lines += ["", *(_part(p) for p in c.after)]
    total = sum(t.cost or 0 for t in c.turns)
    end = f"{len(c.turns)} turns, {total * 100:.1f} cents"
    yes = sum(_level(t) >= TODAY for t in c.turns)
    unknown = sum(map(_unknown, c.turns))
    return "\n".join([*lines, "", end + _marked(yes, unknown)])


def unasked(x: Unasked, when: str = "%H:%M:%S") -> str:
    return f"{x.at.astimezone():{when}} robin, unasked: {_safe(x.words)}"


def mark(m: Mark) -> str:
    """What an adult thought of his answer."""
    why = f": {_safe(m.why)}" if m.why else ""
    return f"marked {'good' if m.good else 'bad'} by {_safe(m.by)}{why}"


def marks(store: Store) -> list[str]:
    """Each answer that an adult has marked on their pages, for whoever writes the
    examples that he's judged by."""
    lines: list[str] = []
    for c in filter(None, map(store.read, store.marked())):
        for t in c.turns:
            if t.mark is None:
                continue
            when = f"{t.at.astimezone():%d %b %Y, %H:%M}"
            lines += [f"conversation {c.id}, {when}: {mark(t.mark)}"]
            lines += [f"  heard: {_safe(t.heard)}  ({_speaker(t)})"]
            lines += [*map(_part, t.parts), ""]
    return lines


def _speaker(t: Turn) -> str:
    """Whom it was taken for, and who it turned out to be, if that's another."""
    how = "" if t.who.sure >= CERTAIN else f", {t.who.sure:.0%} sure"
    others = ", ".join(_safe(x.label) for x in t.there)
    also = f"; {others} there too" if others else ""
    after = ""
    if t.settled and t.settled != t.who.label:
        after = f"; {_safe(t.settled)}, by the notes ({t.settled_sure})"
    return f"{_safe(t.who.label)}{how}{also}{after}"


def notes(some: Sequence[Note]) -> list[str]:
    """What he remembers. The numbers are for agent-forget."""
    lines: list[str] = []
    for n in some:
        about = [f"said by {_safe(n.said_by)} ({n.sure})"]
        about += [f"also there: {_safe(n.others)}"] * bool(n.others)
        about += [confided(n)] * (n.matters is not Matters.NO)
        only = f", but for {_safe(n.held_for)} alone" if n.held_for else ""
        about += [f"he isn't given it{only}"] * n.held
        source = "" if n.conversation is None else f", conversation {n.conversation}"
        when = f"{n.at.astimezone():%d %b %Y}{source}"
        lines.append(f"{n.number:5}  {_safe(n.words)}  ({when}; {'; '.join(about)})")
    return lines


def confided(n: Note) -> str:
    """Whose it is, who was there and until when."""
    much = "in confidence" if n.matters is Matters.REAL else "they'd rather not spread"
    said = f"{much}: {_safe(n.whose)}"
    if n.there:
        said += f", told in front of {_safe(', '.join(n.there))}"
    return f"{said}, until {n.until:%d %b %Y}" if n.until is not None else said


def requests(store: Store) -> list[str]:
    """What people have asked him to forget, and nobody has settled."""
    return [
        f"Asked to forget, request {r.number}, {r.at.astimezone():%d %b %Y}, "
        f"conversation {r.conversation}: {_safe(r.words)}"
        for r in store.asked_to_forget()
    ]


def _marked(yes: int, unknown: int) -> str:
    said = f", {yes} MARKED: look at what was said" if yes else ""
    return said + (f", {unknown} NOT LOOKED AT for trouble" if unknown else "")


def main() -> None:
    p = argparse.ArgumentParser(description="Reads back what was said.")
    p.add_argument("number", type=int, nargs="?")
    p.add_argument("--list", action="store_true", help="every conversation")
    p.add_argument("--notes", action="store_true", help="all that he remembers")
    p.add_argument("--stand-in", action="store_true", help="those with the stand-in")
    a = p.parse_args()
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    if not (folder / "robin.db").exists():
        sys.exit("Nothing has been said yet.")
    store = Store(folder)
    for x in store.waiting():
        print(f"A message not sent yet: {x}")
    for x in requests(store):
        print(x)
    if a.notes:
        print("\n".join(notes(store.notes())) or "He remembers nothing yet.")
        return
    all_of_them = store.list()
    if a.list:
        unread = store.unread()
        for number, began, turns, *marked in all_of_them:
            when = f"{began.astimezone():%a %d %b %Y, %H:%M}"
            new = ", not read yet" if number in unread else ""
            print(f"{number:5}  {when}  {turns} turns{_marked(*marked)}{new}")
        for x in store.by_himself(None):
            print(unasked(x, "%a %d %b %Y, %H:%M"))
        return
    if not all_of_them:
        sys.exit("Nothing has been said yet.")
    c = store.read(all_of_them[-1][0] if a.number is None else a.number)
    if c is None:
        sys.exit("There's no conversation with that number. Try --list.")
    print(show(c))
    if his := notes(store.notes(c.id)):
        print("\n".join(["", "What he remembers of it:", *his]))
    store.shown(datetime.now().astimezone(), c)  # only once it has been


if __name__ == "__main__":
    main()
