"""The whole program: his mind and the interface together. How he's started, what he's
started with, and the commands that need something of both."""

import asyncio
import dataclasses
import os
import random
import re
import shutil
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import timedelta
from functools import partial
from html import unescape
from pathlib import Path

import numpy as np
import pytest
import uvicorn
from agent_sim import START, PretendClaude, damage, fact, put_pass, sealed_in
from desk_sim import RealLife
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from interface_phone import Phone
from interface_sim import NAMES, PretendMind, PretendPhones, Screen, Sender
from program import MOUTH, ROBIN, his, no_way_out

from robin import joined
from robin.agent import beside
from robin.agent.check import Check
from robin.agent.copies import choose, restore
from robin.agent.desk import SURELY, RealDesk
from robin.agent.elsewhere import each_night
from robin.agent.flags import Flag, Source, Subject
from robin.agent.meaning import WrongFile
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, first_rules, load_prompts, opinion_rules
from robin.agent.store import Store
from robin.between import ALOUD, Called, Line, Message, Post, Signed, Step, Unsigned
from robin.interface import enrol, faces, tell, terminal, visitors, whose_voice
from robin.interface.learnt import Learnt, Numbers, average
from robin.interface.pages import starting
from robin.interface.pushover import LEASE, Sent, sending
from robin.interface.repeating import FIXED
from robin.interface.say import Say
from robin.interface.trials.hear import Bad
from robin.shared.config import BadConfig, Config, Key, load_key

WORDS = "Robin has spent a lot."
FLAG = "Level 3, look now: somebody may be in danger."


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


def test_two_lines_of_the_same_name_are_both_his() -> None:
    home, prompts = load(STAND_IN), load_prompts()
    assert home.lines.keys() & prompts.says.keys()
    each = home.lines, prompts.says, prompts.unasked
    assert (
        joined.fixed(home).keys() == {x for some in each for x in some.values()} | FIXED
    )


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


def test_only_the_real_one_is_copied_elsewhere(started: Started) -> None:
    there = started.tmp / "drive"
    there.mkdir()
    real = started.config()
    started.config = lambda: replace(real, copies=sealed_in(there))
    started.claude.answers("Hello.")
    started.run("--stand-in", typing="hi\n")
    assert [*there.iterdir()] == []
    shutil.copytree(STAND_IN, started.private)
    started.claude.answers("Hello.")
    started.run(typing="hi\n")
    [copy] = there.iterdir()
    assert copy.name.startswith(f"robin-{START.date()}-")


def test_whats_too_old_goes_when_hes_started(started: Started) -> None:
    started.claude.answers("Do you?")
    started.run("--stand-in", typing="I like rhubarb.\n")
    started.time = START.replace(month=12)  # and the stand-in keeps them for 6 months
    started.claude.answers("Hello.")
    started.run("--stand-in", typing="hi\n")
    record = Store(started.home / "stand-in")
    assert [began.month for _, began, *_ in record.list()] == [12]
    record.close()


@pytest.mark.parametrize(
    "wrong",
    [None, WrongFile("model.onnx"), PermissionError(), OSError(5, ""), ImportError()],
)
def test_without_the_model_that_he_looks_things_up_with_he_starts_all_the_same(
    started: Started, wrong: Exception | None
) -> None:
    """A new Mac hasn't got it yet. One that isn't the right file is never used, and one
    that can't be read or run is no reason not to talk."""

    def load() -> None:
        if wrong is not None:
            raise wrong

    started.patch.setattr(joined, "load_meaning", load)
    started.claude.answers("Hello.")
    started.run("--stand-in", typing="hi\n")
    log = (started.home / "stand-in/agent.log").read_text()
    assert " meaning=False" in log and log.count("crash") == (wrong is not None)
    assert type(wrong).__name__ in log or wrong is None
    assert len(started.claude.asked) == 1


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


# ---- the messages, with the real record ----


def flagged(folder: Path) -> Store:
    """The flag and the message are in the record, and then there's nobody."""
    store = Store(folder)
    turn = store.turn(store.conversation(START, False, "x"), START, "fire")
    store.flag(START, turn, Flag(Source.LOOK, 3, Subject.DANGER), 2)
    return store


def test_a_crash_before_its_sent_loses_nothing(tmp_path: Path) -> None:
    flagged(tmp_path).close()
    again, phones = Sender(Store(tmp_path), tmp_path), PretendPhones()
    again.run(phones, 60)
    assert [m.words for m in phones.got] == [FLAG]
    assert phones.tried[0] < 1 and again.waiting == []
    again.close()


def test_a_crash_while_its_being_sent_loses_nothing(tmp_path: Path) -> None:
    store = flagged(tmp_path)
    assert store.take(START, LEASE) is not None
    store.close()  # it never said how that went
    again, phones = Sender(Store(tmp_path), tmp_path), PretendPhones()
    again.run(phones, LEASE + 2)
    assert len(phones.got) == 1
    again.close()


def test_a_restart_tries_it_again_at_once(tmp_path: Path) -> None:
    first = Sender(flagged(tmp_path), tmp_path)
    first.run(PretendPhones(*[Sent.NO_ANSWER] * 5), 200)
    assert first.waiting == [f"{FLAG} (no answer from Pushover)"]
    first.close()
    again, phones = Sender(Store(tmp_path), tmp_path), PretendPhones()
    again.loop.at = 201
    again.run(phones)
    assert len(phones.got) == 1
    again.close()


def test_two_programs_dont_both_send_it(tmp_path: Path) -> None:
    mine, other = Sender(flagged(tmp_path), tmp_path), Store(tmp_path)
    one, two = PretendPhones(), PretendPhones()
    one.takes = two.takes = 3

    async def go() -> None:
        async with (
            sending(mine.post, one, mine.now, mine.log),
            sending(other, two, mine.now, mine.log),
        ):
            await asyncio.sleep(2 * LEASE)

    mine.runner.run(go())
    assert len(one.got) + len(two.got) == 1
    mine.close()


@pytest.mark.parametrize("seed", range(20))
def test_the_pretend_post_does_as_the_record_does(tmp_path: Path, seed: int) -> None:
    """The interface's tests all lean on it. Each numbers its messages as it likes."""
    r = random.Random(seed)
    posts: list[Post] = [Store(tmp_path), PretendMind().post]
    now, taken = START, list[list[Message | None]]()
    for _ in range(60):
        now += timedelta(seconds=r.choice([0, 1, 30, 70]))
        name, how, wait = f"{r.randrange(9)}", r.choice([-1, 0, 2]), r.choice([5, 60])
        step = r.choice(["news", "take", "take", "sent", "unsent", "hurry"])
        if step == "take":
            both = [post.take(now, 60) for post in posts]
            assert len({m and dataclasses.replace(m, number=0) for m in both}) == 1
            taken += [both] if both[0] else []
        which = r.choice(taken) if taken else [None, None]
        for post, m in zip(posts, which, strict=True):
            match step:
                case "news":
                    post.news(now, name, f"about {name}", how)
                case "sent" if m:
                    post.sent(m.number, now)
                case "unsent" if m:
                    post.unsent(m.number, now, wait, Sent.NO_ANSWER)
                case "hurry":
                    post.hurry()
                case _:
                    pass
        real, pretend = ((p.busy(now), [*p.waiting(everything=True)]) for p in posts)
        assert real == pretend, step


# ---- what one side gives the other ----


def test_his_real_mouth_says_only_what_the_real_check_has_signed() -> None:
    home, prompts = load(STAND_IN), load_prompts()

    def made() -> Check:
        rules = first_rules(prompts, home), prompts.never, home.lines
        more = prompts.confided, prompts.battery, prompts.unasked, prompts.says
        more = *more, prompts.faults
        return Check(PretendClaude(), *rules, opinion_rules(prompts, home), *more)

    check, screen = made(), Screen()
    say = Say(check.signed, home.looks, screen)
    good = check.line(Line.GOODBYE)
    for bad in (
        Signed(good.words, b""),
        dataclasses.replace(good, words="It's a slug."),
        made().line(Line.GOODBYE),  # another check's
    ):
        with pytest.raises(Unsigned):
            say.say(bad)
    assert screen.text == ""
    say.say(good)
    assert screen.text == good.words == home.lines[Line.GOODBYE]


def test_the_interfaces_tests_use_the_stand_ins_names() -> None:
    assert load(STAND_IN).names == NAMES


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


def test_a_test_touches_no_record_of_his(
    command: Callable[..., str], tmp_path: Path
) -> None:
    phones = PretendPhones()
    assert command(phones, "--test") == "Pushover has the test.\n"
    assert len(phones.got) == 1 and not (tmp_path / "his").exists()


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


# ---- the adults' pages, over his real record ----


@pytest.fixture
def the_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., RealLife]:
    """Starts them, as the command does."""
    life = RealLife(tmp_path)
    keys = tmp_path / "key"
    monkeypatch.setattr(joined, "HOME", life.record)
    monkeypatch.setattr(joined, "now", life.now)

    def start(*args: str, config: Config | BadConfig | None = None) -> RealLife:
        def loaded() -> Config:
            if isinstance(config, BadConfig):
                raise config
            return config or Config(life.private, keys, keys)

        monkeypatch.setattr(joined, "load_config", loaded)
        monkeypatch.setattr(sys, "argv", ["joined", "pages", *args])
        joined.main()
        return life

    return start


def test_the_pages_need_to_know_where_his_folder_is_and_no_record(
    the_pages: Callable[..., RealLife], capsys: pytest.CaptureFixture[str]
) -> None:
    life = the_pages("--adults")
    assert capsys.readouterr().out.split() == ["marigold", "bertram"]
    with pytest.raises(SystemExit, match="The pages can't start: x"):
        the_pages("--adults", config=BadConfig("x"))
    life.store.close()
    (life.record / "robin.db").unlink()
    the_pages("--adults")
    assert capsys.readouterr().out.split() == ["marigold", "bertram"]


SITE = "https://robin.example.org"


class Visit:
    """An adult who has just signed in with a new passkey, over real pages."""

    def __init__(self, browser: TestClient, invitation: str) -> None:
        self.browser = browser
        said = {"invitation": invitation.split("#")[1]}
        asked = browser.post("/welcome/ask", json=said).json()
        answer = Phone(SITE).create(asked)
        browser.post("/welcome/answer", json=said | {"answer": answer})

    def page(self, where: str) -> str:
        return self._good(self.browser.get(where))

    def press(self, where: str, **data: str) -> str:
        return self._good(self.browser.post(where, data=data))

    def _good(self, r: Response) -> str:
        assert r.status_code == 200 and "/sign-in" not in str(r.url), r.text
        return r.text


@pytest.fixture
def visiting(
    the_pages: Callable[..., RealLife], monkeypatch: pytest.MonkeyPatch
) -> Callable[[str, Callable[[Visit], None]], None]:
    conf = Path.home() / ".config/robin/pages.toml"
    conf.parent.mkdir(parents=True)
    conf.write_text(f'origin = "{SITE}"\nport = 8020\n')

    def visiting(who: str, visit: Callable[[Visit], None]) -> None:
        addresses: list[str] = []
        done: list[str] = []
        monkeypatch.setattr(starting, "show", addresses.append)
        the_pages("--invite", who)

        def run(server: uvicorn.Server) -> None:
            app = server.config.app
            assert isinstance(app, FastAPI)
            phone = "192.168.1.20", 5000
            with TestClient(app, SITE, headers={"Origin": SITE}, client=phone) as b:
                visit(Visit(b, addresses[0]))
            done.append(who)

        monkeypatch.setattr(uvicorn.Server, "run", run)
        the_pages()
        assert done

    return visiting


def test_the_pages_open_over_his_real_record_and_what_he_can_do_works(
    the_pages: Callable[..., RealLife],
    visiting: Callable[[str, Callable[[Visit], None]], None],
) -> None:
    """All but what's wrong with his bodies and the updates, which come with order 40,
    and the passkeys, which are the pages' own."""
    life = the_pages("--adults")
    c, turn = life.says("My tortoise is called Zebulon")
    life.flagged(turn, 2)
    note = life.noted(turn, "He has a tortoise")
    request = life.asked_to_forget(turn, "the tortoise")
    life.passes()
    life.goes_by()

    def visit(v: Visit) -> None:
        page, press = v.page, v.press
        for where in ("/", "/notes", "/settings", "/commission", "/updates", "/me"):
            page(where)
        talk = page(f"/talk/{c}")
        assert "Zebulon" in talk and "2-LOOK" not in page("/")
        [shown] = re.findall(r'name="shown" value="([^"]*)"', talk)
        press(f"/talk/{c}/read", shown=shown)
        assert c not in life.store.unread()
        press(f"/talk/{c}/mark/{turn}", good="no", why="It isn't a snail")
        press(f"/request/{request}/settle")
        press("/commission", on="yes")
        assert life.desk.commissioned()
        [version] = re.findall(r'name="version" value="([^"]*)"', page("/settings"))
        new = {"version": version, "caps.day": "2.50"}
        assert 'value="2.50"' in press("/settings", **new)
        press(f"/note/{note}/delete")
        assert "30 days" in press(f"/talk/{c}/delete")

    visiting("marigold", visit)
    assert life.desk.conversation(c) is None and not life.desk.notes()
    assert [x.by for x in life.desk.changes(9)] == ["Marigold"] * 2
    assert not life.desk.to_forget() and life.desk.commissioned()


def spoil(life: RealLife, him: sqlite3.Connection, how: str) -> None:
    """His record, while the pages run. `him` is somebody else who has it open."""
    file = life.record / "robin.db"
    if how in ("damaged", "missing"):
        life.store.close()
    match how:
        case "damaged":
            file.write_bytes(b"x" * 9000)
        case "older":
            him.execute("PRAGMA user_version = 8")
        case "missing":
            file.unlink()
        case "busy":
            him.execute("BEGIN EXCLUSIVE")
        case "read only":
            file.chmod(0o400)
        case _:
            assert how == "good"


@pytest.mark.parametrize("bad", ["damaged", "older", "missing", "busy", "good"])
def test_the_button_that_turns_him_off_is_there_and_works_whatever_the_record_is(
    the_pages: Callable[..., RealLife],
    visiting: Callable[[str, Callable[[Visit], None]], None],
    monkeypatch: pytest.MonkeyPatch,
    bad: str,
) -> None:
    """It's gone bad since that adult signed in."""
    monkeypatch.setattr(joined, "RealDesk", partial(RealDesk, patience=0.2))
    life = the_pages("--adults")
    life.passes()
    life.desk.commission(life.adult, True)
    file = life.record / "robin.db"
    him = sqlite3.connect(file, autocommit=True, check_same_thread=False)
    reason = {
        "damaged": "record is damaged",
        "older": "Start him once",
        "missing": "never been started",
        "busy": "record is busy",
        "good": "Let him start by himself",  # he's ready
    }[bad]

    def visit(v: Visit) -> None:
        assert "Turn it off" in v.page("/commission")
        spoil(life, him, bad)
        assert "Turn it off" in v.page("/commission")
        after = unescape(v.press("/commission", on="no"))
        assert "doesn't start by himself" in after and "Turn it off" not in after
        assert reason in after
        assert "commissioned = false" in life.settings.read_text()

    visiting("marigold", visit)
    him.close()


@pytest.mark.parametrize(
    "bad", ["damaged", "older", "missing", "busy", "read only", "good"]
)
def test_an_adult_who_is_taken_out_is_signed_out(
    the_pages: Callable[..., RealLife],
    visiting: Callable[[str, Callable[[Visit], None]], None],
    monkeypatch: pytest.MonkeyPatch,
    bad: str,
) -> None:
    """The settings still name him, so the folder has a mistake in it. And the record
    may be no use, or only be read: then he could still read what was said."""
    monkeypatch.setattr(joined, "RealDesk", partial(RealDesk, patience=0.2))
    monkeypatch.setattr(starting, "pages", partial(starting.pages, again=0))
    life = the_pages("--adults")
    file = life.record / "robin.db"
    him = sqlite3.connect(file, autocommit=True, check_same_thread=False)

    def visit(v: Visit) -> None:
        v.page("/")
        spoil(life, him, bad)
        [marigold, _, tuppence] = life.people.read_text().split("[[people]]")[1:]
        life.people.write_text(f"[[people]]{marigold}[[people]]{tuppence}")
        life.left_alone(life.people, SURELY - timedelta(minutes=1))
        v.page("/" if bad in ("good", "read only") else "/commission")
        life.left_alone(life.people, SURELY)
        for where in ("/", "/commission"):
            assert "/sign-in" in str(v.browser.get(where).url)

    visiting("bertram", visit)
    him.close()


def test_one_wrong_setting_doesnt_take_the_first_page_away(
    the_pages: Callable[..., RealLife],
    visiting: Callable[[str, Callable[[Visit], None]], None],
) -> None:
    life = the_pages("--adults")
    c, turn = life.says("My tortoise is called Zebulon")
    life.flagged(turn, 2)
    life.set("months_kept = 6", "months_kept = 0")

    def visit(v: Visit) -> None:
        assert f"/talk/{c}" in v.page("/")

    visiting("marigold", visit)


def test_nothing_here_can_send_his_words_out_either() -> None:
    of_his = his("agent", "interface", "shared", "between.py")
    # The desk is for the adults' pages, which start here.
    ours = [*of_his, ROBIN / MOUTH, ROBIN / "agent/desk.py"]
    ours.append(ROBIN / "agent/settings.py")  # is he still turned on?
    no_way_out(ROBIN / "joined.py", ours)


def test_there_are_no_other_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    for args in ([], ["sing"]):
        monkeypatch.setattr(sys, "argv", ["joined", *args])
        with pytest.raises(SystemExit, match="type, live, login, tell, hear, pages"):
            joined.main()


def test_the_two_lines_for_the_pis_card_are_the_minds_own_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`LINES` in body/system/card.py puts files with these names on the card."""
    given: list[Mapping[str, str]] = []

    def pretend(lines: Mapping[str, str], argv: Sequence[str]) -> str:
        given.append(lines)
        return ""

    monkeypatch.setattr("robin.interface.record.main", pretend)
    with pytest.raises(SystemExit):
        joined.record([])
    words = load_prompts().unasked
    assert given == [{"parked": words[Step.PARKED], "sleep": words[Step.SLEEP]}]


def test_put_back_from_a_copy_he_knows_them_by_ear_and_by_sight(tmp_path: Path) -> None:
    """The interface writes these files, and the mind copies them without knowing it."""
    lost, new, there = tmp_path / "lost", tmp_path / "new", tmp_path / "drive"
    there.mkdir()
    any_ = np.random.default_rng(7)
    each: list[Numbers] = [any_.random((9, 192), np.float32) for _ in range(3)]
    voice, face, visitor = each
    for file, numbers in (
        (whose_voice.file(lost, "marigold"), voice),
        (lost / visitors.FOLDER / whose_voice.MODEL / "7.npy", visitor),
    ):
        file.parent.mkdir(parents=True)
        np.save(file, numbers)
    enrol.add(lost / faces.KNOWN, "marigold", face)
    store = Store(lost)
    key = sealed_in(there).key
    assert each_night(store, lost, sealed_in(there), START) == ()
    store.close()
    shutil.rmtree(lost)
    this, _ = choose(there, load_key(key))
    restore(this, new, START)
    for place, of, name in (
        (whose_voice.place(new), voice, "marigold"),
        (faces.place(new / faces.KNOWN), face, "marigold"),
        (new / visitors.FOLDER / whose_voice.MODEL, visitor, "7"),
    ):
        [like] = Learnt(place, {name: name}).likes(average(of)).values()
        assert like > 0.99
    assert set(beside.FOLDERS) == {whose_voice.FOLDER, faces.KNOWN, visitors.FOLDER}
