"""Starts Robin when somebody logs in to this Mac, and again if he crashes.

    pixi run agent-login            # shows what would be put in place, and does nothing
    pixi run agent-login --on       # puts it in place. From then on the Mac starts him
    pixi run agent-login --off      # takes it away again

It's launchd that starts him, with `agent-live --by-itself`. Started like that he goes
on only if an adult has let him start by himself and he has his pass. Otherwise he ends
at once and with no error, so launchd leaves him alone until the next login, or until
the private folder's settings change. That's how he comes back when an adult turns him
on again. After a crash it waits a minute, and starts him again.
"""

import argparse
import os
import plistlib
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from robin.shared.places import ROOT

AGENTS = Path("~/Library/LaunchAgents")
AGAIN = 60  # s between two starts, if he crashes
_PRIVATE = 0o077  # nobody else may read what he writes


def agent(
    name: str, program: Sequence[str], log: Path, settings: Path
) -> dict[str, Any]:
    """What launchd is told. `settings`: he's started again when that changes."""
    return {
        "Label": name,
        "ProgramArguments": [*program],
        "WorkingDirectory": str(ROOT),
        "RunAtLoad": True,
        # Not after he has ended as he should.
        "KeepAlive": {"SuccessfulExit": False},
        "WatchPaths": [str(settings)],
        "ThrottleInterval": AGAIN,
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
        "Umask": _PRIVATE,
        # He speaks with people, so he isn't put behind everything else.
        "ProcessType": "Interactive",
    }


def stays(why: str) -> None:
    """Into launchd's log. He ends without an error, so he isn't started again."""
    print(f"He doesn't start by himself: {why}.")


def run(command: Sequence[str]) -> int:
    return subprocess.run(command, check=False, capture_output=True).returncode


def turn(
    on: bool,
    what: dict[str, Any],
    folder: Path,
    does: Callable[[Sequence[str]], int] = run,
) -> str:
    """What came of it, for whoever typed it."""
    file, domain = folder / f"{what['Label']}.plist", f"gui/{os.getuid()}"
    does(("/bin/launchctl", "bootout", f"{domain}/{what['Label']}"))  # an older one
    if not on:
        file.unlink(missing_ok=True)
        return "This Mac doesn't start him any more. If he was running, he has stopped."
    folder.mkdir(parents=True, exist_ok=True)
    file.write_bytes(plistlib.dumps(what))
    if does(("/bin/launchctl", "bootstrap", domain, str(file))):
        file.unlink()
        return "launchd refused it, so nothing is in place."
    return (
        "This Mac starts him at login from now on, and now, if an adult has let him "
        "start by himself and he has his pass."
    )


def main(
    what: Callable[[], dict[str, Any]],
    argv: Sequence[str],
    agents: Path = AGENTS,
    does: Callable[[Sequence[str]], int] = run,
) -> None:
    p = argparse.ArgumentParser("agent-login", description="Starts him at login.")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--on", action="store_true", help="put it in place")
    which.add_argument("--off", action="store_true", help="take it away")
    a = p.parse_args(argv)
    him = what()
    if not (a.on or a.off):
        print(plistlib.dumps(him).decode())
        print("Nothing was done. --on puts that in place, and --off takes it away.")
        return
    print(turn(a.on, him, agents.expanduser(), does))
