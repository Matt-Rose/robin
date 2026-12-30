"""The adults' page about driving, and the plan of the home. A stop goes straight to his
program, and it never looks as if he had been stopped when he hasn't."""

import asyncio
import tempfile
import threading
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from interface_legs import Walk
from interface_maps import a_floor
from test_interface_pages import World, sign_in, text, went

from robin.between import Order, Why
from robin.body.wire import Allow, Clear, Drive
from robin.interface.maps import Maps
from robin.interface.pages.accounts import FRESH
from robin.interface.reins import NAME, Reins


class Home:
    def __init__(self, folder: Path) -> None:
        self.world = World(folder, folder)
        self.maps = Maps(folder / "maps")
        a_floor(folder / "maps/ground")
        self.folder = folder
        self.walk = Walk()

    @contextmanager
    def his_program(self) -> Generator[None]:
        """At the other end of the socket, in a thread of its own."""
        over, loop = asyncio.Event(), asyncio.new_event_loop()

        async def serve() -> None:
            async with Reins(self.walk.legs).listening(self.folder):
                await over.wait()

        thread = threading.Thread(target=lambda: loop.run_until_complete(serve()))
        thread.start()
        until = time.monotonic() + 5
        while not (self.folder / "run" / NAME).exists() and time.monotonic() < until:
            time.sleep(0.01)
        try:
            yield
        finally:
            loop.call_soon_threadsafe(over.set)
            thread.join()
            loop.close()


@pytest.fixture
def home() -> Iterator[Home]:
    # A socket's whole name may only be 104 long, and pytest's folders are longer.
    with tempfile.TemporaryDirectory(dir="/tmp") as f:
        h = Home(Path(f))
        with h.world.browser():
            yield h
        h.world.log.close()


@pytest.fixture
def me(home: Home) -> TestClient:
    return sign_in(home.world)


# ---- stop, allow and clear ----


def test_stop_reaches_his_wheels_and_is_written_down_afterwards(
    home: Home, me: TestClient
) -> None:
    home.walk.set_off()
    with home.his_program():
        assert "on his way" in text(me.get("/drive"))
        assert "been told to stop" in text(me.post("/drive/stop"))
    _, last = home.walk.body.said[-1]
    assert isinstance(last, Drive) and not last.speed and not last.turn
    assert home.walk.went[-1].why is Why.PAGE
    assert home.world.house.desk.driven == [("marigold", Order.STOP)]


def test_a_stop_doesnt_wait_for_his_record(home: Home, me: TestClient) -> None:
    home.walk.set_off()
    asked, stands = threading.Event(), threading.Event()

    def locked() -> list[object]:
        asked.set()
        assert stands.wait(20)  # his record is locked until his wheels stand still
        return []

    home.world.house.desk.adults = locked  # type: ignore[method-assign]
    with home.his_program():
        other = threading.Thread(target=lambda: home.world.browser().get("/drive"))
        other.start()
        assert asked.wait(5)
        # The answer comes only once it's been written down, and he doesn't wait for it.
        stop = threading.Thread(target=lambda: me.post("/drive/stop"))
        stop.start()
        while home.walk.legs.going:
            assert stop.is_alive()
            time.sleep(0.005)
        assert stop.is_alive()
        stands.set()
        stop.join()
        other.join()


def test_if_he_doesnt_answer_it_says_so_in_big_letters(
    home: Home, me: TestClient
) -> None:
    assert "doesn't answer" in text(me.get("/drive"))
    for button in "stop", "forbid":
        page = text(me.post(f"/drive/{button}"), 503)
        assert "NOT been told" in page and "button on his back" in page
        assert "been told to stop" not in page
    text(me.post("/drive/allow"), 503)
    assert not home.world.house.desk.driven


def test_if_no_body_is_there_he_hasnt_been_told_either(
    home: Home, me: TestClient
) -> None:
    home.walk.legs.here(None)
    with home.his_program():
        assert "switched on" in text(me.get("/drive"))
        assert "NOT been told" in text(me.post("/drive/stop"), 503)


def test_nobody_who_isnt_signed_in_can_ask_for_any(home: Home) -> None:
    home.walk.set_off()
    said = len(home.walk.body.said)
    with home.his_program():
        for button in "stop", "allow", "forbid", "clear", "go":
            text(home.world.browser().post(f"/drive/{button}"), 401)
    assert len(home.walk.body.said) == said and home.walk.legs.going


def test_somebody_who_was_taken_out_can_no_longer_allow_it(
    home: Home, me: TestClient
) -> None:
    del home.world.adults[0]
    with home.his_program():
        text(me.post("/drive/allow"), 401)
    assert not any(isinstance(m, Allow) for _, m in home.walk.body.said)


def test_allow_and_forbid(home: Home, me: TestClient) -> None:
    home.walk.body.allowed = False
    home.walk.run(0.1)
    with home.his_program():
        assert "may not drive yet" in text(me.get("/drive"))
        text(me.post("/drive/allow"))
        assert home.walk.body.allowed
        text(me.post("/drive/forbid"))
        assert not home.walk.body.allowed
    asked = [what for _, what in home.world.house.desk.driven]
    assert asked == [Order.ALLOW, Order.FORBID]


def test_clear_only_for_somebody_who_has_looked(home: Home, me: TestClient) -> None:
    home.walk.body.stop, home.walk.body.because = 7, ("bump left",)
    home.walk.run(0.1)
    with home.his_program():
        assert 'name="looked"' in text(me.get("/drive"))
        for form in {"stop": "7"}, {"stop": "7", "looked": "no"}, {"looked": "yes"}:
            text(me.post("/drive/clear", data=form), 409)
        text(me.post("/drive/clear", data={"stop": "6", "looked": "yes"}), 503)
        assert not any(isinstance(m, Clear) for _, m in home.walk.body.said)
        text(me.post("/drive/clear", data={"stop": "7", "looked": "yes"}))
    assert home.walk.body.stop == 0


def test_if_it_cant_be_written_down_the_page_says_so(
    home: Home, me: TestClient
) -> None:
    home.walk.set_off()
    text(me.get("/drive"))
    home.world.house.desk.broken = "his record is damaged"
    with home.his_program():
        text(me.post("/drive/stop"))
    assert not home.walk.legs.going
    home.world.house.desk.broken = None
    assert "isn&#39;t written down" in text(me.get("/drive"))


def test_go_is_asked_of_his_mind(home: Home, me: TestClient) -> None:
    assert ">the plant</button>" in text(me.get("/drive"))
    went(me.post("/drive/go", data={"place": "the plant"}), "/drive")
    assert home.world.house.desk.sent == [("marigold", "the plant")]
    text(me.post("/drive/go", data={"place": "the moon"}), 409)


# ---- the plan ----


def test_the_plan_wants_a_recent_sign_in(home: Home, me: TestClient) -> None:
    home.world.now += FRESH + timedelta(seconds=1)
    for page in "/plan", "/plan/ground", "/plan/ground/picture":
        where = me.get(page).headers["location"]
        assert where.startswith("/prove?next=")


def touch(me: TestClient, across: float, down: float, **form: str) -> str:
    form |= {"at.x": str(across), "at.y": str(down)}
    r = me.post("/plan/ground", data=form)
    if r.status_code == 303:
        return ""
    return text(r)


def test_a_place_is_named_where_the_plan_was_touched(
    home: Home, me: TestClient
) -> None:
    assert me.get("/plan/ground/picture").content.startswith(b"\x89PNG")
    # The invented floor is 100 cells by 80, each 50 mm, from (-1, -2).
    assert touch(me, 60, 210, what="place", name="  the  sofa ") == ""
    floor = home.maps.floor()
    assert floor and floor.places["the sofa"] == pytest.approx((0.0, -1.5))
    assert "the sofa" in text(me.get("/plan/ground"))
    me.post("/plan/ground", data={"what": "unname", "name": "the sofa"})
    floor = home.maps.floor()
    assert floor and "the sofa" not in floor.places


def test_a_mark_takes_two_touches(home: Home, me: TestClient) -> None:
    page = touch(me, 60, 210, what="mark")
    assert "opposite corner" in page
    first = page.split('name="first" value="')[1].split('"')[0]
    assert touch(me, 120, 180, what="mark", first=first) == ""
    floor = home.maps.floor()
    assert floor and floor.over(0.5, -1.25) and not floor.over(1.1, -1.25)
    assert "1.0 by 0.5 m" in text(me.get("/plan/ground"))
    assert me.get("/plan/ground/picture").status_code == 200
    r = me.post(
        "/plan/ground",
        data={"what": "place", "name": "in it", "at.x": "90", "at.y": "195"},
    )
    text(r, 409)
    me.post("/plan/ground", data={"what": "unmark", "number": "0"})
    floor = home.maps.floor()
    assert floor and not floor.marks


def test_somebody_shows_him_where_he_is(home: Home, me: TestClient) -> None:
    page = touch(me, 60, 210, what="here")
    first = page.split('name="first" value="')[1].split('"')[0]
    touch(me, 60, 150, what="here", first=first)
    floor = home.maps.floor()
    assert floor and floor.stands
    s = floor.stands
    assert (s.x, s.y, s.heading) == pytest.approx((0, -1.5, 1.5708), abs=0.001)


@pytest.mark.parametrize(
    "form",
    [
        {},
        {"what": "place", "name": "x"},
        {"what": "place", "name": "", "at.x": "5", "at.y": "5"},
        {"what": "place", "name": "<b>", "at.x": "5", "at.y": "5"},
        {"what": "place", "name": "x", "at.x": "5000", "at.y": "5"},
        {"what": "place", "name": "x", "at.x": "nan", "at.y": "5"},
        {"what": "mark", "first": "nan 1", "at.x": "5", "at.y": "5"},
        {"what": "mark", "first": "", "at.x": "5", "at.y": "5"},
        {"what": "unmark", "number": "9"},
        {"what": "everything"},
    ],
)
def test_nonsense_changes_nothing(
    form: dict[str, str], home: Home, me: TestClient
) -> None:
    before = home.maps.floor()
    text(me.post("/plan/ground", data=form), 409)
    assert home.maps.floor() == before


def test_a_floor_that_there_isnt(home: Home, me: TestClient) -> None:
    for floor in "attic", "%2e%2e%2faccounts.db":
        assert me.get(f"/plan/{floor}").status_code in (404, 409, 503)


def test_which_floor_hes_on(home: Home, me: TestClient) -> None:
    a_floor(home.folder / "maps/upstairs")
    assert home.maps.here is None
    went(me.post("/plan/upstairs/here"), "/plan")
    assert home.maps.here == "upstairs"
    assert "He's on this floor.</strong>" in text(me.get("/plan"))


def test_nothing_of_the_home_is_in_the_log(home: Home, me: TestClient) -> None:
    touch(me, 60, 210, what="place", name="the secret room")
    (home.folder / "maps/ground/floor.json").write_text('{"places": {"the secret')
    text(me.get("/plan/ground"), 503)
    page = text(me.get("/drive"))
    assert "secret" not in page and "Can&#39;t" not in page
    assert "secret" not in home.world.logged.read_text()
