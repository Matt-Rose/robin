"""The commands that the documents promise for the interface can be run."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[2]
NOT_YET = {"interface-pages"}  # order 58 brings it


def test_every_command_of_the_interface_that_is_written_about_is_there() -> None:
    pixi = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["pixi"]
    there = set(pixi.get("tasks", {}))
    for feature in pixi["feature"].values():
        there |= set(feature.get("tasks", {}))
    papers = ("CLAUDE.md", "interface/README.md")
    text = "".join((ROOT / p).read_text() for p in papers)
    told = set(re.findall(r"pixi run (interface-[a-z-]*[a-z])", text))
    assert "interface-lens" in told
    assert told - there <= NOT_YET
    assert not NOT_YET & there, "it's here now: take it off the list"
