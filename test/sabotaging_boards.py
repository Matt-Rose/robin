"""Breaks each rule of the two boards and the bench on purpose, one at a time, and
checks that a unit test notices.

    pixi run sabotage            # all of them
    pixi run sabotage lights     # those with "lights" in the name

A test that can't fail proves nothing. This is how two acknowledgement tests were caught
passing for the wrong reason (LESSONS.md). The rules are in sabotage.py in each folder
of COMPONENTS, beside the code that they break.

The test that noticed last time is run first, by itself, and all of that component's
only if it doesn't notice again. Which one it was is in noticed.json, beside each list.
A run writes that, and if it's wrong or missing, the run only takes longer.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from cores import side_by_side

ROOT = Path(__file__).resolve().parent.parent
COMPONENTS = "safety-controller", "head-controller", "bench"

# What is broken, the file, the original text, and its replacement.
type Rule = tuple[str, str, str, str]


@dataclass(frozen=True)
class Component:
    name: str
    rules: list[Rule]
    tests: tuple[str, ...]  # patterns: its own tests, any of which may notice
    only: dict[str, str]  # by file, where just one test file could notice

    @classmethod
    def load(cls, name: str) -> Component:
        spec = importlib.util.spec_from_file_location(name, ROOT / name / "sabotage.py")
        assert spec is not None and spec.loader is not None
        its = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(its)
        return cls(name, its.SABOTAGE, its.TESTS, getattr(its, "ONLY", {}))

    @property
    def kept(self) -> Path:
        return ROOT / self.name / "noticed.json"

    def noticed_last_time(self) -> dict[str, str]:
        return json.loads(self.kept.read_text()) if self.kept.exists() else {}

    def keep(self, now: dict[str, str]) -> None:
        names = {rule[0] for rule in self.rules}
        all_of_them = {**self.noticed_last_time(), **now}
        kept = {k: v for k, v in sorted(all_of_them.items()) if k in names}
        self.kept.write_text(json.dumps(kept, indent=1) + "\n")

    def tests_of(self, root: Path, file: str) -> list[str]:
        """From the root, as pytest will name them."""
        if file in self.only:
            return [f"test/unit/{self.only[file]}"]
        found = (sorted((root / "test/unit").glob(p)) for p in self.tests)
        return [f"test/unit/{f.name}" for some in found for f in some]


def snapshot(base: Path) -> None:
    """One copy at the start, so that editing meanwhile can't change the answers.
    `build` goes too, dates and all. Then only what a sabotage touches is compiled
    again, because the edited file is newer."""
    rest = shutil.ignore_patterns("emulator", "runs", "raw", "__pycache__")

    def skip(folder: str, names: list[str]) -> set[str]:
        big = {"build"} if Path(folder).name == "firmware" else set[str]()
        return rest(folder, names) | big & {*names}

    for folder in ("src", "test", "hygiene", *COMPONENTS):
        shutil.copytree(ROOT / folder, base / folder, ignore=skip)
    shutil.copy(ROOT / "pyproject.toml", base)


def noticed(copy: Path, tests: list[str]) -> tuple[str | None, str]:
    """The first of these tests to fail, or none. If they never ran, why not."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-x", "-p", "no:cacheprovider", *tests],
        cwd=copy,
        env={**os.environ, "PYTHONPATH": str(copy / "src")},
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return None, ""
    for line in result.stdout.splitlines():
        if line.startswith("FAILED "):
            name = line.removeprefix("FAILED ").split(" - ")[0].split("[")[0]
            return name.removeprefix("test/unit/"), ""
    # A compile error or an import error isn't a test noticing.
    last = (result.stdout + result.stderr).strip().splitlines()[-1:]
    return None, f"exit {result.returncode}, {last}"


def attempt(
    base: Path, component: Component, rule: Rule | None, last: str | None = None
) -> tuple[bool, str]:
    """Did a test notice? Which, or what went wrong. No rule: nothing is broken."""
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "copy"
        shutil.copytree(base, copy)
        file = ""
        if rule is not None:
            _, file, old, new = rule
            text = (copy / file).read_text()
            if text.count(old) != 1:
                return False, f"OUT OF DATE: {text.count(old)} times in the code"
            (copy / file).write_text(text.replace(old, new))
        if last and (copy / "test/unit" / last.split("::")[0]).exists():
            again, _ = noticed(copy, [f"test/unit/{last}"])
            if again:
                return True, again
        test, why = noticed(copy, component.tests_of(copy, file))
    if test:
        return True, test
    return False, f"BROKEN: {why}" if why else "SURVIVED: no test noticed"


def main(wanted: str = "") -> int:
    components = [Component.load(name) for name in COMPONENTS]
    chosen = [(c, r) for c in components for r in c.rules if wanted in r[0]]
    # Unbroken, each has to pass its tests, or the rest means nothing.
    unbroken = [(c, None) for c in components if any(c is x for x, _ in chosen)]
    last = {c.name: c.noticed_last_time() for c in components}
    caught = 0
    bad = list[str]()
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch) / "base"
        snapshot(base)

        def one(job: tuple[Component, Rule | None]) -> tuple[bool, str]:
            component, rule = job
            before = last[component.name].get(rule[0]) if rule else None
            return attempt(base, component, rule, before)

        now: dict[str, dict[str, str]] = {c.name: {} for c in components}
        jobs = [*unbroken, *chosen]
        for (component, rule), (ok, said) in zip(
            jobs, side_by_side(one, jobs), strict=True
        ):
            if rule is None:
                if "SURVIVED" not in said:
                    bad.append(f"{component.name}: {said}")
                continue
            if ok:
                caught += 1
                now[component.name][rule[0]] = said
            said = said.split("::")[-1]
            print(f"{'caught ' if ok else 'MISSED '} {rule[0]:34} {said}", flush=True)
    for component in components:
        component.keep(now[component.name])
    print(f"{caught} of {len(chosen)} caught")
    if bad:
        print(f"MEANS NOTHING: the tests fail with nothing broken. {bad}")
        return 1
    return 0 if caught == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
