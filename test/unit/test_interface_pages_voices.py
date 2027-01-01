"""The adults' page about their own voice."""

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from interface_ears import voice_of
from test_interface_pages import World, sign_in, text, went

from robin.between import How
from robin.interface.lessons import LINES, Lessons, Now, Silent
from robin.interface.pages import voices
from robin.interface.pages.accounts import FRESH
from robin.interface.whose_voice import file, learnt, place

ADULTS = {"marigold": "Marigold", "bertram": "Bertram"}


class Home:
    """The pages, and his program without the socket: that's test_interface_lessons."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.world = folder, World(folder, folder)
        self.lessons = Lessons(folder, ADULTS, lambda: 0)
        self.runs = True

    def ask(
        self, record: Path, learn: str = "", repeat: str = "", stop: str = ""
    ) -> Now:
        assert record == self.folder
        if not self.runs:
            raise Silent
        if learn:
            self.lessons.begin(learn)
        if repeat:
            self.lessons.begin(repeat, aloud=True)
        if stop:
            self.lessons.stop(stop)
        return self.lessons.now()

    def knows(self, person: str) -> None:
        place(self.folder).mkdir(parents=True, exist_ok=True)
        np.save(file(self.folder, person), voice_of(1)[None])


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Home]:
    h = Home(tmp_path)
    monkeypatch.setattr(voices, "ask", h.ask)
    yield h


@pytest.fixture
def me(home: Home) -> TestClient:
    return sign_in(home.world)


def test_an_adult_teaches_him_their_own_voice(home: Home, me: TestClient) -> None:
    assert "/voice" in text(me.get("/me"))
    page = me.get("/voice")
    assert "Teach him your voice" in text(page) and "Refresh" not in page.headers
    went(me.post("/voice/learn"), "/voice")
    page = me.get("/voice")
    assert LINES[0] in text(page) and page.headers["Refresh"]
    assert home.lessons.now().person == "marigold"
    went(me.post("/voice/stop"), "/voice")
    assert not home.lessons.on


def test_or_says_it_after_him(home: Home, me: TestClient) -> None:
    went(me.post("/voice/repeat"), "/voice")
    home.lessons.goes_on(2)
    page = me.get("/voice")
    assert "2 of 8 done" in text(page) and page.headers["Refresh"]
    assert LINES[0] not in text(page)
    home.lessons.over(How.COULDNT, None)
    page = me.get("/voice")
    assert "He hasn't learnt it" in text(page) and "Refresh" not in page.headers
    went(me.post("/voice/repeat"), "/voice")
    assert home.lessons.aloud


def test_why_somebodys_came_to_nothing_is_only_for_them(
    home: Home, me: TestClient
) -> None:
    home.lessons.begin("bertram", aloud=True)
    home.lessons.over(How.MIXED, None)
    page = text(me.get("/voice"))
    assert "learnt it:" not in page and "Somebody else" not in page
    assert "say it after him" in page


def test_nobody_can_begin_or_stop_somebody_elses(home: Home, me: TestClient) -> None:
    home.lessons.begin("bertram")
    page = text(me.get("/voice"))
    assert "Somebody else" in page and LINES[0] not in page
    assert "Somebody else" in text(me.post("/voice/learn"), 409)
    me.post("/voice/stop")
    assert home.lessons.now().person == "bertram"


def test_theirs_is_forgotten_even_if_he_isnt_running(
    home: Home, me: TestClient
) -> None:
    home.knows("marigold")
    home.knows("bertram")
    home.runs = False
    page = text(me.get("/voice"))
    assert "He learnt your voice on" in page and "doesn't answer" in page
    went(me.post("/voice/forget"), "/voice")
    assert learnt(home.folder, "marigold") is None
    assert learnt(home.folder, "bertram")


def test_his_copies_forget_it_too_and_the_page_says_what_they_say(
    home: Home, me: TestClient
) -> None:
    desk = home.world.house.desk
    desk.copies = "iCloud may keep a deleted file for up to 30 days."
    home.knows("marigold")
    page = text(me.post("/voice/forget"))
    assert desk.copies in page and desk.unlearnt == ["marigold"]
    desk.broken = "Another program is writing."
    home.knows("marigold")
    page = text(me.post("/voice/forget"))
    assert "until tonight" in page and desk.broken in page
    assert learnt(home.folder, "marigold") is None


def test_whoever_is_about_to_teach_him_is_told_of_the_copies(me: TestClient) -> None:
    for page in ("/voice", "/visitors"):
        assert "sealed copy of them leaves this Mac each night" in text(me.get(page))


def test_if_he_doesnt_answer_it_doesnt_look_as_if_hes_learning(
    home: Home, me: TestClient
) -> None:
    home.runs = False
    assert "He has to be running" in text(me.post("/voice/learn"), 409)


@pytest.mark.parametrize("what", ["learn", "repeat", "forget"])
def test_a_phone_thats_left_on_the_table_cant_teach_him_another_voice(
    home: Home, me: TestClient, what: str
) -> None:
    home.knows("marigold")
    home.world.now += FRESH + timedelta(seconds=1)
    answer = me.post(f"/voice/{what}", follow_redirects=False)
    assert "/prove" in answer.headers["location"]
    assert not home.lessons.on and learnt(home.folder, "marigold")


def test_the_page_says_what_it_isnt_good_for(me: TestClient) -> None:
    page = text(me.get("/voice"))
    assert "A recording of you would fool him too" in page
    assert "By itself it unlocks nothing else" in page
