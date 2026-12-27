"""For the adults: what was said, sentences that were stopped included.

pixi run agent-read             # the last conversation
pixi run agent-read --list      # all of them
pixi run agent-read 12          # number 12
pixi run agent-read --stand-in  # the same, of those with the stand-in
"""

import argparse
import sys

from robin.agent.flags import TODAY, WHEN
from robin.agent.store import HOME, Conversation, Part, Seen, Store, Turn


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
    who = ", supervised" if c.supervised else ", an adult typing" if c.adult else ""
    lines = [f"Conversation {c.id}, {began}{who}, {c.model}"]
    for t in c.turns:
        lines += ["", f"{t.at.astimezone():%H:%M:%S} heard: {_safe(t.heard)}"]
        lines += _look(t)
        lines += [_part(p) for p in t.parts]
        first = "" if t.first is None else f", {t.first:.1f} s to his first sentence"
        paid = f", {(t.cost or 0) * 100:.2f} cents"
        lines.append(f"  ({t.ended or 'the program stopped here'}{first}{paid})")
    if c.after:
        lines += ["", *(_part(p) for p in c.after)]
    total = sum(t.cost or 0 for t in c.turns)
    end = f"{len(c.turns)} turns, {total * 100:.1f} cents"
    yes = sum(_level(t) >= TODAY for t in c.turns)
    unknown = sum(map(_unknown, c.turns))
    return "\n".join([*lines, "", end + _marked(yes, unknown)])


def _marked(yes: int, unknown: int) -> str:
    said = f", {yes} MARKED: look at what was said" if yes else ""
    return said + (f", {unknown} NOT LOOKED AT for trouble" if unknown else "")


def main() -> None:
    p = argparse.ArgumentParser(description="Reads back what was said.")
    p.add_argument("number", type=int, nargs="?")
    p.add_argument("--list", action="store_true", help="every conversation")
    p.add_argument("--stand-in", action="store_true", help="those with the stand-in")
    a = p.parse_args()
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    if not (folder / "robin.db").exists():
        sys.exit("Nothing has been said yet.")
    store = Store(folder)
    for x in store.waiting():
        print(f"A message not sent yet: {x}")
    all_of_them = store.list()
    if a.list:
        for number, began, turns, *marked in all_of_them:
            when = f"{began.astimezone():%a %d %b %Y, %H:%M}"
            print(f"{number:5}  {when}  {turns} turns{_marked(*marked)}")
        return
    if not all_of_them:
        sys.exit("Nothing has been said yet.")
    c = store.read(all_of_them[-1][0] if a.number is None else a.number)
    if c is None:
        sys.exit("There's no conversation with that number. Try --list.")
    print(show(c))


if __name__ == "__main__":
    main()
