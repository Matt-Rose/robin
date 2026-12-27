"""Messages to the adults' phones: what's sent, that it's tried until it has gone, after
a restart too, and that it goes once. Nothing here reaches Pushover."""

import asyncio
import itertools
import logging
import os
import sys
import urllib.parse
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from agent_sim import START, Loop, PretendPhones, run

from robin.agent import tell
from robin.agent.flags import Flag, Source, Subject
from robin.agent.pushover import (
    LEASE,
    LONGEST,
    REFUSED,
    Pushover,
    Sent,
    load_phones,
    send_due,
    sending,
)
from robin.agent.store import Store
from robin.between import INSISTS, Message
from robin.shared.config import BadConfig, Key
from robin.shared.log import Log

NOW3 = Flag(Source.LOOK, 3, Subject.DANGER)
WORDS = "Level 3, look now: somebody may be in danger."


class Post:
    """The record, the log, and a clock that goes with the loop's."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.loop = Loop()
        self.runner = asyncio.Runner(loop_factory=lambda: self.loop)
        self.open()

    def open(self) -> None:
        self.store = Store(self.folder)
        self.log = Log(self.folder / "agent.log", self.now)

    def close(self) -> None:
        self.store.close()
        self.log.close()

    def restart(self) -> None:
        self.close()
        self.open()

    def now(self) -> datetime:
        return START + timedelta(seconds=self.loop.time())

    def flag(self) -> None:
        c = self.store.conversation(self.now(), False, False, "x")
        turn = self.store.turn(c, self.now(), "there's a fire")
        self.store.flag(self.now(), turn, NOW3, 2)

    def run(self, phones: PretendPhones, seconds: float = 0) -> None:
        """He's awake for that long."""

        async def go() -> None:
            async with sending(self.store, phones, self.now, self.log):
                await asyncio.sleep(seconds)

        self.runner.run(go())

    @property
    def waiting(self) -> list[str]:
        return list(self.store.waiting(everything=True))


@pytest.fixture
def post(tmp_path: Path) -> Iterator[Post]:
    post = Post(tmp_path)
    yield post
    post.close()
    post.runner.close()


# ---- until it has gone ----


def test_its_sent_at_once_and_only_once(post: Post) -> None:
    phones = PretendPhones()
    post.flag()
    post.run(phones, 60)
    assert [m.words for m in phones.got] == [WORDS]
    assert phones.tried[0] < 1 and post.waiting == []
    post.restart()
    post.run(phones, 60)
    assert len(phones.got) == 1


def test_one_that_turns_up_later_is_sent_too(post: Post) -> None:
    phones = PretendPhones()

    async def go() -> None:
        async with sending(post.store, phones, post.now, post.log):
            await asyncio.sleep(100)
            post.flag()
            await asyncio.sleep(2)
            assert len(phones.got) == 1

    post.runner.run(go())


def test_its_tried_until_it_has_gone_and_less_and_less_often(post: Post) -> None:
    phones = PretendPhones(*[Sent.NO_ANSWER] * 9)
    post.flag()
    post.run(phones, 5 * LONGEST)
    waits = [round(b - a, -1) for a, b in itertools.pairwise(phones.tried)]
    assert waits == [30, 60, 120, 240, 480, 960, 1800, 1800, 1800]
    assert len(phones.got) == 1


def test_a_restart_tries_it_again_at_once(post: Post) -> None:
    post.flag()
    post.run(PretendPhones(*[Sent.NO_ANSWER] * 5), 200)
    assert post.waiting == [f"{WORDS} (no answer from Pushover)"]
    post.restart()
    phones = PretendPhones()
    began = post.loop.time()
    post.run(phones)
    assert len(phones.got) == 1 and phones.tried[0] - began < 1


def test_a_no_is_hardly_ever_asked_again_but_never_forgotten(post: Post) -> None:
    phones = PretendPhones(*[Sent.REFUSED] * 3)
    post.flag()
    post.run(phones, 2.5 * REFUSED)
    assert len(phones.tried) == 3
    [why] = post.waiting
    assert "Pushover refused it: look at the two key files" in why
    post.run(phones)
    assert len(phones.got) == 1


def test_a_crash_before_its_sent_loses_nothing(post: Post) -> None:
    """The flag and the message are in the record, and then there's nobody."""
    post.flag()
    post.restart()
    phones = PretendPhones()
    post.run(phones)
    assert len(phones.got) == 1


def test_a_crash_while_its_being_sent_loses_nothing(post: Post) -> None:
    post.flag()
    assert post.store.take(post.now(), LEASE) is not None
    post.restart()  # it never said how that went
    phones = PretendPhones()
    post.run(phones, LEASE + 2)
    assert len(phones.got) == 1


def test_two_programs_dont_both_send_it(post: Post) -> None:
    post.flag()
    other, one, two = Store(post.folder), PretendPhones(), PretendPhones()
    one.takes = two.takes = 3

    async def go() -> None:
        async with (
            sending(post.store, one, post.now, post.log),
            sending(other, two, post.now, post.log),
        ):
            await asyncio.sleep(2 * LEASE)

    post.runner.run(go())
    other.close()
    assert len(one.got) + len(two.got) == 1


def test_he_waits_for_the_last_one_when_he_stops_but_not_for_long(post: Post) -> None:
    for takes, went in ((3.0, 1), (60.0, 0)):
        post.flag()
        phones = PretendPhones()
        phones.takes = takes
        began = post.loop.time()
        post.run(phones)
        assert len(phones.got) == went
        assert post.loop.time() - began == pytest.approx(min(takes, 10), abs=0.5)
    assert post.waiting == [f"{WORDS} (not tried yet)"]


def test_the_most_serious_goes_first(post: Post) -> None:
    post.store.news(START, "a", "Something about money.", -1)
    post.flag()
    phones = PretendPhones()
    post.run(phones, 3)
    assert [m.priority for m in phones.got] == [INSISTS, -1]


def test_a_fault_in_here_doesnt_stop_him(post: Post) -> None:
    class Broken(PretendPhones):
        async def send(self, m: Message) -> Sent:
            if not self.tried:
                self.tried.append(0)
                raise RuntimeError("rhubarb")
            return await super().send(m)

    phones = Broken()
    post.flag()
    post.run(phones, 3 * LEASE)
    assert len(phones.got) == 1
    log = (post.folder / "agent.log").read_text()
    assert "crash kind=RuntimeError" in log and "rhubarb" not in log


# ---- what Pushover is sent ----


class Service:
    """Pushover, as its pages say that it answers."""

    def __init__(self, status: int = 200, text: str = '{"status":1}') -> None:
        self.status, self.text = status, text
        self.fails: Exception | None = None
        self.requests: list[httpx2.Request] = []

        def handle(r: httpx2.Request) -> httpx2.Response:
            self.requests.append(r)
            if self.fails:
                raise self.fails
            return httpx2.Response(self.status, text=self.text)

        self.http = httpx2.AsyncClient(transport=httpx2.MockTransport(handle))
        self.phones = Pushover(Key("app-key"), Key("user-key"), self.http)

    def send(self, priority: int = 0) -> Sent:
        return run(self.phones.send(Message(1, START, WORDS, priority, 1)))

    @property
    def form(self) -> dict[str, str]:
        return dict(urllib.parse.parse_qsl(self.requests[-1].content.decode()))


def test_what_is_sent_is_the_message_and_when_it_was() -> None:
    service = Service()
    assert service.send() is Sent.SENT
    [r] = service.requests
    assert str(r.url) == "https://api.pushover.net/1/messages.json"
    assert r.method == "POST" and "app-key" not in str(r.url)
    assert service.form == {
        "token": "app-key",
        "user": "user-key",
        "message": WORDS,
        "priority": "0",
        "timestamp": str(int(START.timestamp())),
    }


def test_the_most_serious_rings_until_somebody_answers() -> None:
    service = Service()
    service.send(INSISTS)
    assert service.form["priority"] == "2"
    # As long as Pushover allows, at least 30 s apart and at most 50 times.
    retry, expire = int(service.form["retry"]), int(service.form["expire"])
    assert retry >= 30 and expire <= 10800 and expire / retry <= 50


@pytest.mark.parametrize(
    ("status", "text", "how"),
    [
        (200, '{"status":1,"receipt":"x"}', Sent.SENT),
        (200, '{"status":0}', Sent.NO_ANSWER),
        (200, "<html>Log in to this Wi-Fi", Sent.NO_ANSWER),
        (200, "[]", Sent.NO_ANSWER),
        (302, "", Sent.NO_ANSWER),
        (400, '{"status":0,"errors":["user key is invalid"]}', Sent.REFUSED),
        (429, '{"status":0}', Sent.REFUSED),
        (500, "", Sent.NO_ANSWER),
    ],
)
def test_only_a_plain_yes_counts_as_sent(status: int, text: str, how: Sent) -> None:
    assert Service(status, text).send() is how


def test_without_a_connection_theres_no_answer() -> None:
    service = Service()
    for e in (httpx2.ConnectError("x"), httpx2.ReadTimeout("x")):
        service.fails = e
        assert service.send() is Sent.NO_ANSWER


def test_the_keys_are_shown_nowhere(
    post: Post, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(0)
    logging.getLogger("httpx2").setLevel(0)  # another test may have silenced it
    for status in (200, 400, 500):
        service = Service(status)
        post.flag()
        post.runner.run(send_due(post.store, service.phones, post.now, post.log))
    said = (post.folder / "agent.log").read_text() + caplog.text + repr(service.phones)
    assert "app-key" not in said and "user-key" not in said
    assert "danger" not in said and said.count(" message ") == 3
    assert "pushover.net" not in said


def test_the_two_keys_are_files_that_nobody_else_can_read(tmp_path: Path) -> None:
    with pytest.raises(BadConfig, match="pushover.token is missing"):
        load_phones(tmp_path)
    for name in ("pushover.token", "pushover.user"):
        (tmp_path / name).write_text("abc\n")
    with pytest.raises(BadConfig, match="others can read"):
        load_phones(tmp_path)
    for name in ("pushover.token", "pushover.user"):
        os.chmod(tmp_path / name, 0o600)
    run(load_phones(tmp_path).close())


# ---- pixi run agent-tell ----


@pytest.fixture
def command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., str]:
    monkeypatch.setattr(tell, "HOME", tmp_path / "his")

    def command(phones: PretendPhones, *args: str) -> str:
        phones.takes = 0

        def load(gives_up: int = 0) -> PretendPhones:
            return phones

        monkeypatch.setattr(tell, "load_phones", load)
        monkeypatch.setattr(sys, "argv", ["agent-tell", *args])
        try:
            tell.main()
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
    post = Post(tmp_path / "his")
    post.flag()
    post.run(PretendPhones(*[Sent.NO_ANSWER] * 5))
    post.close()
    phones = PretendPhones()
    assert command(phones) == "Nothing is waiting.\n"
    assert [m.words for m in phones.got] == [WORDS]
