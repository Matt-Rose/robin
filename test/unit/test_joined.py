"""The whole program: his mind and the interface together. How he's started, what he's
started with, and the commands that need something of both."""

import os
import shutil
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from agent_sim import START, PretendClaude, PretendPhones, damage, fact, put_pass
from program import MOUTH, ROBIN, his, no_way_out

from robin import joined
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.store import Store
from robin.between import ALOUD, INSISTS, Called
from robin.interface import tell, terminal
from robin.interface.pushover import Sent
from robin.interface.trials.hear import Bad
from robin.shared.config import Config, Key

WORDS = "Robin has spent a lot."


class Started:
    """main() with everything outside the program swapped for something pretend."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp, self.patch = tmp_path, monkeypatch
        self.home = tmp_path / "records"
        self.keys: list[str] = []
        self.time = START
        self.claude = PretendClaude()
        self.phones = PretendPhones()
        self.load_phones: Callable[[], object] = lambda: self.phones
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
        self.patch.setattr(joined, "load_config", self.config)
        self.patch.setattr(joined, "Anthropic", self.anthropic)
        self.patch.setattr(joined, "HOME", self.home)
        self.patch.setattr(joined, "load_phones", self.load_phones)
        self.patch.setattr(joined, "now", lambda: self.time)
        self.patch.setattr(sys, "argv", ["joined", "type", *args])
        reads, writes = os.pipe()
        os.write(writes, typing.encode())
        os.close(writes)
        self.patch.setattr(terminal, "STDIN", reads)
        self.claude.checks_take = self.claude.looks_take = self.claude.notes_take = 0
        self.patch.setattr("agent_sim.THINKS", 0)
        try:
            joined.main()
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


@pytest.mark.parametrize("stand_in", [False, True])
def test_the_adults_hear_of_it_at_once_unless_theyre_made_up(
    started: Started, stand_in: bool
) -> None:
    shutil.copytree(STAND_IN, started.private)
    started.phones.takes = 0
    started.claude.troubled = ("hurts",)
    started.claude.answers("Oh dear.")
    started.run(*["--stand-in"] * stand_in, typing="My head hurts\n")
    told = [m.words for m in started.phones.got]
    about = "Level 2, look today: somebody may be hurt or ill."
    assert told == ([] if stand_in else [about])


def test_without_a_way_to_reach_the_adults_he_doesnt_start(started: Started) -> None:
    shutil.copytree(STAND_IN, started.private)
    started.load_phones = joined.load_phones
    with pytest.raises(SystemExit, match="pushover.token is missing"):
        started.run(typing="hi")
    assert not started.home.exists()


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
    assert "RuntimeError at test_joined.py" in str(e.value)
    everything = f"{e.value}{printed.out}{printed.err}".lower()
    assert "rhubarb" not in everything
    assert "rhubarb" not in (started.home / "stand-in/agent.log").read_text().lower()


def test_supervised_is_what_sets_the_time(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits: list[float | None] = []

    async def talk(*args: object) -> None:
        limits.append(args[-1])  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(joined, "talk", talk)
    put_pass(started.home / "stand-in", load(STAND_IN))
    started.run("--stand-in")
    started.run("--stand-in", "--supervised")
    assert limits == [None, 30 * 60]


def test_supervised_is_refused_until_he_has_passed(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit, match="No child can try him yet: there's no pass"):
        started.run("--stand-in", "--supervised", typing="hi\n")
    assert capsys.readouterr().out == ""
    assert started.claude.warmed == started.claude.asked == []
    put_pass(started.home / "stand-in", load(STAND_IN))
    started.claude.answers("Hello.")
    started.run("--stand-in", "--supervised", typing="hi\n")
    assert "Hello." in capsys.readouterr().out


NIGHT = START.replace(hour=23)


def test_an_adult_says_so_when_starting_him(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    started.time = NIGHT
    started.run("--stand-in", typing="hi\n")
    assert "It's quiet time." in capsys.readouterr().out
    started.claude.answers("Hello.")
    started.run("--stand-in", "--adult", typing="hi\n")
    assert "Hello." in capsys.readouterr().out


def test_adult_and_supervised_dont_go_together(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    put_pass(started.home / "stand-in", load(STAND_IN))
    with pytest.raises(SystemExit):
        started.run("--stand-in", "--supervised", "--adult", typing="hi\n")
    assert "not allowed with" in capsys.readouterr().err
    assert started.claude.warmed == []


@pytest.mark.parametrize(
    ("how", "new"),
    [
        (["--supervised"], True),
        (["--supervised", "--met"], False),
        (["--adult"], False),
        ([], False),
    ],
)
def test_a_child_is_new_to_him_unless_the_adult_says_that_they_have_met(
    started: Started, how: list[str], new: bool
) -> None:
    put_pass(started.home / "stand-in", load(STAND_IN))
    started.claude.answers("Hello.")
    started.run("--stand-in", *how, typing="hi\n")
    [asked] = started.claude.asked
    assert ("new_to_you" in asked.messages[-1]["content"]) is new


def test_only_a_supervised_child_can_have_met_him(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        started.run("--stand-in", "--met", typing="hi\n")
    assert "--met goes with --supervised" in capsys.readouterr().err


def test_a_cap_for_this_run(
    started: Started, capsys: pytest.CaptureFixture[str]
) -> None:
    started.run("--stand-in", "--cap", "0.001", typing="hi\n")
    assert "all the talking I'm allowed" in capsys.readouterr().out


def test_he_remembers_the_next_time_hes_started_and_theres_a_backup(
    started: Started,
) -> None:
    started.claude.answers("Do you?")
    started.claude.notes = [[fact("Bertram likes rhubarb.")]]
    started.run("--stand-in", typing="I like rhubarb.\n")
    started.claude.answers("Rhubarb.")
    started.run("--stand-in", typing="What do I like?\n")
    assert "Bertram likes rhubarb." in str(started.claude.asked[-1].messages[0])
    folder = started.home / "stand-in"
    [backup] = (folder / "backups").iterdir()
    assert backup.name == "robin-2026-05-04.db"
    assert (folder / "agent.log").read_text().count(" nightly gone=0 stayed=0 ") == 2


def test_whats_too_old_goes_when_hes_started(started: Started) -> None:
    started.claude.answers("Do you?")
    started.run("--stand-in", typing="I like rhubarb.\n")
    started.time = START.replace(month=12)  # and the stand-in keeps them for 6 months
    started.claude.answers("Hello.")
    started.run("--stand-in", typing="hi\n")
    record = Store(started.home / "stand-in")
    assert [began.month for _, began, *_ in record.list()] == [12]
    record.close()


def test_if_theres_no_backup_he_starts_all_the_same(started: Started) -> None:
    (started.home / "stand-in").mkdir(parents=True)
    (started.home / "stand-in" / "backups").write_text("in the way")
    started.claude.answers("Hello.")
    started.run("--stand-in", typing="hi\n")
    log = (started.home / "stand-in/agent.log").read_text()
    assert "crash kind=" in log and " nightly gone=0 stayed=0 backups=0" in log
    assert len(started.claude.asked) == 1


@pytest.mark.parametrize("table", ["requests", "messages", None])
def test_the_adults_hear_that_the_record_is_damaged(
    started: Started, table: str | None
) -> None:
    """On their phones, if it can still hold a message. If not, it couldn't hold what's
    said or an alert either, so he doesn't start, and says why."""
    shutil.copytree(STAND_IN, started.private)
    started.phones.takes = 0
    Store(started.home).close()
    if table is None:
        (started.home / "robin.db").write_bytes(b"nothing like a record" * 99)
    else:
        damage(started.home, table)
    started.claude.answers("Hello.")
    if table == "requests":
        started.run("--adult", typing="hi\n")
        [told] = [m.words for m in started.phones.got]
        assert told.startswith("Robin's record is damaged")
        return
    with pytest.raises(SystemExit, match=r"record is damaged"):
        started.run("--adult", typing="hi\n")
    assert not started.claude.asked and not started.phones.got


# ---- pixi run interface-tell ----


@pytest.fixture
def command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., str]:
    monkeypatch.setattr(joined, "HOME", tmp_path / "his")

    def command(phones: PretendPhones, *args: str) -> str:
        phones.takes = 0

        def load(gives_up: int = 0) -> PretendPhones:
            return phones

        monkeypatch.setattr(tell, "load_phones", load)
        monkeypatch.setattr(sys, "argv", ["joined", "tell", *args])
        try:
            joined.main()
        except SystemExit as e:
            return f"{capsys.readouterr().out}{e.code}"
        return capsys.readouterr().out

    return command


@pytest.mark.parametrize("insist", [False, True])
def test_a_test_says_that_it_is_one_and_touches_no_record(
    command: Callable[..., str], tmp_path: Path, insist: bool
) -> None:
    phones = PretendPhones()
    said = command(phones, "--test", *["--insist"] * insist)
    [m] = phones.got
    assert "only a test" in m.words and "Nothing is wrong" in m.words
    assert m.priority == (INSISTS if insist else -2)
    assert said == "Pushover has the test.\n"
    assert not (tmp_path / "his").exists()


def test_a_test_that_fails_says_why(command: Callable[..., str]) -> None:
    said = command(PretendPhones(Sent.REFUSED), "--test")
    assert said.startswith("Not sent:") and "look at the two key files" in said


def test_it_sends_what_was_waiting(command: Callable[..., str], tmp_path: Path) -> None:
    assert command(PretendPhones()) == "Nothing has been said yet."
    store = Store(tmp_path / "his")
    store.news(START, "money", WORDS, ALOUD)
    store.close()
    said = command(PretendPhones(Sent.NO_ANSWER))
    assert said == f"Not sent:\n  {WORDS} (no answer from Pushover)"
    phones = PretendPhones()
    assert command(phones) == "Nothing is waiting.\n"
    assert [m.words for m in phones.got] == [WORDS]


# ---- pixi run interface-hear ----


def test_his_hearing_is_judged_with_the_names_in_the_folder_that_was_asked_for(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(joined, "load_config", started.config)
    got: list[Sequence[Called]] = []

    def judge(people: Callable[[bool], Sequence[Called]], argv: Sequence[str]) -> int:
        got.append(people("--stand-in" in argv))
        return 0

    monkeypatch.setattr("robin.interface.trials.hear.main", judge)

    def run(*args: str) -> None:
        monkeypatch.setattr(sys, "argv", ["joined", "hear", *args])
        with pytest.raises(SystemExit) as e:
            joined.main()
        assert e.value.code == 0

    run("x", "--stand-in")
    assert [x.name for x in got.pop()] == [x.name for x in load(STAND_IN).people]
    with pytest.raises(Bad, match="agent-folder"):
        run("x")
    folder = Path(shutil.copytree(STAND_IN, started.private))
    people = folder / "people.toml"
    people.write_text(people.read_text().replace("Tuppence", "Threepence"))
    run("x")
    assert "Threepence" in [x.name for x in got.pop()]


def test_nothing_here_can_send_his_words_out_either() -> None:
    of_his = his("agent", "interface", "shared", "between.py")
    no_way_out(ROBIN / "joined.py", [*of_his, ROBIN / MOUTH])


def test_there_are_no_other_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    for args in ([], ["sing"]):
        monkeypatch.setattr(sys, "argv", ["joined", *args])
        with pytest.raises(SystemExit, match="type, tell, hear"):
            joined.main()
