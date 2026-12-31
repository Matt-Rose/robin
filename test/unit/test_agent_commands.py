"""The commands themselves: how he's started, what he's started with, and reading back
what was said."""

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
    World,
    fact,
    fails,
    passes,
    sealed_in,
    uses,
)

from robin.agent import folder as folder_command, forget as forget_command, read, store
from robin.agent.elsewhere import NOT_OUT, OUT
from robin.agent.prompts import STAND_IN
from robin.agent.store import OVER, Store
from robin.shared.config import CONFIG, BadConfig, Config, load_config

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


def test_whats_deleted_goes_from_the_copies_elsewhere(
    tmp_path: Path, ask: Callable[..., str], monkeypatch: pytest.MonkeyPatch
) -> None:
    there, forget = tmp_path / "drive", forget_command.main
    found = Config(STAND_IN, there, there, sealed_in(there))
    monkeypatch.setattr(forget_command, "load_config", lambda: found)
    monkeypatch.setattr(forget_command, "datetime", Later)
    w = World(tmp_path)
    w.claude.answers("Hello.")
    w.claude.notes = [[fact("Nell likes jam."), fact("Bertram likes tea.")]]
    w.talk("It's Bertram. Nell likes jam.")
    w.close()
    assert "There's no folder" in ask(forget, "--nightly")
    there.mkdir()
    assert "But not all" not in ask(forget, "--nightly")
    assert len([*there.iterdir()]) == 1
    assert OUT in ask(forget, "--person", "Nell", "--yes")
    there.rename(tmp_path / "away")
    assert NOT_OUT in ask(forget, "--note", "2")

    def bad() -> Config:
        raise BadConfig("agent.toml is missing")

    monkeypatch.setattr(forget_command, "load_config", bad)
    gone = ask(forget, "1")
    assert "outside this Mac, they still have it: agent.toml is missing." in gone


class Later:
    @classmethod
    def now(cls) -> datetime:
        return START + OVER


def test_all_about_somebody_is_shown_before_its_deleted(
    tmp_path: Path, ask: Callable[..., str], monkeypatch: pytest.MonkeyPatch
) -> None:
    w = World(tmp_path)
    w.claude.answers("Hello.")
    w.claude.notes = [[fact("Nell likes jam."), fact("Bertram likes tea.")]]
    w.talk("It's Bertram. Nell likes jam.")
    w.close()
    forget = forget_command.main
    shown = ask(forget, "--person", "nell")
    assert "Nell likes jam." in shown and "Bertram likes tea." not in shown
    assert "in conversations 1." in shown and "Nothing was deleted" in shown
    assert "Nell likes jam." in ask(read.main, "--notes")
    gone = ask(forget, "--person", "Nell", "--yes")
    assert "Deleted 1 notes." in gone and "Backups that were made before" in gone
    assert "stays until you delete each" in gone
    assert "Nell" not in ask(read.main, "--notes")
    assert "Bertram likes tea." in ask(read.main, "--notes")
    assert "has that name in it" in ask(forget, "--person", "Otis")
    assert "Give a name" in ask(forget, "--person", " ", "--yes")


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
        (False, True, "(an adult)"),
        (False, False, "(a person)"),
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
