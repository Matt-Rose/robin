"""Switches the supply off if the tool dies without doing it. A process of its own.

    python -m bench.guardian PORT

It waits on its input. If that closes before the word "done", the tool was killed. The
bench Pico opens the supply's relay a second after the tool goes quiet, whatever happens
here.
"""

import signal
import subprocess
import sys
import time

import serial

from bench import BenchError
from bench.supply import Supply


class Guardian:
    def __init__(self, port: str) -> None:
        # A session of its own, so that Ctrl-C at the terminal doesn't reach it.
        self._process = subprocess.Popen(
            [sys.executable, "-m", "bench.guardian", port],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            start_new_session=True,
        )
        assert self._process.stdout is not None
        if self._process.stdout.readline().strip() != b"ready":
            raise BenchError("the guardian didn't start")

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    @property
    def pid(self) -> int:
        return self._process.pid

    def done(self) -> None:
        """The supply is off, and has been seen to be."""
        self._process.communicate(b"done\n", timeout=5)


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    print("ready", flush=True)
    if sys.stdin.readline().strip() == "done":
        return 0
    for _ in range(20):
        try:
            with serial.Serial(sys.argv[1], 9600, timeout=0) as port:
                Supply(port, time.sleep).off()
                return 0
        except OSError, BenchError:
            time.sleep(0.25)
    return 1


if __name__ == "__main__":
    sys.exit(main())
