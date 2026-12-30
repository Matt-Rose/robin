"""Runs one of the real programs on an emulated board, and tries checks of what its pins
did, for emulate.py in each emulator/ folder. Those say what goes in, and what has to
come out.

With `broken`, it also builds copies of the program with one mistake each, to show that
the checks notice. They need arm-none-eabi-gcc, and Node 22.18 or later.
"""

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

# Node's packages, the emulator among them, are in one of the folders, for all of them.
NODE = Path(__file__).resolve().parents[1] / "safety-controller" / "emulator"

type Seen = dict[str, Any]
type Checks = Mapping[str, Callable[[Seen], None]]
type Mistake = tuple[str, str, str]  # its name, the text, and what to put there


class Emulator:
    """In `here` are a CMakeLists.txt that builds `emulated` and whatever is in
    build/broken, and `script`, the board's surroundings."""

    def __init__(self, here: Path, script: str, timeout: float = 300) -> None:
        self._here, self._script, self._timeout = here, here / script, timeout
        self._build = here / "build"

    def build(self, broken: Mapping[str, str] | None = None) -> None:
        broken = broken or {}
        folder = self._build / "broken"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.cpp"):
            if old.stem not in broken:
                old.unlink()
        for name, text in broken.items():
            path = folder / f"{name}.cpp"
            if not path.exists() or path.read_text() != text:
                path.write_text(text)
        make = ["-B", self._build, "-G", "Ninja", "-S", self._here]
        for command in (make, ["--build", self._build]):
            subprocess.run(["cmake", *command], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["npm", "ci", "--silent"], cwd=NODE, check=True)

    def run(self, given: object, *more: str, program: str = "emulated") -> Seen:
        """What its pins did, given this."""
        bootrom = self._build / "_deps" / "rp2040js-src" / "demo" / "bootrom.ts"
        binary = self._build / f"{program}.bin"
        with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
            json.dump(given, file)
            file.flush()
            done = subprocess.run(
                ["node", self._script, binary, bootrom, file.name, *more],
                check=True,
                capture_output=True,
                text=True,
                timeout=self._timeout,
            )
        return json.loads(done.stdout)


def failures(seen: Seen, checks: Checks) -> dict[str, str]:
    """Which checks fail, and why."""
    found: dict[str, str] = {}
    for name, check in checks.items():
        try:
            check(seen)
        except Exception as e:  # nonsense in what it said is a failure too
            found[name] = str(e).splitlines()[0] if str(e) else "failed"
    return found


def report(seen: Seen, checks: Checks) -> bool:
    found = failures(seen, checks)
    for name in checks:
        why = found.get(name)
        print(f"FAIL  {name}: {why}" if why else f"PASS  {name}")
    return not found


def with_mistakes(main: Path, mistakes: Sequence[Mistake]) -> dict[str, str]:
    """The program's text with each of them in it, by name."""
    text = main.read_text()
    found: dict[str, str] = {}
    for name, old, new in mistakes:
        assert text.count(old) == 1, f"{name}: {text.count(old)} places to break"
        found[name] = text.replace(old, new)
    return found


def sabotage(names: Sequence[str], attempt: Callable[[str], dict[str, str]]) -> bool:
    """Does each broken program fail a check? `attempt` says which it fails."""

    def one(name: str) -> dict[str, str]:
        try:
            return attempt(name)
        except subprocess.SubprocessError as e:
            return {"BROKEN": str(e)}

    caught = 0
    with ThreadPoolExecutor(6) as pool:
        for name, found in zip(names, pool.map(one, names), strict=True):
            good = bool(found) and "BROKEN" not in found
            caught += good
            why = ": ".join(next(iter(found.items()))) if found else ""
            print(f"{'caught' if good else 'MISSED'}  {name:26} {why}")
    print(f"{caught} of {len(names)} caught")
    return caught == len(names)
