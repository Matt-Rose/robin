"""The commands themselves: how he's started, what he's started with, and reading back
what was said."""

import asyncio
import os
import shutil
import stat
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from agent_sim import PretendClaude, World, fails

from robin.agent import folder as folder_command, main, read
from robin.agent.config import Config, Key
from robin.agent.prompts import STAND_IN
from robin.agent.store import Store


class Started:
    """main() with everything outside the program swapped for something pretend."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp, self.patch = tmp_path, monkeypatch
        self.home = tmp_path / "records"
        self.keys: list[str] = []
        self.claude = PretendClaude()
        self.private = tmp_path / "private"
        for name in ("his", "testing"):
            (tmp_path / name).write_text(f"sk-{name}")
            (tmp_path / name).chmod(0o600)

    def config(self) -> Config:
        return Config(self.private, self.tmp / "his", self.tmp / "testing")

    def anthropic(self, key: Key) -> PretendClaude:
        self.keys.append(key.reveal())
        return self.claude

    def run(self, *args: str, typing: str = "") -> None:
        self.patch.setattr(main, "load_config", self.config)
        self.patch.setattr(main, "Anthropic", self.anthropic)
        self.patch.setattr(main, "HOME", self.home)
        self.patch.setattr(sys, "argv", ["agent-type", *args])
        reads, writes = os.pipe()
        os.write(writes, typing.encode())
        os.close(writes)
        self.patch.setattr(main, "STDIN", reads)
        self.claude.checks_take = 0
        self.patch.setattr("agent_sim.THINKS", 0)
        try:
            main.main()
        finally:
            os.close(reads)


@pytest.fixture
def started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Started:
    return Started(tmp_path, monkeypatch)


def test_the_stand_in_uses_the_testing_key_and_a_record_of_its_own(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    started.claude.answers("[curious] Hello.")
    started.run("--stand-in", typing="hi\n")
    assert started.keys == ["sk-testing"]
    assert "[curious] Hello." in capsys.readouterr().out
    assert (started.home / "stand-in" / "robin.db").exists()
    assert not (started.home / "robin.db").exists()


def test_the_real_one_uses_his_own_key(started: Started) -> None:
    shutil.copytree(STAND_IN, started.private)
    started.claude.answers("Hello.")
    started.run(typing="hi")
    assert started.keys == ["sk-his"]
    assert (started.home / "robin.db").exists()


def test_a_private_folder_that_wont_load_stops_him_and_theres_nothing_instead(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    started.private.mkdir()
    with pytest.raises(SystemExit) as e:
        started.run(typing="hi")
    assert "layout.toml: it's missing" in str(e.value)
    assert capsys.readouterr().out == "" and not started.home.exists()
    assert started.keys == []


def test_a_key_that_others_can_read_stops_him(started: Started) -> None:
    (started.tmp / "testing").chmod(0o644)
    with pytest.raises(SystemExit, match="chmod 600"):
        started.run("--stand-in", typing="hi")


def test_a_fault_is_told_without_anybodys_words(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    def break_down(asked: dict[str, object]) -> str:
        raise RuntimeError(f"rhubarb {asked}")

    started.claude.judge = break_down
    started.claude.answers("Rhubarb.")
    with pytest.raises(SystemExit) as e:
        started.run("--stand-in", typing="I like rhubarb\n")
    printed = capsys.readouterr()
    assert "RuntimeError at test_agent_commands.py" in str(e.value)
    everything = f"{e.value}{printed.out}{printed.err}".lower()
    assert "rhubarb" not in everything
    assert "rhubarb" not in (started.home / "stand-in/agent.log").read_text().lower()


def test_supervised_is_what_sets_the_time(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits: list[float | None] = []

    async def talk(*args: object) -> None:
        limits.append(args[-1])  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(main, "talk", talk)
    started.run("--stand-in")
    started.run("--stand-in", "--supervised")
    assert limits == [None, 30 * 60]


def test_a_cap_for_this_run(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    started.run("--stand-in", "--cap", "0.001", typing="hi\n")
    assert "all the talking I'm allowed" in capsys.readouterr().out


def test_lines_come_as_they_are_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    reads, writes = os.pipe()
    os.write(writes, "one\n\ntwo \N{SNOWMAN}\n".encode() + b"\xff")
    os.close(writes)
    monkeypatch.setattr(main, "STDIN", reads)

    async def all_of_them() -> list[str]:
        return [line async for line in main.typed()]

    lines = asyncio.run(all_of_them())
    assert lines == ["one", "", "two \N{SNOWMAN}", "\N{REPLACEMENT CHARACTER}"]


# ---- reading it back ----


def said(folder: Path) -> None:
    w = World(folder, supervised=True)
    w.claude.answers("[curious] A snail? It's horrid. Bye.")
    w.claude.judge = fails("horrid")
    w.talk("I found a \x1b[31msnail", "goodbye")
    w.close()


def test_a_conversation_reads_back_with_what_was_stopped(tmp_path: Path) -> None:
    said(tmp_path)
    store = Store(tmp_path)
    c = store.read(1)
    store.close()
    assert c is not None
    text = read.show(c)
    assert "supervised, claude-sonnet-5-6" in text
    assert "heard: I found a  [31msnail" in text  # and nothing for the terminal to obey
    assert "robin: [curious] A snail?" in text
    assert "not said (unfit): It's horrid." in text
    assert "not said (dropped): Bye." in text
    assert "robin: Goodbye. It was nice to talk." in text


@pytest.fixture
def ask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., str]:
    monkeypatch.setattr(read, "HOME", tmp_path)

    def ask(command: Callable[[], None], *args: str) -> str:
        monkeypatch.setattr(sys, "argv", ["command", *args])
        try:
            command()
        except SystemExit as e:
            return f"{capsys.readouterr().out}{e.code}"
        return capsys.readouterr().out

    return ask


def test_agent_read(tmp_path: Path, ask: Callable[..., str]) -> None:
    assert ask(read.main) == "Nothing has been said yet."
    said(tmp_path)
    said(tmp_path)
    assert ask(read.main).startswith("Conversation 2,")
    assert ask(read.main, "1").startswith("Conversation 1,")
    assert ask(read.main, "--list").count("2 turns") == 2
    assert "no conversation with that number" in ask(read.main, "9")
    assert ask(read.main, "--stand-in") == "Nothing has been said yet."


def test_agent_folder(tmp_path: Path, ask: Callable[..., str]) -> None:
    good = ask(folder_command.main, str(STAND_IN))
    assert good == "It can be used. Its layout is version 1.\n"
    bad = ask(folder_command.main, str(tmp_path))
    assert "lines.toml: it's missing\nIt can't be used: 7 problems." in bad


def test_the_record_is_for_its_owner_only(tmp_path: Path) -> None:
    store = Store(tmp_path / "new" / "folder")
    store.close()
    made = tmp_path / "new" / "folder"
    assert stat.S_IMODE(made.stat().st_mode) == 0o700
    assert stat.S_IMODE((made / "robin.db").stat().st_mode) == 0o600


def test_spending_is_counted_by_the_day_and_the_month(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.store.spend(w.now(), 0.5)
    w.store.settle(w.store.spend(w.now(), 9.0), 0.25)
    assert w.store.spent("2026-05-04") == w.store.spent("2026-05") == 0.75
    assert w.store.spent("2026-06") == 0
    w.close()
