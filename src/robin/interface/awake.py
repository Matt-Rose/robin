"""Keeps this Mac from going to sleep for as long as he runs. Its screen may."""

import os
import subprocess
from collections.abc import Generator, Sequence
from contextlib import contextmanager

# Until this program has ended, however it does: also by a crash, or when it's killed.
COMMAND = "/usr/bin/caffeinate", "-i", "-w"


@contextmanager
def awake(command: Sequence[str] = COMMAND) -> Generator[None]:
    with subprocess.Popen([*command, str(os.getpid())]) as it:
        try:
            yield
        finally:
            it.terminate()
