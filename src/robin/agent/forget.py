"""For the adults: making him forget. He can't do it himself, whatever he's told.

pixi run agent-forget               # what somebody has asked him to forget
pixi run agent-forget 12            # deletes conversation 12, and all that came of it
pixi run agent-forget --note 5      # deletes only that note: agent-read --notes
pixi run agent-forget --person Nell # lists all that he remembers from or about Nell
pixi run agent-forget --person Nell --yes   # and deletes it
pixi run agent-forget --settled 3   # takes request 3 off the list, and deletes nothing
pixi run agent-forget --nightly     # what's too old goes, and there's a backup
pixi run agent-forget --stand-in    # any of them, for the stand-in's record
"""

import argparse
import sys
from datetime import datetime

from robin.agent.nightly import DAYS, last_backup_goes, nightly
from robin.agent.private import Refused, load
from robin.agent.prompts import STAND_IN
from robin.agent.read import notes, requests
from robin.agent.store import HOME, Store
from robin.shared.config import BadConfig, load_config


def _nightly(a: argparse.Namespace, store: Store, now: datetime) -> str:
    try:
        home = load(STAND_IN if a.stand_in else load_config().folder)
    except BadConfig as e:
        sys.exit(f"Nothing was done: {e}")
    except Refused:
        sys.exit("Nothing was done: the private folder can't be used. agent-folder")
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    done = nightly(store, folder, now, home.settings.months_kept)
    stayed = ""
    if done.stayed:
        stayed = (
            f" {done.stayed} stayed, because an adult hasn't read what's marked in them"
            " (agent-read --list), or hasn't settled what he was asked to forget"
            " (agent-forget)."
        )
    said = (
        f"{done.gone} conversations were too old, and are gone.{stayed} There are"
        f" {done.backups} backups, and each goes after {DAYS} days."
    )
    if done.troubles:
        why = "; ".join(f"{type(e).__name__}: {e}" for e in done.troubles)
        sys.exit(f"{said} But not all of it could be done: {why}")
    return said


def _do(a: argparse.Namespace, store: Store, now: datetime) -> str:
    if a.nightly:
        return _nightly(a, store, now)
    also = ""
    if a.person is not None:
        return _person(a, store, now)
    if a.note is not None:
        (done, untaken), what = store.delete_note(a.note), "note"
        if untaken is not None:
            also = (
                f" No more notes will be taken of conversation {untaken}, or it might"
                " have been written down again."
            )
        also += " What was said is still in its conversation, if that hasn't gone yet."
    elif a.settled is not None:
        if store.settle_request(now, a.settled):
            return "Settled. Nothing was deleted."
        done, what = False, "request like that"
    elif a.number is not None:
        done, what = store.delete_conversation(now, a.number), "conversation"
        if not done and store.read(a.number) is not None:
            sys.exit(
                "That one may not be over yet. Try again 15 minutes after the last word"
            )
    else:
        return "\n".join(requests(store)) or "Nobody has asked him to forget anything."
    if not done:
        sys.exit(f"There's no {what} with that number.")
    return f"Deleted.{also} {_still(now)}"


def _still(now: datetime) -> str:
    """Where it is even so."""
    return (
        "Backups that were made before this still have it, and the last"
        f" of them goes on {last_backup_goes(now):%-d %B}. If he's awake now, he may"
        " remember it until this conversation ends. If he has repeated any of it since,"
        " that's in the later conversation, and stays. Anthropic may keep what it was"
        " sent for up to 30 days."
    )


def _person(a: argparse.Namespace, store: Store, now: datetime) -> str:
    """Nothing goes until they've seen what would, because two people may have one
    name, and he may have written somebody down by another."""
    if not a.person.strip():
        sys.exit("Which person? Give a name.")
    found, talks = store.of_person(a.person)
    lines = notes(found)
    where = ", ".join(map(str, talks))
    said = f"They're in what was said in conversations {where}" if talks else ""
    other = "Somebody may be in his notes under a nickname too: try each."
    if not a.yes:
        if not found and not talks:
            sys.exit(f"Nothing that he remembers has that name in it. {other}")
        do = "Nothing was deleted. To delete these notes, add --yes."
        return "\n".join([*lines, f"{said}." * bool(said), do, other]).strip()
    gone = store.delete_person(a.person)
    if said:
        said += (
            ", which stays until you delete each: agent-forget and its number. Until"
            " then he can't look any of it up. "
        )
    return "\n".join([*lines, f"Deleted {gone} notes. {said}{other} {_still(now)}"])


def main() -> None:
    p = argparse.ArgumentParser(description="Makes him forget something.")
    which = p.add_mutually_exclusive_group()
    which.add_argument("number", type=int, nargs="?", help="a conversation")
    which.add_argument("--note", type=int, metavar="N", help="delete only this note")
    which.add_argument(
        "--person", metavar="NAME", help="every note from or about somebody"
    )
    which.add_argument(
        "--settled", type=int, metavar="N", help="take a request off the list"
    )
    which.add_argument(
        "--nightly", action="store_true", help="delete what's too old, and back up"
    )
    p.add_argument("--yes", action="store_true", help="with --person: delete them")
    p.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args()
    if a.yes and a.person is None:
        p.error("--yes goes with --person")
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    if not (folder / "robin.db").exists():
        sys.exit("Nothing has been said yet.")
    store = Store(folder)
    try:
        print(_do(a, store, datetime.now().astimezone()))
    finally:
        store.close()


if __name__ == "__main__":
    main()
