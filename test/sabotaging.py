"""Breaks each rule of one side of the Mac's program on purpose, and checks that one of
that side's own tests notices. The lists are in agent/sabotage.py and
interface/sabotage.py.

Each breakage is tried in a copy of its own, in which the other side isn't there at all.
The rules of joined.py, which needs both, are tried in a whole one, and its own tests
come first.

**The test that noticed last time is run first, by itself.** If it notices again, that's
the answer, and the rest needn't run. If it doesn't, all of that side's tests do. So a
rule is never tried on fewer than it would have been, and most take seconds. Which test
that was is in noticed.json, beside each list. A run writes it, and nobody has to: if
it's wrong, or it isn't there, the run only takes longer.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from cores import side_by_side

ROOT = Path(__file__).resolve().parent.parent
SIDES = "agent", "interface"
JOINED = "joined.py"
SHAPE = "safety-controller/core/config.hpp"
# These take a minute or two each, so when all of a side's tests run, they're the last.
SLOW = "silence", "trouble", "judge"

# What is broken, the file from src/robin, the original text, and its replacement.
type Rule = tuple[str, str, str, str]


def _tests(copy: Path, side: str, file: str) -> list[str]:
    """All of that side's, the likeliest first."""
    found = [*(copy / "test/unit").glob(f"test_{side}_*.py")]
    if file == JOINED:
        found += (copy / "test/unit").glob("test_joined*.py")
    likely = "joined" if file == JOINED else Path(file).stem

    def when(path: Path) -> tuple[bool, bool, str]:
        return likely not in path.stem, any(x in path.stem for x in SLOW), path.name

    return [f"test/unit/{x.name}" for x in sorted(found, key=when)]


def _noticed(scratch: Path, copy: Path, tests: Sequence[str]) -> tuple[str | None, str]:
    """The first of these to fail, or none. And if none of them even ran, why not."""
    # An empty home: whatever is broken, it can't find a key and spend money. And what
    # the tests write goes when this does, or some hundreds of runs would fill the disk.
    home = scratch / "home"
    home.mkdir(exist_ok=True)
    here = {"PYTHONPATH": str(copy / "src"), "HOME": str(home)}
    how = "-x", "-p", "no:cacheprovider", f"--basetemp={scratch / 'written'}"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *how, *tests],
        cwd=copy,
        env={**os.environ, **here},
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return None, ""
    for line in result.stdout.splitlines():
        if line.startswith("FAILED "):
            name = line.removeprefix("FAILED ").split(" - ")[0].split("[")[0]
            return name.removeprefix("test/unit/"), ""
    # An import error isn't a test noticing.
    said = (result.stdout + result.stderr).splitlines() or ["nothing at all"]
    return None, next((x for x in said if x.startswith("E ")), said[-1]).strip()


def attempt(base: Path, side: str, rule: Rule, last: str | None) -> tuple[bool, str]:
    """Did a test notice? Which, or what went wrong."""
    _, file, old, new = rule
    with tempfile.TemporaryDirectory() as folder:
        scratch, copy = Path(folder), Path(folder) / "copy"
        shutil.copytree(base, copy)
        target = copy / "src/robin" / file
        text = target.read_text()
        if text.count(old) != 1:
            return False, f"OUT OF DATE: {text.count(old)} times in the code"
        target.write_text(text.replace(old, new))
        if last and (copy / "test/unit" / last.split("::")[0]).exists():
            again, _ = _noticed(scratch, copy, [f"test/unit/{last}"])
            if again:
                return True, again
        test, why = _noticed(scratch, copy, _tests(copy, side, file))
    if test:
        return True, test
    broken = f"BROKEN: the tests never ran: {why}"
    return False, broken if why else "SURVIVED: no test noticed"


def snapshot(base: Path, side: str | None) -> None:
    """One copy at the start, so that editing meanwhile can't change the answers. With
    a side, there's nothing of the other in it."""
    # ROS 2 is in interface/way/.pixi, and is 3 GB.
    skip = shutil.ignore_patterns("runs", "__pycache__", ".pixi")
    for folder in ("src", "test", *SIDES):
        shutil.copytree(ROOT / folder, base / folder, ignore=skip)
    shutil.copy(ROOT / "pyproject.toml", base)
    # His measurements, which body/shape.py reads.
    (base / SHAPE).parent.mkdir(parents=True)
    shutil.copy(ROOT / SHAPE, base / SHAPE)
    if side is None:
        return
    [other] = {*SIDES} - {side}
    shutil.rmtree(base / other)
    shutil.rmtree(base / "src/robin" / other)
    (base / "src/robin" / JOINED).unlink()
    unit = base / "test/unit"
    for path in (*unit.glob(f"test_{other}_*"), *unit.glob("test_joined*")):
        path.unlink()
    for path in base.glob(f"test/{other}_*"):
        path.unlink()


def run(side: str, rules: Sequence[Rule], wanted: str = "") -> int:
    """Those with that in their name or their file's path. 0, if each was noticed."""
    kept = ROOT / side / "noticed.json"
    last: dict[str, str] = json.loads(kept.read_text()) if kept.exists() else {}
    chosen = [r for r in rules if wanted in r[0] or wanted in r[1]]
    good = 0
    now: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as folder:
        alone, whole = Path(folder) / "alone", Path(folder) / "whole"
        snapshot(alone, side)
        snapshot(whole, None)

        def one(rule: Rule) -> tuple[bool, str]:
            base = whole if rule[1] == JOINED else alone
            return attempt(base, side, rule, last.get(rule[0]))

        # These break nothing. If the tests fail anyway, the rest means nothing.
        files = {JOINED if r[1] == JOINED else "between.py" for r in chosen}
        nothing = [_nothing(f) for f in sorted(files)]
        every = [*nothing, *chosen]
        for rule, (ok, said) in zip(every, side_by_side(one, every), strict=True):
            if rule in nothing:
                ok = said.startswith("SURVIVED")
                said = "as it should be" if ok else f"tests fail: {said}"
            elif ok:
                now[rule[0]] = said
            good += ok
            said = said.split("::")[-1]
            print(f"{'good' if ok else 'BAD '} {rule[0]:34} {said}", flush=True)
    print(f"{good} of {len(every)} good")
    names = {r[0] for r in rules}
    remembered = {k: v for k, v in sorted({**last, **now}.items()) if k in names}
    kept.write_text(json.dumps(remembered, indent=1, ensure_ascii=False) + "\n")
    return 0 if good == len(every) else 1


def _nothing(file: str) -> Rule:
    line = "from collections.abc import "
    return "nothing", file, line, line


def main(side: str, rules: Sequence[Rule]) -> None:
    sys.exit(run(side, rules, sys.argv[1] if len(sys.argv) > 1 else ""))
