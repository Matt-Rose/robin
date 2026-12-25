"""The guardian, as a real process with a real serial port, killed for real."""

import os
import pty
import select
import signal
import subprocess
import sys
import time
import tty
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
TOOL = """
import sys, time
from bench.guardian import Guardian
g = Guardian(sys.argv[1])
if sys.argv[2] == "done": g.done()
print(g.pid, flush=True)
time.sleep(60)
"""


def running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def heard_after_kill(how: str) -> bytes:
    """What the supply is told once the tool has been killed, until its guardian exits.
    Any sooner, and the next test could be given the port that it's still using."""
    ours, theirs = pty.openpty()
    tty.setraw(theirs)
    path = os.pathsep.join([str(ROOT), str(ROOT / "src")])
    tool = subprocess.Popen(
        [sys.executable, "-c", TOOL, os.ttyname(theirs), how],
        stdout=subprocess.PIPE,
        env=os.environ | {"PYTHONPATH": path},
    )
    assert tool.stdout is not None
    guardian = int(tool.stdout.readline())
    tool.send_signal(signal.SIGKILL)
    tool.wait()
    heard = b""
    until = time.monotonic() + 30
    while running(guardian):
        assert time.monotonic() < until, heard
        if select.select([ours], [], [], 0.05)[0]:
            heard += os.read(ours, 100)
            if heard.endswith(b"STATUS?"):
                os.write(ours, b"\x01")  # off
    os.close(ours)
    os.close(theirs)
    return heard


def test_it_switches_the_supply_off_when_the_tool_is_killed() -> None:
    assert heard_after_kill("running").startswith(b"OUT0")


def test_it_leaves_the_supply_alone_once_the_tool_has_done_it() -> None:
    assert heard_after_kill("done") == b""
