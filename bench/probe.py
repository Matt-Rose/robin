"""The debug probe on the safety Pico, on the bench only: it halts it, loads it, and
says what's loaded. It runs Raspberry Pi's own OpenOCD: release 0.12.0 of the ordinary
one doesn't know the Pico 2."""

import subprocess
from collections.abc import Callable
from pathlib import Path

from bench import BenchError

WATCHDOG = "0x400d8000"  # its control register on the RP2350. Writing 0 turns it off
DONE, DIFFERS = "bench: that went well", "bench: something else is loaded"


def openocd(words: list[str]) -> subprocess.Popen[str]:
    try:
        return subprocess.Popen(
            ["openocd", *words],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except FileNotFoundError:
        raise BenchError(
            "OpenOCD isn't installed. It must be Raspberry Pi's own: bench/README.md"
        ) from None


class Job:
    """OpenOCD at work. Go on talking to the bench Pico meanwhile: after a second's
    silence it cuts the power, and holds the safety Pico in reset, out of reach."""

    def __init__(self, process: subprocess.Popen[str]) -> None:
        self._process = process
        self.said = ""

    def finished(self) -> bool:
        if self._process.poll() is None:
            return False
        if not self.said and self._process.stdout:
            self.said = self._process.stdout.read()
        if self._process.returncode or DONE not in self.said:
            last = (self.said.strip().splitlines() or ["it said nothing"])[-1]
            raise BenchError(f"the debug probe failed: {last}")
        return True

    @property
    def differs(self) -> bool:
        return DIFFERS in self.said


class Probe:
    """serial: which probe, if more than one is plugged in."""

    def __init__(
        self,
        serial: str = "",
        start: Callable[[list[str]], subprocess.Popen[str]] = openocd,
    ) -> None:
        self._serial, self._start = serial, start

    def _run(self, *steps: str) -> Job:
        words = ["-f", "interface/cmsis-dap.cfg"]
        if self._serial:
            words += ["-c", f"adapter serial {self._serial}"]
        words += ["-f", "target/rp2350.cfg", "-c", "adapter speed 5000"]
        for step in ("init", *steps, f"echo {{{DONE}}}", "shutdown"):
            words += ["-c", step]
        return Job(self._start(words))

    def halt(self) -> Job:
        """As if its program had crashed: the watchdog restarts it 50 ms later. This
        stays until then, because leaving might set it going again."""
        return self._run("halt", "sleep 100")

    def load(self, elf: Path) -> Job:
        """The watchdog goes off first, or it would restart the Pico halfway through."""
        return self._run(f"mww {WATCHDOG} 0", f"program {{{elf}}} verify reset")

    def compare(self, elf: Path) -> Job:
        """Whether something else is loaded. It restarts the safety Pico to find out."""
        return self._run(
            f"mww {WATCHDOG} 0",
            "halt",
            f"if {{[catch {{verify_image {{{elf}}}}}]}} {{echo {{{DIFFERS}}}}}",
            "reset run",
        )
