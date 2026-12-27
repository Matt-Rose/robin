"""The commands themselves: how he's started, what he's started with, and reading back
what was said."""

import asyncio
import os
import shutil
import sqlite3
import stat
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from agent_sim import (
    START,
    PretendClaude,
    PretendPhones,
    World,
    damage,
    fact,
    fails,
    passes,
    put_pass,
    uses,
)

from robin.agent import (
    folder as folder_command,
    forget as forget_command,
    main,
    read,
    store,
)
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.store import OVER, Store
from robin.between import CERTAIN, PERSON, Speaker
from robin.shared.config import CONFIG, BadConfig, Config, Key, load_config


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
        self.patch.setattr(main, "load_config", self.config)
        self.patch.setattr(main, "Anthropic", self.anthropic)
        self.patch.setattr(main, "HOME", self.home)
        self.patch.setattr(main, "load_phones", self.load_phones)
        self.patch.setattr(main, "now", lambda: self.time)
        self.patch.setattr(sys, "argv", ["agent-type", *args])
        reads, writes = os.pipe()
        os.write(writes, typing.encode())
        os.close(writes)
        self.patch.setattr(main, "STDIN", reads)
        self.claude.checks_take = self.claude.looks_take = self.claude.notes_take = 0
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
    started.load_phones = main.load_phones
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


def test_lines_come_as_they_are_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    reads, writes = os.pipe()
    os.write(writes, "one\n\ntwo \N{SNOWMAN}\n".encode() + b"\xff")
    os.close(writes)
    monkeypatch.setattr(main, "STDIN", reads)

    async def all_of_them() -> list[str]:
        return [said.words async for said in main.typed(Speaker(PERSON, CERTAIN))]

    lines = asyncio.run(all_of_them())
    assert lines == ["one", "", "two \N{SNOWMAN}", "\N{REPLACEMENT CHARACTER}"]


# ---- reading it back ----


def said(folder: Path) -> None:
    w = World(folder, supervised=True)
    w.claude.answers("[curious] A snail? It's horrid. Bye.")
    w.claude.judge = fails("horrid")
    w.claude.notes = [[fact("Bertram found a \x1b[31msnail.")]]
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
    monkeypatch.setattr(forget_command, "HOME", tmp_path)

    def ask(command: Callable[[], None], *args: str) -> str:
        monkeypatch.setattr(sys, "argv", ["command", *args])
        try:
            command()
        except SystemExit as e:
            return f"{capsys.readouterr().out}{e.code}"
        return capsys.readouterr().out

    return ask


def test_no_test_can_find_a_real_key_or_record(nobody_home: Path) -> None:
    """One did, on 26 Dec 2026: with a refusal broken on purpose, a test started a real
    run, and it paid."""
    assert CONFIG.expanduser() == nobody_home / ".config/robin/agent.toml"
    assert store.HOME.expanduser().is_relative_to(nobody_home)
    with pytest.raises(BadConfig):
        load_config()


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


def test_agent_forget(
    tmp_path: Path, ask: Callable[..., str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Clock:
        time = START

        @classmethod
        def now(cls) -> datetime:
            return cls.time

    monkeypatch.setattr(forget_command, "datetime", Clock)
    forget = forget_command.main
    assert ask(forget) == "Nothing has been said yet."
    w = World(tmp_path)
    w.claude.answers(uses("ask_to_forget", what="the rhubarb"))
    w.claude.answers("A grown-up will decide.")
    w.claude.notes = [[fact("Bertram likes rhubarb."), fact("Bertram likes jam.")]]
    w.talk("I like rhubarb and jam. Forget the rhubarb.")
    w.close()
    request = "Asked to forget, request 1, 04 May 2026, conversation 1: the rhubarb\n"
    assert ask(forget) == ask(read.main).partition("Conv")[0] == request
    remembered = ask(read.main, "--notes")
    assert "    1  Bertram likes rhubarb.  (04 May 2026, conversation 1; " in remembered
    assert "What he remembers of it:\n    1  Bertram likes rhub" in ask(read.main)
    assert ask(forget, "--note", "9") == "There's no note with that number."
    assert ask(forget, "--keep", "9") == "There's no note with that number."
    assert ask(forget, "--keep", "2").startswith("Kept")
    gone = ask(forget, "--note", "1")
    assert gone.startswith("Deleted.") and "the last of them goes on 18 May." in gone
    assert "Backups that were made before this still have it" in gone
    assert "No more notes" not in gone  # they'd been taken
    assert "that's in the later conversation, and stays" in gone
    assert "rhubarb" not in ask(read.main, "--notes").partition("\n")[2]
    assert ask(forget, "--settled", "1").startswith("Settled. Nothing was deleted")
    assert ask(forget) == "Nobody has asked him to forget anything.\n"
    assert "no request like that" in ask(forget, "--settled", "1")
    assert "may not be over yet" in ask(forget, "1")
    Clock.time = START + OVER
    assert "no conversation with that number" in ask(forget, "9")
    assert ask(forget, "1").startswith("Deleted.")
    assert "no conversation with that number" in ask(forget, "1")
    assert ask(read.main, "--notes") == "He remembers nothing yet.\n"
    assert "Nothing has been said yet." in ask(forget, "--stand-in")


def test_deleting_a_note_says_that_there_wont_be_more(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    w = World(tmp_path)
    rhubarb = {**fact("Bertram likes rhubarb."), "said_by": "Bertram"}
    w.claude.answers(uses("remember", **rhubarb))
    w.claude.answers("I'll remember.")
    w.type("Remember that I like rhubarb")  # and the program stopped there
    w.close()
    gone = ask(forget_command.main, "--note", "1")
    assert gone.startswith("Deleted. No more notes will be taken of conversation 1,")


def test_by_hand_it_says_what_couldnt_be_done(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    said(tmp_path / "stand-in")
    (tmp_path / "stand-in" / "backups").write_text("in the way")
    done = ask(forget_command.main, "--nightly", "--stand-in")
    assert "are gone." in done and "But not all of it could be done: " in done


def test_the_nightly_job_by_hand(
    tmp_path: Path, ask: Callable[..., str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "stand-in"
    w = World(folder)
    w.claude.troubled = ("hurts",)
    w.claude.answers("Oh dear.")
    w.type("It hurts")
    w.close()
    done = ask(forget_command.main, "--nightly", "--stand-in")  # months later
    assert "0 conversations" in done and " 1 stayed, because an adult hasn't" in done
    assert "There are 1 backups" in done
    assert ", not read yet" in ask(read.main, "--stand-in", "--list")
    ask(read.main, "--stand-in")
    assert ", not read yet" not in ask(read.main, "--stand-in", "--list")
    done = ask(forget_command.main, "--nightly", "--stand-in")
    assert done.startswith("1 conversations")


def test_without_the_private_folder_nothing_is_deleted(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    said(tmp_path)
    assert "Nothing was done: " in ask(forget_command.main, "--nightly")
    assert not (tmp_path / "backups").exists()


def test_agent_read(tmp_path: Path, ask: Callable[..., str]) -> None:
    assert ask(read.main) == "Nothing has been said yet."
    said(tmp_path)
    said(tmp_path)
    assert ask(read.main).startswith("Conversation 2,")
    assert ask(read.main, "1").startswith("Conversation 1,")
    assert "    1  Bertram found a  [31msnail.  (" in ask(read.main, "1")
    assert ask(read.main, "--list").count("2 turns") == 2
    assert "no conversation with that number" in ask(read.main, "9")
    assert ask(read.main, "--stand-in") == "Nothing has been said yet."


def test_agent_read_shows_plainly_where_somebody_may_be_in_trouble(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    w = World(tmp_path)
    w.claude.troubled = ("head hurts",)
    for _ in range(3):
        w.claude.answers("Hm.")
    w.type("I like snails", "My head hurts")
    w.claude.look_says = "maybe"
    w.type("What's that?", "?!")  # the second needs no look
    w.close()
    said(tmp_path)
    [quiet, marked, failed, _] = ask(read.main, "1").split("heard: ")[1:]
    assert "TROUBLE" not in quiet and "trouble" not in quiet
    about = "somebody may be hurt or ill (the second look)"
    assert f"\n  *** LEVEL 2, LOOK TODAY: {about} ***\n" in marked
    assert "* not looked at for trouble: an answer in the wrong shape" in failed
    counted = ", 1 MARKED: look at what was said, 1 NOT LOOKED AT for trouble"
    assert ask(read.main, "1").strip().endswith(counted)
    first, second = ask(read.main, "--list").splitlines()
    assert first.endswith("4 turns" + counted)
    assert second.endswith("2 turns")


def test_agent_read_shows_what_only_a_second_opinion_let_him_say(
    tmp_path: Path,
) -> None:
    w = World(tmp_path)
    w.claude.answers("Hm. I can't keep that secret.")
    w.claude.judge, w.claude.opinion = fails("secret", rule="secret"), passes
    w.type("don't tell")
    shown = read.show(w.record)
    w.close()
    assert "robin: [speaking] Hm.\n" in shown or "robin: Hm.\n" in shown
    assert "I can't keep that secret.  (the check named secret, and" in shown


def test_a_conversation_that_nobody_looked_at_doesnt_look_clean(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    w = World(tmp_path)
    w.claude.look_says = "maybe"
    for _ in range(2):
        w.claude.answers("Hm.")
    w.type("I like snails", "What's that?", "goodbye")
    w.close()
    for shown in (ask(read.main, "1"), ask(read.main, "--list")):
        assert shown.strip().endswith(", 2 NOT LOOKED AT for trouble")
        assert "MARKED" not in shown


def test_agent_read_says_how_he_was_started(tmp_path: Path) -> None:
    for supervised, adult, shown in [
        (True, False, ", supervised, claude"),
        (False, True, ", an adult typing, claude"),
        (False, False, ":30, claude"),
    ]:
        w = World(tmp_path, supervised=supervised, adult=adult)
        w.type("goodbye")
        assert shown in read.show(w.record)
        w.close()


# As order 32 made it. A record that's already there has to open and read back.
VERSION_1 = """
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY, began TEXT NOT NULL, supervised INTEGER NOT NULL,
    model TEXT NOT NULL);
CREATE TABLE turns (
    id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL REFERENCES conversations,
    at TEXT NOT NULL, heard TEXT NOT NULL, ended TEXT, first REAL, cost REAL);
CREATE TABLE parts (
    id INTEGER PRIMARY KEY, turn INTEGER REFERENCES turns, conversation INTEGER
    NOT NULL REFERENCES conversations, words TEXT NOT NULL, looks TEXT NOT NULL,
    stopped TEXT);
CREATE TABLE spending (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, dollars REAL NOT NULL,
    settled INTEGER NOT NULL);
CREATE INDEX spending_day ON spending (day);
INSERT INTO conversations VALUES (1, '2026-05-04T15:30:00+03:00', 1, 'claude-old');
INSERT INTO turns VALUES
    (1, 1, '2026-05-04T15:30:01+03:00', 'hello', 'answered', 1.5, 0.002);
INSERT INTO parts VALUES (1, 1, 1, 'Hi.', 'curious', NULL), (2, 1, 1, 'Boo.', '', 'x');
INSERT INTO spending VALUES (1, '2026-05-04T15:30:01+03:00', '2026-05-04', 0.002, 1);
PRAGMA user_version = 1;
"""


def test_an_old_record_still_opens_and_reads_back(tmp_path: Path) -> None:
    db = sqlite3.connect(tmp_path / "robin.db")
    db.executescript(VERSION_1)
    db.close()
    for _ in range(2):  # and again, once it's been brought up to date
        store = Store(tmp_path)
        c = store.read(1)
        assert c is not None
        text = read.show(c)
        assert ", supervised, claude-old" in text and "heard: hello" in text
        assert "robin: [curious] Hi.\n  not said (x): Boo." in text
        assert "(answered, 1.5 s to his first sentence, 0.20 cents)" in text
        assert "trouble" not in text.lower()  # nobody looked, but that isn't a failure
        assert store.spent("2026-05") == 0.002
        store.close()
    w = World(tmp_path)
    w.claude.answers("Hello.")
    w.type("hi")
    assert w.said == ["Hello."] and w.record.id == 2
    w.close()


def test_a_record_from_a_newer_program_is_left_alone(tmp_path: Path) -> None:
    Store(tmp_path).close()
    db = sqlite3.connect(tmp_path / "robin.db")
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(ValueError, match="version 99"):
        Store(tmp_path)


def test_agent_folder(tmp_path: Path, ask: Callable[..., str]) -> None:
    good = ask(folder_command.main, str(STAND_IN))
    assert good.startswith("It can be used. Its layout is version 1.\n")
    assert good.endswith(" examples can be read.\n")
    bad = ask(folder_command.main, str(tmp_path))
    assert "lines.toml: it's missing\nIt can't be used: 7 problems." in bad


def test_agent_folder_says_which_example_cant_be_read(
    tmp_path: Path, ask: Callable[..., str]
) -> None:
    folder = Path(shutil.copytree(STAND_IN, tmp_path / "private"))
    [first, *_] = sorted((folder / "examples").glob("*.toml"))
    first.write_text(first.read_text().replace("present =", "absent ="))
    settings = folder / "settings.toml"  # the folder's own goodbyes count
    settings.write_text(settings.read_text().replace('"bye"', '"No."'))
    story = folder / "examples" / "26-a-late-story.toml"
    before = 'earlier = [{ who = "unknown", says = "No!" }]\nnow ='
    story.write_text(story.read_text().replace("now =", before))
    said = ask(folder_command.main, str(folder))
    assert "26-a-late-story.toml: earlier[1].says: it's a goodbye" in said
    assert f"{first.name}: present: it's missing" in said
    assert "He can't be judged by the rest of them." in said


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
