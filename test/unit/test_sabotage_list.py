"""Every deliberate breakage still has something to break.

Its name must not match the files that sabotage.py runs. There, a breakage has always
just changed the text that this looks for, so this would take the credit."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).parents[2]


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("sabotage", path)
    assert spec is not None and spec.loader is not None
    sabotage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sabotage)
    return sabotage


def test_every_breakage_still_matches_the_code() -> None:
    sabotage = load(ROOT / "safety-controller" / "sabotage.py")
    items: list[tuple[str, str, str, str]] = sabotage.SABOTAGE
    gone = [
        name for name, file, old, _ in items if old not in (ROOT / file).read_text()
    ]
    assert gone == []
    run = {Path(t).name for _, file, _, _ in items for t in sabotage.tests(ROOT, file)}
    assert run and Path(__file__).name not in run


def test_every_breakage_of_his_mind_matches_it_once() -> None:
    items: list[tuple[str, str, str, str]] = load(ROOT / "agent/sabotage.py").SABOTAGE
    his = ROOT / "src/robin/agent"
    gone = [n for n, file, old, _ in items if (his / file).read_text().count(old) != 1]
    assert gone == [] and len(items) > 100
    assert not Path(__file__).match("test_agent_*.py")  # what that one runs
