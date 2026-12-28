"""Changes a setting again and again, and the program dies a line later each time.

    python test/desk_crash.py FOLDER [off]      # `off`: he's turned off instead

What has to be true after each: the settings are the old ones or the new ones, as they
were typed. What's said of who changed what agrees with that. And the next change works,
and leaves no file behind. It prints how often it was the old ones, and the new ones.

It's a program of its own, because each try is a fork, and a test runner has threads.
"""

import os
import shutil
import sys
from pathlib import Path
from types import FrameType
from typing import Any

from desk_sim import RealLife

from robin.agent import settings, store

DIED = 9
WATCHED = {settings.__file__, store.__file__}


def dies_at(line: int) -> None:
    """The program is gone at this many lines from now, with nothing tidied up."""
    count = 0

    def trace(frame: FrameType, event: str, arg: Any) -> Any:
        nonlocal count
        if frame.f_code.co_filename not in WATCHED:
            return None
        count += event == "line"
        if count >= line:
            os._exit(DIED)
        return trace

    sys.settrace(trace)


def one(folder: Path, line: int, off: bool) -> bool | None:
    """Was it changed? None: it got to the end."""
    life = RealLife(folder)
    life.store.close()  # a fork mustn't share it
    if off:
        life.set("commissioned = false", "commissioned = true")
    old = life.settings.read_bytes()
    version = life.desk.settings().version
    new = (
        old.replace(b"commissioned = true", b"commissioned = false")
        if off
        else old.replace(b"months_kept = 6", b"months_kept = 3")
    )
    assert new != old
    child = os.fork()
    if not child:
        dies_at(line)
        if off:
            life.desk.commission(life.adult, False)
        else:
            life.desk.change(life.adult, version, {"months_kept": "3"})
        os._exit(0)
    _, how = os.waitpid(child, 0)
    code = os.waitstatus_to_exitcode(how)
    assert code in (0, DIED), code
    now = life.settings.read_bytes()
    assert now in (old, new), (line, now)
    assert len(life.desk.changes(9)) == (now == new), line
    life.desk.change("bertram", life.desk.settings().version, {"caps.day": "3.00"})
    assert len(life.desk.changes(9)) == 1 + (now == new), line
    assert not [p for p in life.private.iterdir() if p.name.startswith(".")], line
    return now == new if code else None


def main() -> None:
    folder, off = Path(sys.argv[1]), "off" in sys.argv[2:]
    came: list[bool] = []
    while True:
        there = folder / "one"
        changed = one(there, len(came) + 1, off)
        shutil.rmtree(there)
        if changed is None:
            break
        came.append(changed)
    assert came == sorted(came)  # once it's the new ones, it stays that
    print(came.count(False), came.count(True))


if __name__ == "__main__":
    main()
