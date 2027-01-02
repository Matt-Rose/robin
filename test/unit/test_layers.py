"""His mind and the interface never import each other. What crosses is in between.py,
which imports neither, and only joined.py may put the two together. So each side can be
changed, and tested, by somebody who has never opened the other.

The same goes for their tests, and for whatever else is in this repository."""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest
from program import ROBIN, ROOT, everything, imports, named

MIND, INTERFACE, JOINED = "robin.agent", "robin.interface", "robin.joined"
JOINS = {
    ROBIN / "joined.py",
    ROOT / "test/joined_sim.py",
    ROOT / "test/joined_delay.py",
    ROOT / "test/whole_drive.py",
    ROOT / "test/whole_him.py",
    ROOT / "test/whole_over.py",
    ROOT / "test/whole_real.py",
    ROOT / "test/whole_visitor.py",
    ROOT / "test/unit/test_joined.py",
    ROOT / "test/unit/test_joined_lesson.py",
    ROOT / "test/unit/test_joined_life.py",
    ROOT / "test/unit/test_joined_start.py",
    ROOT / "test/unit/test_joined_trip.py",
    ROOT / "test/unit/test_joined_wrong.py",
}
NOT_OURS = {".pixi", ".git", ".claude", ".venv", "node_modules", "build", "dist"}


def _inside(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def reaches(path: Path) -> set[str]:
    """Which of the three it gets at: by an import anywhere in it, or by the name of a
    module in a string, which is how some things in Python take one."""
    found = imports(path)
    for node in ast.walk(ast.parse(path.read_text())):
        match node:
            case ast.Constant(value=str(text)) if len(text.split()) == 1:
                found.add(text)
            case _:
                pass
    return {x for x in (MIND, INTERFACE, JOINED) for m in found if _inside(m, x)}


def _all() -> Iterator[Path]:
    for path in sorted(ROOT.glob("**/*.py")):
        if not NOT_OURS & {*path.relative_to(ROOT).parts}:
            yield path


ALL = list(_all())


def of(side: str) -> list[Path]:
    """Everything of one side's: "agent" or "interface"."""
    tests = [p for p in ALL if p.name.startswith((f"{side}_", f"test_{side}_"))]
    return [*everything(side), *(p for p in ALL if p.parent == ROOT / side), *tests]


def test_there_are_two_sides_to_look_at() -> None:
    mind, interface = ({p.name for p in of(x)} for x in ("agent", "interface"))
    assert {"mind.py", "him.py", "agent_sim.py", "test_agent_mind.py"} <= mind
    assert {"say.py", "voices.py", "interface_sim.py", "test_interface_tell.py"} <= (
        interface
    )
    assert not mind & interface - {"__init__.py", "sabotage.py"}


@pytest.mark.parametrize("path", of("agent"), ids=lambda p: p.name)
def test_nothing_of_the_minds_reaches_the_interface(path: Path) -> None:
    assert reaches(path) <= {MIND}


@pytest.mark.parametrize("path", of("interface"), ids=lambda p: p.name)
def test_nothing_of_the_interfaces_reaches_the_mind(path: Path) -> None:
    assert reaches(path) <= {INTERFACE}


@pytest.mark.parametrize("path", everything("shared", "between.py"), ids=named)
def test_what_they_share_reaches_neither(path: Path) -> None:
    assert reaches(path) == set()


def test_what_crosses_is_only_values() -> None:
    allowed = {"collections.abc", "dataclasses", "datetime", "enum", "typing"}
    assert imports(ROBIN / "between.py") <= allowed


def test_only_one_file_joins_them() -> None:
    both = {p for p in ALL if JOINED in (r := reaches(p)) or {MIND, INTERFACE} <= r}
    assert both - {Path(__file__)} == JOINS


@pytest.mark.parametrize(
    "text",
    [
        "import robin.interface",
        "import robin.interface.say as x",
        "from robin import interface",
        "from robin.interface import say",
        "from robin.interface.say import Say",
        "def f():\n    from robin.interface.trials import hear",
        "if False:\n    import json, robin.interface.voice",
        "import_module('robin.interface.say')",
        "patch('robin.interface.tell.main', None)",
    ],
)
def test_these_tests_would_notice(tmp_path: Path, text: str) -> None:
    path = tmp_path / "x.py"
    path.write_text(text)
    assert reaches(path) == {INTERFACE}
    path.write_text(text.replace("interface", "agent"))
    assert reaches(path) <= {MIND}
    path.write_text(text.replace("interface.", "body.").replace("interface", "body"))
    assert reaches(path) == set()


def test_and_theyd_notice_one_thats_relative(tmp_path: Path) -> None:
    path = tmp_path / "x.py"
    path.write_text("from ..interface import say")
    with pytest.raises(AssertionError, match="say it in full"):
        reaches(path)
