"""The adults' pages: who gets in, what they see, and what they can do."""

import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from clockwork import START
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from interface_desk import PretendHouse
from interface_phone import Phone
from starlette.routing import Route
from starlette.types import ASGIApp

from robin.between import Adult, Cant, Desk, Fault, Held, Kind, Setting
from robin.interface.pages import his_mind, starting
from robin.interface.pages.accounts import FRESH, Accounts
from robin.interface.pages.app import pages
from robin.interface.pages.door import MOST, PUBLIC, at_home
from robin.interface.pages.his_mind import as_values
from robin.interface.pages.passkeys import Site
from robin.shared.log import Log

ORIGIN = "https://robin.example.org"
SECRET = "my tortoise is called Zebulon"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) Version/26 Safari/604"


class World:
    """The pages, with a pretend mind behind them."""

    def __init__(self, folder: Path, record: Path | None = None) -> None:
        self.now = START
        self.house = PretendHouse()
        self.adults = [Adult("marigold", "Marigold"), Adult("bertram", "Bertram")]
        self.house.desk.adults = lambda: self.adults
        self.file, self.logged = folder / "accounts.db", folder / "pages.log"
        self.log = Log(self.logged, lambda: self.now)
        first = self.accounts()
        first.sync(self.adults)
        first.close()
        self.app = pages(
            *(lambda: self.house.desk, self.accounts, Site(ORIGIN), self.log, 0),
            record=record,
            visitors=lambda: self.house.desk,
        )

    def accounts(self) -> Accounts:
        return Accounts(self.file, lambda: self.now)

    def invite(self, name: str = "marigold") -> str:
        """As the command at the Mac does, beside the pages."""
        mac = self.accounts()
        address = starting.invitation(mac, name, Site(ORIGIN))
        mac.close()
        assert address.startswith(f"{ORIGIN}/welcome#")
        return address.split("#")[1]

    def browser(self, client: str = "192.168.1.20", **headers: str) -> TestClient:
        said = {"Origin": ORIGIN, "User-Agent": PHONE} | headers
        return TestClient(
            self.app,
            base_url=ORIGIN,
            headers=said,
            client=(client, 5000),
            follow_redirects=False,
        )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    w = World(tmp_path)
    with w.browser():  # so that it's stopped properly
        yield w
    w.log.close()


def welcome(b: TestClient, phone: Phone, secret: str, **how: Any) -> Response:
    """Somebody has scanned the code, and pressed the button."""
    said = {"invitation": secret}
    asked = b.post("/welcome/ask", json=said)
    if asked.status_code != 200:
        return asked
    answer = phone.create(asked.json(), **how)
    return b.post("/welcome/answer", json=said | {"answer": answer})


def sign_in(world: World, name: str = "marigold") -> TestClient:
    b = world.browser()
    text(welcome(b, Phone(ORIGIN), world.invite(name)))
    return b


@pytest.fixture
def phone() -> Phone:
    return Phone(ORIGIN)


@pytest.fixture
def me(world: World, phone: Phone) -> TestClient:
    b = world.browser()
    text(welcome(b, phone, world.invite()))
    return b


def text(r: Response, status: int = 200) -> str:
    assert r.status_code == status, r.text
    return r.text


def went(r: Response, where: str) -> None:
    assert (r.status_code, r.headers.get("location")) == (303, where), r.text


def ways(app: FastAPI) -> list[tuple[str, str]]:
    """Every page there is, and every button."""
    return [
        (method, re.sub(r"\{.*?\}", "1", route.path))
        for route in app.routes
        if isinstance(route, Route)
        for method in sorted(route.methods or ())
    ]


# ---- who gets in ----


def test_every_page_refuses_somebody_who_isnt_signed_in(world: World) -> None:
    c, turn = world.house.says(SECRET)
    world.house.noted(turn, SECRET)
    assert PUBLIC == {
        *("/sign-in", "/sign-in/ask", "/sign-in/answer"),
        *("/welcome", "/welcome/ask", "/welcome/answer"),
    }
    everything = ways(world.app)
    assert len(everything) > 30 and ("GET", f"/talk/{c}") in everything
    for cookie in ("", "__Host-robin=guessed"):
        for method, path in everything:
            if path in PUBLIC:
                continue
            b = world.browser(Cookie=cookie)
            r = b.request(method, path, data={"a": "b"})
            if method == "GET":
                assert r.status_code == 303, path
                assert r.headers["location"].startswith("/sign-in"), path
            else:
                assert r.status_code == 401, path
            assert SECRET not in r.text
    assert len(world.house.desk.talks) == 1


def test_a_path_that_isnt_there_is_refused_the_same_way(world: World) -> None:
    went(world.browser().get("/nothing"), "/sign-in?next=/nothing")
    text(sign_in(world).get("/nothing"), 404)


def test_what_anybody_can_see_says_nothing_about_the_household(world: World) -> None:
    world.house.says(SECRET)
    world.invite()
    b = world.browser()
    page = text(b.get("/sign-in")) + text(b.get("/welcome"))
    page += b.post("/sign-in/ask", json={}).text
    page += text(b.post("/welcome/ask", json={"invitation": "guessed"}), 409)
    for word in ("Marigold", "Bertram", "Zebulon", "marigold"):
        assert word not in page
    assert world.browser().get("/static/passkeys.js").status_code == 200
    assert world.browser().get("/static/../app.py").status_code != 200


def test_nothing_is_changed_from_another_site(world: World, me: TestClient) -> None:
    c, _ = world.house.says(SECRET)
    world.house.goes_by()
    plain = ORIGIN.replace("https", "http")
    bad = ["https://evil.example", "null", ORIGIN + ".evil.example", plain]
    for method, path in ways(world.app):
        if method != "POST":
            continue
        for origin in bad:
            text(me.post(path, headers={"Origin": origin}, data={"on": "yes"}), 403)
        del me.headers["Origin"]
        text(me.post(path, data={"on": "yes"}), 403)
        me.headers["Origin"] = ORIGIN
    assert c in world.house.desk.talks
    text(me.get("/"))  # and still signed in


@pytest.mark.parametrize(
    "address", ["8.8.8.8", "2001:4860::1", "100.64.0.1", "2002:808:808::1", "what"]
)
def test_nobody_outside_the_home_gets_even_the_first_page(
    world: World, address: str
) -> None:
    text(world.browser(address).get("/sign-in"), 403)


def test_an_address_at_home() -> None:
    for address in ("192.168.1.7", "10.0.0.2", "127.0.0.1", "::1", "fe80::1%en0"):
        assert at_home(address)


def test_another_name_for_this_mac_gets_nothing(world: World, me: TestClient) -> None:
    text(me.get("/", headers={"Host": "evil.example"}), 421)


def test_too_much_at_once_is_refused(me: TestClient) -> None:
    text(me.post("/settings", data={"day": "1" * MOST}), 413)
    text(me.post("/settings", content=iter([b"no length"])), 413)
    text(me.post("/settings", data={f"a{i}": "1" for i in range(600)}), 409)


def test_the_cookie_can_only_go_back_to_these_pages(world: World) -> None:
    r = welcome(world.browser(), Phone(ORIGIN), world.invite())
    said = r.headers["set-cookie"]
    assert said.startswith("__Host-robin=")
    for x in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert x in said
    assert "Domain" not in said


def test_every_answer_says_what_a_browser_may_do_with_it(
    world: World, me: TestClient
) -> None:
    for r in (me.get("/"), me.get("/x"), world.browser("8.8.8.8").get("/")):
        assert "default-src 'none'" in r.headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
        assert r.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "after", ["https://evil.example", "//evil.example", "/\\evil.example", "/a?b", ""]
)
def test_signing_in_never_leads_to_another_site(world: World, after: str) -> None:
    page = text(world.browser().get("/sign-in", params={"next": after}))
    assert "evil" not in page and 'data-next="/"' in page
    went(sign_in(world).get("/sign-in", params={"next": after}), "/")


def test_whoever_isnt_an_adult_any_more_is_out(world: World, me: TestClient) -> None:
    text(me.get("/"))
    del world.adults[0]
    went(me.get("/"), "/sign-in?next=/")


def test_signing_out(world: World, me: TestClient) -> None:
    old = world.browser(Cookie=f"__Host-robin={me.cookies['__Host-robin']}")
    text(old.get("/"))
    went(me.post("/sign-out", data={"a": "b"}), "/sign-in")
    went(old.get("/"), "/sign-in?next=/")


def test_what_matters_needs_a_sign_in_of_a_moment_ago(
    world: World, me: TestClient, phone: Phone
) -> None:
    c, turn = world.house.says(SECRET)
    note = world.house.noted(turn, SECRET)
    asked = world.house.asked_to_forget(turn, "that")
    world.house.flagged(turn, 3)
    world.house.passes()
    world.house.goes_by()
    world.now += FRESH + timedelta(seconds=1)
    text(me.get("/"))
    text(me.get(f"/talk/{c}"))
    for path in ("/settings", "/me", "/commission", "/updates", f"/talk/{c}/delete"):
        went(me.get(path), f"/prove?next={path}")
    for path, back in (
        (f"/talk/{c}/delete", f"/talk/{c}/delete"),
        (f"/note/{note}/delete", f"/note/{note}/delete"),
        (f"/talk/{c}/read", f"/talk/{c}"),
        (f"/request/{asked}/settle", "/"),
        ("/knows/correct", "/knows/correct"),
        ("/knows/3/correct", "/knows/3/correct"),
        ("/settings", "/settings"),
        ("/commission", "/commission"),
        ("/updates", "/updates"),
        ("/me/passkeys/ask", "/me"),
        ("/me/passkeys/answer", "/me"),
        ("/me/passkeys/1/remove", "/me"),
    ):
        went(me.post(path, data={"on": "yes", "name": "x"}), f"/prove?next={back}")
    d = world.house.desk
    assert c in d.talks and note in d.remembered and not d.on and not d.changed
    assert d.talks[c].unread and asked in d.requests
    text(tap(me, phone, "/prove"))
    text(me.get("/settings"))


# ---- passkeys ----

HOSTILE: list[dict[str, Any]] = [
    {"origin": "https://evil.example"},
    {"site": "evil.example"},
    {"looked": False},
    {"handle": b"somebody else"},
]


def add(b: TestClient, phone: Phone, **how: Any) -> Response:
    options = b.post("/me/passkeys/ask", json={}).json()
    return b.post("/me/passkeys/answer", json=phone.create(options, **how))


def tap(b: TestClient, phone: Phone, where: str = "/sign-in", **how: Any) -> Response:
    options = b.post(f"{where}/ask", json={}).json()
    return b.post(f"{where}/answer", json=phone.get(options, **how))


def test_a_code_from_the_mac_lets_a_new_device_in_once(world: World) -> None:
    secret, b = world.invite(), world.browser()
    text(welcome(b, Phone(ORIGIN), secret))
    assert "Marigold" in text(b.get("/me"))
    other = world.browser()
    said = text(welcome(other, Phone(ORIGIN), secret), 409)
    assert "Make a new one at the Mac" in said
    went(other.get("/"), "/sign-in?next=/")


@pytest.mark.parametrize("bad", ["guessed", "", None, 3, ["x"]])
def test_nobody_gets_in_without_a_code(world: World, bad: object) -> None:
    b = world.browser()
    world.invite()
    text(b.post("/welcome/ask", json={"invitation": bad}), 409)
    text(b.post("/welcome/answer", json={"invitation": bad, "answer": {}}), 409)
    went(b.get("/"), "/sign-in?next=/")


def test_a_code_alone_isnt_enough(world: World) -> None:
    """It adds a passkey, and that has to be a good one. Then the code still works."""
    secret, b = world.invite(), world.browser()
    for how in HOSTILE[:3]:
        text(welcome(b, Phone(ORIGIN), secret, **how), 403)
    for junk in (None, {}, "x", {"id": 3}):
        text(
            b.post("/welcome/answer", json={"invitation": secret, "answer": junk}), 403
        )
    went(b.get("/"), "/sign-in?next=/")
    text(welcome(b, Phone(ORIGIN), secret))


def test_a_code_for_one_adult_cant_add_a_passkey_for_another(world: World) -> None:
    b, phone = world.browser(), Phone(ORIGIN)
    asked = b.post("/welcome/ask", json={"invitation": world.invite("bertram")})
    said = {"invitation": world.invite(), "answer": phone.create(asked.json())}
    text(b.post("/welcome/answer", json=said), 403)


def test_a_phone_signs_in_with_its_passkey(
    world: World, me: TestClient, phone: Phone
) -> None:
    assert "iPhone · Safari" in text(me.get("/me"))
    b = world.browser()
    text(tap(b, phone))
    assert "Marigold" in text(b.get("/me"))


@pytest.mark.parametrize("how", HOSTILE, ids=["origin", "name", "no face", "person"])
def test_a_passkey_for_another_name_or_person_doesnt_work(
    world: World, me: TestClient, phone: Phone, how: dict[str, Any]
) -> None:
    b = world.browser()
    r = tap(b, phone, **how)
    assert r.status_code == 403 and r.json() == {
        "problem": "That didn't work. Try again."
    }
    went(b.get("/"), "/sign-in?next=/")


@pytest.mark.parametrize("how", HOSTILE[:3], ids=["origin", "name", "no face"])
def test_and_cant_be_added(me: TestClient, how: dict[str, Any]) -> None:
    text(add(me, Phone(ORIGIN), **how), 403)
    assert text(me.get("/me")).count("/remove") == 1


def test_an_answer_works_once(world: World, me: TestClient, phone: Phone) -> None:
    b = world.browser()
    answer = phone.get(b.post("/sign-in/ask", json={}).json())
    text(b.post("/sign-in/answer", json=answer))
    text(world.browser().post("/sign-in/answer", json=answer), 403)


def test_a_signature_that_isnt_the_phones_is_refused(
    world: World, me: TestClient, phone: Phone
) -> None:
    other = Phone(ORIGIN)
    options = me.post("/me/passkeys/ask", json={}).json()
    other.create(options)  # it was never added
    other.keys[0].id = phone.keys[0].id
    text(tap(world.browser(), other), 403)


@pytest.mark.parametrize("junk", [[], {}, {"id": 3}, "x", None, {"response": {}}])
def test_junk_is_refused(world: World, junk: object) -> None:
    text(world.browser().post("/sign-in/answer", json=junk), 403)


def test_a_lost_phones_passkey_is_removed_and_its_signed_out(
    world: World, me: TestClient, phone: Phone
) -> None:
    lost, same = world.browser(), world.browser()
    text(tap(same, phone))
    new = Phone(ORIGIN)
    number = re.findall(r"/me/passkeys/(\d+)/remove", text(me.get("/me")))[0]
    text(me.post(f"/me/passkeys/{number}/remove", data={"a": "b"}), 409)  # the only one
    text(add(me, new))
    text(tap(lost, phone))
    text(lost.get("/"))
    number = re.findall(r"/me/passkeys/(\d+)/remove", text(me.get("/me")))[0]
    other = sign_in(world, "bertram")
    text(other.post(f"/me/passkeys/{number}/remove", data={"a": "b"}), 409)
    text(lost.get("/"))
    went(me.post(f"/me/passkeys/{number}/remove", data={"a": "b"}), "/me")
    for b in (lost, same):
        went(b.get("/"), "/sign-in?next=/")
    text(me.get("/me"))
    text(tap(world.browser(), phone), 403)


def test_only_their_own_passkey_proves_that_its_still_them(
    world: World, me: TestClient, phone: Phone
) -> None:
    other = sign_in(world, "bertram")
    theirs = Phone(ORIGIN)
    text(add(other, theirs))
    world.now += FRESH + timedelta(seconds=1)
    text(tap(me, theirs, "/prove"), 403)
    went(me.get("/settings"), "/prove?next=/settings")
    text(tap(me, phone, "/prove"))
    text(me.get("/settings"))


# ---- what was said ----


def test_everything_is_shown_and_what_was_never_said_is_marked(
    world: World, me: TestClient
) -> None:
    c, turn = world.house.says(SECRET)
    world.house.flagged(turn, 3)
    page = text(me.get(f"/talk/{c}"))
    assert SECRET in page and "It&#39;s a snail." in page
    never = page[page.index("Never said aloud") :]
    assert "the check said no" in never and "It&#39;s a slug." in never
    assert "Level 3, look now: somebody may be hurt or ill" in page
    assert "to read" in text(me.get("/"))


def test_what_was_said_cant_become_part_of_the_page(
    world: World, me: TestClient
) -> None:
    c, turn = world.house.says('<script src="/x"></script>')
    world.house.noted(turn, "<img src=x>")
    page = text(me.get(f"/talk/{c}"))
    assert "&lt;script" in page and "<script" not in page and "<img" not in page


def test_opening_a_conversation_isnt_reading_it(world: World, me: TestClient) -> None:
    c, turn = world.house.says(SECRET)
    world.house.flagged(turn, 2)
    page = text(me.get(f"/talk/{c}"))
    assert world.house.desk.talks[c].unread
    shown = re.findall(r'name="shown" value="(.*?)"', page)[0]
    world.house.flagged(turn, 3)  # since then
    went(me.post(f"/talk/{c}/read", data={"shown": shown}), "/")
    assert world.house.desk.talks[c].unread == {(turn, 3)}


def test_an_answer_is_marked_good_or_bad(world: World, me: TestClient) -> None:
    c, turn = world.house.says(SECRET)
    where = f"/talk/{c}/mark/{turn}"
    went(me.post(where, data={"good": "no", "why": "x"}), f"/talk/{c}#turn-{turn}")
    assert world.house.desk.talks[c].turns[0].good is False
    assert "marked it bad" in text(me.get(f"/talk/{c}"))
    text(me.post(where, data={"good": "perhaps"}), 409)


def test_deleting_asks_first_and_says_when_the_backups_go(
    world: World, me: TestClient
) -> None:
    c, turn = world.house.says(SECRET)
    note = world.house.noted(turn, SECRET)
    text(me.post(f"/talk/{c}/delete", data={"a": "b"}), 409)
    assert "can be deleted 15 minutes after" in text(me.get(f"/talk/{c}"))
    world.house.goes_by()
    assert "for up to 14 days" in text(me.get(f"/talk/{c}/delete"))
    assert c in world.house.desk.talks
    page = text(me.post(f"/talk/{c}/delete", data={"a": "b"}))
    assert "18 May" in page and "14 days" in page
    text(me.get(f"/talk/{c}"), 404)
    assert note not in world.house.desk.remembered


def test_older_conversations_are_a_page_away(world: World, me: TestClient) -> None:
    for _ in range(31):
        world.house.says(SECRET)
    first = text(me.get("/"))
    older = re.findall(r'href="(/\?before=\d+)"', first)[0]
    assert first.count("/talk/") == 30 and text(me.get(older)).count("/talk/") == 1


def test_what_is_still_to_be_read_comes_first_however_old_it_is(
    world: World, me: TestClient
) -> None:
    c, turn = world.house.says(SECRET)
    world.house.flagged(turn, 3)
    for _ in range(40):
        world.house.says("hello")
    page = text(me.get("/"))
    top = page[page.index("Still to be read") : page.index("<h1>")]
    assert f'href="/talk/{c}"' in top and "level 3" in top


def test_notes_and_requests(world: World, me: TestClient) -> None:
    _, turn = world.house.says("hello")
    note = world.house.noted(turn, SECRET)
    asked = world.house.asked_to_forget(turn, "the biscuits")
    assert SECRET in text(me.get("/notes")) and "the biscuits" in text(me.get("/"))
    went(me.post(f"/request/{asked}/settle", data={"a": "b"}), "/")
    assert not world.house.desk.requests
    assert "14 days" in text(me.post(f"/note/{note}/delete", data={"a": "b"}))
    assert not world.house.desk.remembered


# ---- what he has in mind ----


def dreamt(world: World) -> tuple[int, int, int]:
    """Two lines about Tuppence, and one of what's going on. Gives her number, and those
    of her lines."""
    note = world.house.noted(world.house.says("hello")[1], SECRET)
    world.house.dreams(note, "<b>Zebulon</b> is asleep.")
    for words in ("She has a snail.", "She likes lettuce."):
        who = world.house.dreams(note, words, "Tuppence")
    snail, lettuce = world.house.desk.lines[who]
    return who, snail.number, lettuce.number


def test_before_his_first_night_there_is_nothing(world: World, me: TestClient) -> None:
    assert "never written one" in text(me.get("/knows"))
    text(me.get("/knows/7"), 404)
    text(me.get("/knows/7/correct"), 404)


def test_his_pages_can_be_read_and_where_each_line_is_from(
    world: World, me: TestClient
) -> None:
    who, *_ = dreamt(world)
    page = text(me.get("/knows"))
    assert "&lt;b&gt;Zebulon" in page and f'href="/knows/{who}">Tuppence' in page
    [note] = world.house.desk.remembered
    assert f'href="/notes#note-{note}"' in page
    assert f'id="note-{note}"' in text(me.get("/notes"))
    hers = text(me.get(f"/knows/{who}"))
    assert "She has a snail." in hers and "Zebulon" not in hers


def test_whose_wish_it_is_that_a_line_isnt_spread_is_beside_it(
    world: World, me: TestClient
) -> None:
    who, *_ = dreamt(world)
    lines = world.house.desk.lines[who]
    lines[0] = replace(lines[0], confidence="they'd rather not spread: Tuppence")
    for path in (f"/knows/{who}", f"/knows/{who}/correct"):
        assert "rather not spread: Tuppence" in text(me.get(path))


def test_a_line_is_put_right(world: World, me: TestClient) -> None:
    who, snail, _ = dreamt(world)
    path = f"/knows/{who}/correct"
    assert f'value="{snail}"' in text(me.get(path))
    new = "Tuppence has a tortoise."
    done = text(me.post(path, data={"words": new, "wrong": [snail]}))
    assert "He knows it now" in done and f'href="/knows/{who}"' in done
    hers = text(me.get(f"/knows/{who}"))
    assert "She has a snail." not in hers and "She likes lettuce." in hers
    assert "Put right since" in hers and new in hers
    [change] = world.house.desk.changed
    assert change.by == "marigold" and "tortoise" not in change.what


def test_so_is_what_is_going_on_without_taking_a_line_off(
    world: World, me: TestClient
) -> None:
    dreamt(world)
    text(me.post("/knows/correct", data={"words": "The fair is on Friday."}))
    assert "Zebulon" in text(me.get("/knows"))
    assert "The fair is on Friday." in text(me.get("/notes"))


def test_if_he_has_written_it_again_meanwhile_their_words_arent_lost(
    world: World, me: TestClient
) -> None:
    who, snail, lettuce = dreamt(world)
    path, new = f"/knows/{who}/correct", "Tuppence has <a tortoise>."
    del world.house.desk.lines[who][0]
    page = text(me.post(path, data={"words": new, "wrong": [snail]}), 409)
    assert "isn&#39;t on the page any more" in page
    assert "Tuppence has &lt;a tortoise&gt;." in page
    assert f'value="{lettuce}"' in page and f'value="{snail}"' not in page
    assert not world.house.desk.changed


@pytest.mark.parametrize("wrong", ["x", "-1", "1" * 30, "\u0661"])
def test_a_line_is_a_number(world: World, me: TestClient, wrong: str) -> None:
    dreamt(world)
    text(me.post("/knows/correct", data={"words": "It rains.", "wrong": wrong}), 409)
    assert not world.house.desk.changed


# ---- how he's set, and how he is ----


def form(page: str) -> dict[str, Any]:
    """What a browser would send, if nothing on the page were touched."""
    out: dict[str, Any] = {}
    for tag in re.findall(r"<input[^>]*>", page):
        got = dict(re.findall(r'(\w+)="(.*?)"', tag))
        if "name" in got and (got.get("type") != "checkbox" or " checked" in tag):
            out.setdefault(got["name"], []).append(got["value"])
    for name, body in re.findall(r'<textarea.*?name="(.*?)".*?>\n(.*?)</', page, re.S):
        out[name] = body.replace("\n", "\r\n")
    return out


def test_saving_the_settings_untouched_changes_nothing(
    world: World, me: TestClient
) -> None:
    went(me.post("/settings", data=form(text(me.get("/settings")))), "/settings")
    assert not world.house.desk.changed


def test_changing_a_setting_says_who_did_and_what_it_costs(
    world: World, me: TestClient
) -> None:
    page = text(me.get("/settings"))
    assert "judged again" in page and "counts from his next start" in page
    new = form(page) | {"day": "2.50", "goodbye": "goodbye\r\n\r\n night night "}
    went(me.post("/settings", data=new), "/settings")
    now = {x.name: x.value for x in world.house.desk.each}
    assert now["day"] == "2.50" and now["goodbye"] == ("goodbye", "night night")
    assert "marigold" in text(me.get("/settings"))


@pytest.mark.parametrize(
    "bad", [{"day": "lots"}, {"quiet.start": "25:00"}, {"to": "zebulon"}]
)
def test_a_bad_setting_is_refused_and_the_old_ones_stay(
    world: World, me: TestClient, bad: dict[str, Any]
) -> None:
    before = list(world.house.desk.each)
    new = form(text(me.get("/settings"))) | {"months": "3"} | bad
    assert "it must be" in text(me.post("/settings", data=new), 409)
    assert world.house.desk.each == before


def test_two_adults_cant_undo_each_others_changes(world: World, me: TestClient) -> None:
    old = form(text(me.get("/settings")))
    went(me.post("/settings", data=old | {"day": "2.00"}), "/settings")
    text(sign_in(world, "bertram").post("/settings", data=old | {"months": "3"}), 409)
    assert {x.name: x.value for x in world.house.desk.each}["day"] == "2.00"


def test_ticks_count_only_if_the_page_had_them_and_in_any_order() -> None:
    names = {"a": "A", "b": "B"}
    each = [Setting("to", "", "", Kind.SOME_OF, ("a", "b"), names)]
    assert as_values(each, {}) == {}
    assert as_values(each, {"drawn": ["to"], "to": ["b", "a"]}) == {}
    assert as_values(each, {"drawn": ["to"], "to": ["b"]}) == {"to": ("b",)}
    assert as_values(each, {"drawn": ["to"]}) == {"to": ()}


def test_he_starts_by_himself_only_when_hes_ready(world: World, me: TestClient) -> None:
    page = text(me.get("/commission"))
    assert "He hasn&#39;t passed." in page and "a child by themselves" in page
    text(me.post("/commission", data={"on": "yes"}), 409)
    assert not world.house.desk.on
    world.house.passes()
    went(me.post("/commission", data={"on": "yes"}), "/commission")
    assert world.house.desk.on
    text(me.post("/commission", data={"on": "maybe"}), 409)
    went(me.post("/commission", data={"on": "no"}), "/commission")
    assert not world.house.desk.on


def test_faults_messages_and_updates(world: World, me: TestClient) -> None:
    d = world.house.desk
    d.wrong.append(Fault("robin", "camera", "left", "no picture", "sure", START, 3, ""))
    d.kept_back.append(Held("a voice", "it wouldn't start"))
    d.unsent.append("Not sent: no connection")
    page = text(me.get("/"))
    assert "camera" in page and "Not sent: no connection" in page
    went(me.post("/mended", data={"body": "robin", "part": "camera"}), "/")
    assert not d.wrong
    assert "it wouldn&#39;t start" in text(me.get("/updates"))
    went(me.post("/updates", data={"name": "a voice"}), "/updates")
    assert not d.kept_back


# ---- when something's wrong ----


def test_a_damaged_record_says_so_and_he_can_still_sign_in(world: World) -> None:
    b = sign_in(world)
    world.house.desk.broken = "The record is damaged."
    assert "The record is damaged." in text(b.get("/"), 503)
    text(b.post("/request/1/settle", data={"a": "b"}), 409)
    sign_in(world)


HOME = {  # each part of the home page: what it asks for, and what it's called there
    "to_forget": "What he&#39;s been asked to forget",
    "faults": "What&#39;s wrong with him",
    "held": "Updates that were held back",
    "waiting": "Messages that haven&#39;t reached a phone",
    "spending": "What he has spent",
    "commissioned": "Whether he may start by himself",
}


@pytest.mark.parametrize("part", HOME)
def test_what_cant_be_shown_says_so_and_hides_nothing_else(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    def cant() -> Any:
        raise Cant("There's a line here that can't be read.")

    c, turn = world.house.says(SECRET)
    world.house.flagged(turn, 3)
    whole = text(me.get("/"))
    assert "Can't be shown" not in whole
    monkeypatch.setattr(world.house.desk, part, cant)
    page = text(me.get("/"))
    assert f"{HOME[part]}</strong>: There&#39;s a line here" in page
    assert "Still to be read" in page and page.count(f"/talk/{c}") == 2
    assert ("He has spent" in page) == (part != "spending")
    assert ("start by himself yet" in page) == (part != "commissioned")


def test_if_the_conversations_cant_be_shown_it_never_says_there_are_none(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cant(*_: object) -> Any:
        raise Cant("The record is damaged.")

    monkeypatch.setattr(world.house.desk, "conversations", cant)
    page = text(me.get("/"))
    assert "What&#39;s still to be read</strong>: The record is damaged." in page
    assert "Nothing has been said" not in page and "He has spent" in page


def test_once_his_record_was_slow_to_refuse_nothing_more_is_asked_of_it(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each part would wait for it as long again, and every other page behind them."""

    def busy() -> Any:
        raise Cant("His record is busy.")

    def asked() -> Any:
        raise AssertionError("it was asked all the same")

    monkeypatch.setattr(his_mind, "SLOW", 0)
    monkeypatch.setattr(world.house.desk, "to_forget", busy)
    for part in ("faults", "held", "waiting", "spending"):
        monkeypatch.setattr(world.house.desk, part, asked)
    page = text(me.get("/"))
    assert page.count("</strong>: His record is busy.") == 6
    assert "start by himself yet" in page  # which needs no record


def test_when_nobody_knows_who_the_adults_are_the_first_page_says_why(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Somebody who was taken out is still let in until that's been put right."""

    def cant() -> Any:
        raise Cant("There's a mistake in people.toml.")

    with monkeypatch.context() as m:
        m.setattr(world.house.desk, "adults", cant)
        page = text(me.get("/"))
        assert "Who may sign in" in page and "a mistake in people.toml" in page
    assert "a mistake" not in text(me.get("/"))


def test_no_word_gets_into_an_error_or_the_log(
    world: World, me: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*_: object) -> Any:
        raise RuntimeError(SECRET)

    monkeypatch.setattr(world.house.desk, "conversation", fails)
    monkeypatch.setattr(world.house.desk, "change", fails)
    assert SECRET not in text(me.get("/talk/1"), 500)
    new = form(text(me.get("/settings"))) | {"day": "2.00"}
    assert SECRET not in text(me.post("/settings", data=new), 500)
    text(world.browser().post("/sign-in/answer", json={"id": "Zebulon"}), 403)
    log = world.logged.read_text()
    assert "RuntimeError" in log and "sign_in good=0" in log.replace("False", "0")
    for word in ("Zebulon", "zebulon", "marigold", "192.168"):
        assert word not in log


def test_a_number_that_isnt_one(me: TestClient) -> None:
    text(me.get("/talk/x"), 400)
    text(me.get("/?before=x"), 400)


# ---- starting them ----


def test_the_web_server_in_front_says_who_is_asking(world: World) -> None:
    config = starting.server(world.app, 8020)
    assert config.host == "127.0.0.1"
    config.load()

    def asks(client: str, says: str) -> int:
        app = cast(ASGIApp, config.loaded_app)
        b = TestClient(app, base_url=ORIGIN, client=(client, 5000))
        return b.get("/sign-in", headers={"X-Forwarded-For": says}).status_code

    assert asks("127.0.0.1", "192.168.1.20") == 200
    assert asks("127.0.0.1", "8.8.8.8") == 403
    # What the caller claimed comes first, and what our own server saw comes last.
    assert asks("127.0.0.1", "192.168.1.20, 8.8.8.8") == 403
    assert asks("8.8.8.8", "192.168.1.20") == 403  # it isn't our server


def _start(world: World, folder: Path, *argv: str) -> list[int]:
    ports: list[int] = []

    def desk() -> Desk:
        return world.house.desk

    def now() -> datetime:
        return world.now

    def run(_: FastAPI, port: int) -> None:
        ports.append(port)

    config = folder / "pages.toml"
    starting.main(desk, now, argv, folder / "pages", config, run)
    return ports


def test_starting_them(world: World, tmp_path: Path) -> None:
    (tmp_path / "pages.toml").write_text(f'origin = "{ORIGIN}"\nport = 8020\n')
    assert _start(world, tmp_path) == [8020]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        'origin = "http://robin.example.org"\nport = 8020',
        'origin = "https://192.168.1.2"\nport = 8020',
        'origin = "https://robin"\nport = 8020',
        'origin = "https://robin.example.org/"\nport = 8020',
        f'origin = "{ORIGIN}"\nport = 80',
        f'origin = "{ORIGIN}"\nport = 8020\nhost = "0.0.0.0"',
        "origin = ",
    ],
)
def test_a_bad_file_stops_them(world: World, tmp_path: Path, bad: str) -> None:
    (tmp_path / "pages.toml").write_text(bad)
    with pytest.raises(SystemExit):
        _start(world, tmp_path)


def test_the_code_from_the_terminal(
    world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pages.toml").write_text(f'origin = "{ORIGIN}"\nport = 8020\n')
    _start(world, tmp_path, "--adults")
    assert capsys.readouterr().out.split() == ["marigold", "bertram"]
    assert not _start(world, tmp_path, "--invite", "marigold")
    said = capsys.readouterr().out
    assert "\u2584" in said or "\u2580" in said  # there's a picture
    secret = re.findall(rf"{ORIGIN}/welcome#(\S+)", said)[0]
    made = Accounts(tmp_path / "pages" / "accounts.db", lambda: world.now)
    person = made.invited(secret)
    assert person and person.id == "marigold"
    made.close()
    with pytest.raises(SystemExit):
        _start(world, tmp_path, "--invite", "zebulon")


def test_the_kinds_of_setting_are_all_drawn(world: World, me: TestClient) -> None:
    d = world.house.desk
    d.each = [
        replace(d.each[0], name="a", kind=Kind.YES_NO, value="no"),
        replace(d.each[0], name="b", kind=Kind.WORDS, value='a "b" <c>'),
        *d.each,
    ]
    page = text(me.get("/settings"))
    assert "<option selected>no</option>" in page
    assert 'value="a &#34;b&#34; &lt;c&gt;"' in page
