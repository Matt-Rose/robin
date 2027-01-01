"""The adults' page about visitors whom he has learnt."""

from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from clockwork import START
from fastapi.testclient import TestClient
from interface_ears import voice_of
from test_interface_pages import World, sign_in, text, ways, went

from robin.between import Listed, Standing, Visitor
from robin.interface.pages.accounts import FRESH
from robin.interface.pages.app import pages
from robin.interface.pages.passkeys import Site
from robin.interface.visitors import FOLDER, Kept

FERN = 8_123_456_789_012_345_678  # more than JavaScript can count


def learnt(
    world: World, number: int = FERN, standing: Standing = Standing.TODAY
) -> None:
    name = "Fern" if number == FERN else "Birch"
    who = Visitor(number, name, standing)
    world.house.desk.learnt[number] = Listed(who, START)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path, tmp_path)


@pytest.fixture
def me(world: World) -> TestClient:
    return sign_in(world)


def test_an_adult_says_yes(world: World, me: TestClient) -> None:
    learnt(world)
    assert "/visitors" in text(me.get("/")) and "/visitors" in text(me.get("/me"))
    page = text(me.get("/visitors"))
    assert "Fern" in page and "for today only" in page and "ask their parents" in page
    went(me.post(f"/visitors/{FERN}/yes", data={"who": "child"}), "/visitors")
    now = world.house.desk.learnt[FERN]
    assert now.visitor.standing is Standing.YES and now.visitor.child
    page = text(me.get("/visitors"))
    assert "Marigold said yes" in page and "Yes, he may" not in page
    assert "May he go on knowing them?" not in text(me.get("/"))


def test_whether_its_a_child_has_to_be_said(world: World, me: TestClient) -> None:
    """A child is harder to tell from others, so he has to know."""
    learnt(world)
    for said in ({}, {"who": ""}, {"who": "a dog"}):
        answer = text(me.post(f"/visitors/{FERN}/yes", data=said), 409)
        assert "whether they&#39;re a child" in answer
    assert world.house.desk.learnt[FERN].visitor.standing is Standing.TODAY
    me.post(f"/visitors/{FERN}/yes", data={"who": "adult"})
    assert not world.house.desk.learnt[FERN].visitor.child


def test_forgetting_deletes_the_files_too(
    world: World, me: TestClient, tmp_path: Path
) -> None:
    kept = Kept(tmp_path)
    learnt(world)
    learnt(world, 17, Standing.YES)
    kept.may_know([x.visitor for x in world.house.desk.learnt.values()])
    for n in (FERN, 17):
        kept.keep(n, voice_of(1)[None], np.eye(512, dtype=np.float32)[:1])
    went(me.post(f"/visitors/{FERN}/forget"), "/visitors")
    assert world.house.desk.unlearnt == ["marigold"]  # by whom: from his copies too
    assert world.house.desk.learnt.keys() == {17}
    left = [x for x in (tmp_path / FOLDER).rglob("*") if x.is_file()]
    assert {x.stem for x in left} == {"17"} and len(left) == 2


def test_if_his_mind_cant_forget_them_nothing_is_deleted(
    world: World, me: TestClient, tmp_path: Path
) -> None:
    kept = Kept(tmp_path)
    kept.may_know([Visitor(FERN, "Fern", Standing.YES)])
    kept.keep(FERN, voice_of(1)[None], None)
    world.house.desk.broken = "His record is damaged."
    me.post(f"/visitors/{FERN}/forget")
    world.house.desk.broken = None
    assert [x for x in (tmp_path / FOLDER).rglob("*") if x.is_file()]


@pytest.mark.parametrize("what", ["yes", "forget"])
def test_a_phone_thats_left_on_the_table_cant_do_either(
    world: World, me: TestClient, what: str
) -> None:
    learnt(world)
    world.now += FRESH + timedelta(seconds=1)
    answer = me.post(f"/visitors/{FERN}/{what}", data={"who": "adult"})
    assert "/prove" in answer.headers["location"]
    assert world.house.desk.learnt[FERN].visitor.standing is Standing.TODAY


def test_the_page_says_what_forgetting_leaves(world: World, me: TestClient) -> None:
    page = text(me.get("/visitors"))
    assert "There's nobody." in page.replace("&#39;", "'")
    assert "What they told him stays" in page
    assert "never an adult of this household" in page


def test_if_his_mind_cant_say_who_waits_the_first_page_says_so(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from robin.between import Cant

    def cant() -> list[Listed]:
        raise Cant("His record is busy.")

    monkeypatch.setattr(world.house.desk, "visitors", cant)
    page = text(me.get("/"))
    assert "Visitors he may know" in page and "His record is busy." in page


def test_while_he_learns_none_theres_no_such_page(world: World) -> None:
    site = Site("https://robin.example.org")
    app = pages(lambda: world.house.desk, world.accounts, site, world.log)
    assert not [path for _, path in ways(app) if "visitors" in path]
