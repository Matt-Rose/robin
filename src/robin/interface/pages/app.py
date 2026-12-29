"""The adults' pages, as a web server answers for them.

    app = pages(desks, accounts, Site("https://robin.example.org"), log)

**Nothing is shown to anybody who isn't signed in.** That's decided in one place,
`_guard`, for every path but those in PUBLIC, so a page that's forgotten is refused, and
not open. It also refuses whoever isn't at home, another name than the pages' own, and
anything sent from another site. What can't be undone needs a sign-in of the last
quarter of an hour: `fresh`.

What's shown comes from the mind through `Desk`, and what goes wrong there comes as
`Cant`. Nothing here is written to the log but kinds, places and counts.
"""

import asyncio
import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date, datetime
from ipaddress import ip_address, ip_network
from pathlib import Path
from time import monotonic
from typing import Any, cast
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from starlette.background import BackgroundTask

from robin.between import Cant, Desk, Desks, Kind, Order, Setting, Value
from robin.interface.maps import Floor, Maps, NoMap
from robin.interface.pages import plan
from robin.interface.pages.accounts import (
    LONGEST_IN,
    Accounts,
    Person,
    Refused,
    Session,
)
from robin.interface.pages.passkeys import No, Passkeys, Site
from robin.interface.reins import Now, Silent, ask
from robin.shared.log import Event, Log

HERE = Path(__file__).parent
PUBLIC = frozenset(
    f"/{page}{step}"
    for page in ("sign-in", "welcome")
    for step in ("", "/ask", "/answer")
)
STOP = "/drive/stop"  # waits for nothing but whether somebody's signed in
STATIC = "/static/"  # the look of the pages, and passkeys.js. The same for everybody
MOST = 64 << 10  # bytes that anybody may send
NOBODY = "He knows nobody with that number."
SOME = 30  # conversations on a page
SLOW = 2.0  # s. A refusal that took longer waited for his record, and so would the next
ALL = 10_000  # and the most that are looked through for one that's still to be read
AGAIN = 60.0  # s between looking who the adults are
HOME = [
    ip_network(x)
    for x in (
        *("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"),
        *("::1/128", "fc00::/7", "fe80::/10"),
    )
]
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'"
    "; img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'"
    "; frame-ancestors 'none'",
    "Cache-Control": "no-store",
    # Not "no-referrer": then a browser won't say which site a form was sent from.
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
type Next = Callable[[Request], Awaitable[Response]]


class Lane[T]:
    """A thread of its own for something that has to stay in one. It's made there."""

    def __init__(self, make: Callable[[], T]) -> None:
        self._make, self._thing = make, cast(T | None, None)
        self._pool = ThreadPoolExecutor(1)

    def _do[R](self, what: Callable[[T], R]) -> R:
        if self._thing is None:
            self._thing = self._make()
        return what(self._thing)

    async def close(self, how: Callable[[T], None]) -> None:
        if self._thing is not None:
            await self(how)
        self._pool.shutdown()

    async def __call__[R](self, what: Callable[[T], R]) -> R:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, self._do, what)


class Stale(Exception):
    """They signed in a while ago, so they have to prove that it's still them. Then they
    go on to `after`."""

    def __init__(self, after: str) -> None:
        super().__init__()
        self.after = after


def fresh(request: Request, after: str | None = None) -> str:
    """Who it is, if they've just signed in."""
    session = _session(request)
    if not session.fresh:
        raise Stale(after or request.url.path)
    return session.person.id


def _session(request: Request) -> Session:
    return request.state.session


def _by(request: Request) -> str:
    return _session(request).person.id


def _path(text: str) -> str:
    """Where to go next. Only ever a page of ours."""
    return text if re.fullmatch(r"/([a-z0-9-]+(/[a-z0-9-]+)*)?", text) else "/"


def at_home(address: str) -> bool:
    """An address that nobody outside can have."""
    try:
        it = ip_address(address.split("%")[0])
    except ValueError:
        return False
    return any(it in x for x in HOME)


# What a device calls itself, in as many words as an adult needs. The whole of it says
# more than that. The order matters: most of them also say "Safari".
_DEVICES = "iPhone", "iPad", "Android", "Macintosh", "Windows", "Linux"
_BROWSERS = {"Edg": "Edge", "Firefox": "Firefox", "FxiOS": "Firefox", "CriOS": "Chrome",
             "Chrome": "Chrome", "Safari": "Safari"}  # fmt: skip


def device(request: Request) -> str:
    said = request.headers.get("user-agent", "")
    what = next((x for x in _DEVICES if x in said), "A device")
    browser = next((v for k, v in _BROWSERS.items() if k in said), "")
    return " · ".join(x for x in (what.replace("Macintosh", "Mac"), browser) if x)


async def _form(request: Request) -> dict[str, list[str]]:
    text = (await request.body()).decode("utf-8", "replace")
    try:
        return parse_qs(text, keep_blank_values=True, max_num_fields=500)
    except ValueError:
        raise Refused("That's too much at once.") from None


async def _one(request: Request, name: str) -> str:
    return (await _form(request)).get(name, [""])[0]


async def _answer(request: Request) -> Mapping[str, Any]:
    try:
        given: object = await request.json()
    except ValueError:
        raise No from None
    if not isinstance(given, dict):
        raise No
    return cast(Mapping[str, Any], given)


def _invited(accounts: Accounts, given: Mapping[str, Any]) -> Person:
    secret = given.get("invitation")
    person = accounts.invited(secret) if isinstance(secret, str) else None
    if person is None:
        raise Refused("That code doesn't work any more. Make a new one at the Mac.")
    return person


def as_values(each: list[Setting], form: Mapping[str, list[str]]) -> dict[str, Value]:
    """Only what was changed, so that nothing else is written. A list of boxes with none
    ticked sends nothing, so the page says in `drawn` that it had them."""
    out: dict[str, Value] = {}
    for x in each:
        given = form.get(x.name)
        if x.kind is Kind.SOME_OF and x.name in form.get("drawn", []):
            ticked = tuple(given or ())
            if {*ticked} != {*x.value}:
                out[x.name] = ticked
        elif given is None or x.kind is Kind.SOME_OF:
            continue
        elif x.kind is Kind.WORD_LIST:
            lines = tuple(y.strip() for y in given[0].splitlines() if y.strip())
            if lines != tuple(x.value):
                out[x.name] = lines
        elif given[0].strip() != x.value:
            out[x.name] = given[0].strip()
    return out


def _when(t: datetime) -> str:
    return f"{t.astimezone():%a %-d %b %Y, %H:%M}"


def _day(on: date) -> str:
    return f"{on:%A %-d %B}"


def _clock(t: datetime) -> str:
    return f"{t.astimezone():%H:%M}"


def _templates() -> Environment:
    env = Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=True,  # so nothing that's said to him can be a page of its own
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    filters: dict[str, Any] = env.filters
    filters |= {"when": _when, "clock": _clock, "day": _day}
    return env


def pages(
    desks: Desks,
    accounts: Callable[[], Accounts],
    site: Site,
    log: Log,
    again: float = AGAIN,
    record: Path | None = None,  # its folder: his program answers there, and his maps
) -> FastAPI:
    desk, who = Lane(desks), Lane(accounts)

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncGenerator[None]:
        yield
        await who.close(lambda a: a.close())
        await desk.close(lambda _: None)

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=life)
    app.mount(STATIC.rstrip("/"), StaticFiles(directory=HERE / "static"))
    env = _templates()
    safe = site.origin.startswith("https://")
    cookie = "__Host-robin" if safe else "robin"  # a browser then insists on TLS
    looked = [-again]
    unwritten: list[str] = []  # what was asked of his wheels, and isn't in the record
    unsure = [""]  # why the mind couldn't say who the adults are, if it couldn't

    def show(
        request: Request, name: str, status: int = 200, **what: Any
    ) -> HTMLResponse:
        session: Session | None = getattr(request.state, "session", None)
        page = env.get_template(f"{name}.html").render(
            me=session and session.person, Kind=Kind, path=request.url.path, **what
        )
        return HTMLResponse(page, status)

    def problem(request: Request, status: int, text: str) -> Response:
        if request.url.path.endswith(("/ask", "/answer")):
            return JSONResponse({"problem": text}, status)
        return show(request, "problem", status, text=text)

    def go(path: str) -> Response:
        return RedirectResponse(path, 303)

    def signed_in(answer: Response, token: str) -> Response:
        answer.set_cookie(
            cookie,
            token,
            max_age=int(LONGEST_IN.total_seconds()),
            secure=safe,
            httponly=True,
            samesite="strict",
        )
        return answer

    # ---- who may come in ----

    async def sync() -> None:
        """Who the adults are. If the mind can't say, it's those that it said last."""
        now = asyncio.get_running_loop().time()
        if now - looked[0] < again:
            return
        try:
            adults = await desk(lambda d: d.adults())
        except Cant as e:
            # Whoever was taken out stays signed in meanwhile. The first page says so.
            unsure[0] = str(e)
            return
        unsure[0] = ""
        await who(lambda a: a.sync(adults))
        looked[0] = now

    async def refusal(request: Request) -> Response | None:
        path = request.url.path
        request.state.session = None
        if not at_home(request.client.host if request.client else ""):
            return problem(request, 403, "These pages are only for at home.")
        if request.headers.get("host") != site.host:
            return problem(request, 421, "These pages have another name.")
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("origin") != site.origin:
                return problem(request, 403, "That came from another site.")
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or int(size) > MOST:
                return problem(request, 413, "That's too much at once.")
        if path.startswith(STATIC):
            return None
        if path != STOP:
            await sync()
        if token := request.cookies.get(cookie):
            request.state.session = await who(lambda a: a.session(token))
        if request.state.session is not None or path in PUBLIC:
            return None
        if request.method in ("GET", "HEAD"):
            return go(f"/sign-in?next={quote(_path(path))}")
        return problem(request, 401, "You aren't signed in any more.")

    async def guard(request: Request, call_next: Next) -> Response:
        try:
            answer = await refusal(request) or await call_next(request)
        except Exception as e:
            log.crash(e)
            answer = problem(
                request, 500, "Something went wrong here. It's in the log."
            )
        for name, value in HEADERS.items():
            answer.headers[name] = value
        return answer

    app.middleware("http")(guard)

    async def cant(request: Request, e: Exception) -> Response:
        return problem(request, 503 if request.method == "GET" else 409, str(e))

    async def no(request: Request, _: Exception) -> Response:
        return problem(request, 403, "That didn't work. Try again.")

    async def stale(request: Request, e: Exception) -> Response:
        after = e.after if isinstance(e, Stale) else "/"
        return go(f"/prove?next={quote(_path(after))}")

    async def missing(request: Request, _: Exception) -> Response:
        return problem(request, 404, "There's nothing here.")

    async def odd(request: Request, _: Exception) -> Response:
        return problem(request, 400, "That isn't something that these pages ask.")

    app.add_exception_handler(Cant, cant)
    app.add_exception_handler(Refused, cant)
    app.add_exception_handler(No, no)
    app.add_exception_handler(Stale, stale)
    app.add_exception_handler(RequestValidationError, odd)
    app.add_exception_handler(404, missing)
    app.add_exception_handler(405, missing)

    # ---- signing in ----

    @app.get("/sign-in")
    async def _(request: Request, next: str = "/") -> Response:
        if request.state.session:
            return go(_path(next))
        return show(request, "sign-in", next=_path(next))

    @app.post("/sign-in/ask")
    async def _(request: Request) -> Response:
        return JSONResponse(await who(lambda a: Passkeys(a, site).ask()))

    @app.post("/sign-in/answer")
    async def _(request: Request) -> Response:
        answer = await _answer(request)

        def check(a: Accounts) -> str:
            return a.open(Passkeys(a, site).answered(answer))

        try:
            token = await who(check)
        except No:
            log.note(Event.SIGN_IN, good=False)
            raise
        log.note(Event.SIGN_IN, good=True)
        return signed_in(JSONResponse({}), token)

    # A new device. What comes after the # in the address is the invitation, and a
    # browser never sends that by itself: passkeys.js puts it in with the rest.

    @app.get("/welcome")
    async def _(request: Request) -> Response:
        return show(request, "welcome")

    @app.post("/welcome/ask")
    async def _(request: Request) -> Response:
        given = await _answer(request)
        return JSONResponse(
            await who(lambda a: Passkeys(a, site).add(_invited(a, given)))
        )

    @app.post("/welcome/answer")
    async def _(request: Request) -> Response:
        given = await _answer(request)

        def check(a: Accounts) -> str:
            person = _invited(a, given)
            Passkeys(a, site).added(person, given.get("answer"), device(request))
            a.accepted(person)
            return a.open(person)

        try:
            token = await who(check)
        except No:
            log.note(Event.SIGN_IN, good=False)
            raise
        log.note(Event.SIGN_IN, good=True)
        return signed_in(JSONResponse({}), token)

    @app.post("/sign-out")
    async def _(request: Request) -> Response:
        session = _session(request)
        await who(lambda a: a.sign_out(session))
        answer = go("/sign-in")
        answer.delete_cookie(cookie, secure=safe, httponly=True, samesite="strict")
        return answer

    @app.get("/prove")
    async def _(request: Request, next: str = "/") -> Response:
        return show(request, "prove", next=_path(next))

    @app.post("/prove/ask")
    async def _(request: Request) -> Response:
        me = _session(request).person
        return JSONResponse(await who(lambda a: Passkeys(a, site).ask(me)))

    @app.post("/prove/answer")
    async def _(request: Request) -> Response:
        session, answer = _session(request), await _answer(request)

        def check(a: Accounts) -> None:
            Passkeys(a, site).answered(answer, session.person)
            a.prove(session)

        await who(check)
        return JSONResponse({})

    # ---- how I sign in ----

    @app.get("/me")
    async def _(request: Request) -> Response:
        fresh(request)
        me = _by(request)
        have = await who(lambda a: a.passkeys(me))
        return show(request, "me", passkeys=have)

    @app.post("/me/passkeys/ask")
    async def _(request: Request) -> Response:
        fresh(request, "/me")
        me = _session(request).person
        return JSONResponse(await who(lambda a: Passkeys(a, site).add(me)))

    @app.post("/me/passkeys/answer")
    async def _(request: Request) -> Response:
        fresh(request, "/me")
        me, answer = _session(request).person, await _answer(request)
        await who(lambda a: Passkeys(a, site).added(me, answer, device(request)))
        return JSONResponse({})

    @app.post("/me/passkeys/{number}/remove")
    async def _(request: Request, number: int) -> Response:
        fresh(request, "/me")
        session = _session(request)
        await who(lambda a: a.remove_passkey(session, number))
        return go("/me")

    # ---- what was said ----

    @app.get("/")
    async def _(request: Request, before: int | None = None) -> Response:
        def look(d: Desk) -> dict[str, Any]:
            parts: dict[str, Callable[[], Any]] = {
                # However old: otherwise newer ones would push it off the page.
                "unread": lambda: [t for t in d.conversations(None, ALL) if t.unread],
                "requests": d.to_forget,
                "faults": d.faults,
                "held": d.held,
                "waiting": d.waiting,
                "talks": lambda: d.conversations(before, SOME),
                "spending": d.spending,
                "commissioned": d.commissioned,
            }
            # Each by itself, so that one that can't be had hides none of the others. It
            # has to say so: a part that's only missing would look like nothing to read.
            found: dict[str, Any] = dict.fromkeys(parts)
            cant: dict[str, Cant] = {}
            slow: Cant | None = None
            for name, part in parts.items():
                if slow and name != "commissioned":  # which needs no record
                    cant[name] = slow
                    continue
                began = monotonic()
                try:
                    found[name] = part()
                except Cant as e:
                    cant[name] = e
                    if monotonic() - began >= SLOW:
                        slow = e
            if len(cant) == len(parts):
                raise cant["unread"]
            why = {name: str(e) for name, e in cant.items()}
            return found | {"cant": why | ({"adults": unsure[0]} if unsure[0] else {})}

        return show(request, "home", some=SOME, before=before, **await desk(look))

    @app.get("/talk/{number}")
    async def _(request: Request, number: int) -> Response:
        talk, notes = await desk(lambda d: (d.conversation(number), d.notes(number)))
        if talk is None:
            return problem(request, 404, "There's no conversation with that number.")
        return show(request, "talk", talk=talk, notes=notes)

    @app.post("/talk/{number}/read")
    async def _(request: Request, number: int) -> Response:
        # It can't be undone, and the conversation may be deleted by itself after it.
        by, shown = fresh(request, f"/talk/{number}"), await _one(request, "shown")
        await desk(lambda d: d.read(by, number, shown))
        return go("/")

    @app.post("/talk/{number}/mark/{turn}")
    async def _(request: Request, number: int, turn: int) -> Response:
        form = await _form(request)
        good, why = (form.get(x, [""])[0] for x in ("good", "why"))
        if good not in ("yes", "no"):
            raise Refused("Was it good, or bad?")
        await desk(lambda d: d.mark(_by(request), turn, good == "yes", why.strip()))
        return go(f"/talk/{number}#turn-{turn}")

    @app.get("/talk/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return show(request, "delete", what="conversation", number=number)

    @app.post("/talk/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request)
        gone = await desk(lambda d: d.delete(by, number))
        return show(request, "deleted", gone=gone)

    # ---- what he remembers ----

    @app.get("/notes")
    async def _(request: Request) -> Response:
        return show(request, "notes", notes=await desk(lambda d: d.notes()))

    @app.get("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return show(request, "delete", what="note", number=number)

    @app.post("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request)
        gone = await desk(lambda d: d.delete_note(by, number))
        return show(request, "deleted", gone=gone)

    # ---- what he has in mind ----

    @app.get("/knows")
    async def _(request: Request) -> Response:
        page, people = await desk(lambda d: (d.his_page(None), d.known()))
        return show(request, "knows", page=page, people=people)

    async def putting_right(
        request: Request, person: int | None, words: str = "", why: str = ""
    ) -> Response:
        page = await desk(lambda d: d.his_page(person))
        if page is None:
            return problem(request, 404, NOBODY)
        return show(request, "correct", page=page, words=words, why=why)

    async def put_it_right(request: Request, person: int | None) -> Response:
        by, form = fresh(request), await _form(request)
        words = form.get("words", [""])[0]
        lines = form.get("wrong", [])
        if not all(re.fullmatch("[0-9]{1,18}", x) for x in lines):
            raise Refused("Which lines are wrong?")
        wrong = {int(x) for x in lines}
        try:
            await desk(lambda d: d.correct(by, person, words, wrong))
        except Cant as e:  # they needn't write it all again
            answer = await putting_right(request, person, words, str(e))
            answer.status_code = max(answer.status_code, 409)
            return answer
        return show(request, "corrected", person=person)

    @app.get("/knows/correct")
    async def _(request: Request) -> Response:
        fresh(request)
        return await putting_right(request, None)

    @app.post("/knows/correct")
    async def _(request: Request) -> Response:
        return await put_it_right(request, None)

    @app.get("/knows/{number}")
    async def _(request: Request, number: int) -> Response:
        page = await desk(lambda d: d.his_page(number))
        if page is None:
            return problem(request, 404, NOBODY)
        return show(request, "knows", page=page, people=[])

    @app.get("/knows/{number}/correct")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return await putting_right(request, number)

    @app.post("/knows/{number}/correct")
    async def _(request: Request, number: int) -> Response:
        return await put_it_right(request, number)

    @app.post("/request/{number}/settle")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request, "/")
        await desk(lambda d: d.settle(by, number))
        return go("/")

    # ---- how he's set, and how he is ----

    @app.get("/settings")
    async def _(request: Request) -> Response:
        fresh(request)
        settings, changes = await desk(lambda d: (d.settings(), d.changes(20)))
        return show(request, "settings", settings=settings, changes=changes)

    @app.post("/settings")
    async def _(request: Request) -> Response:
        by, form = fresh(request), await _form(request)
        version = form.get("version", [""])[0]

        def change(d: Desk) -> None:
            if values := as_values(list(d.settings().each), form):
                d.change(by, version, values)

        await desk(change)
        return go("/settings")

    @app.get("/commission")
    async def _(request: Request) -> Response:
        fresh(request)
        on, why_not = await desk(lambda d: (d.commissioned(), d.not_ready()))
        return show(request, "commission", on=on, why_not=why_not)

    @app.post("/commission")
    async def _(request: Request) -> Response:
        by, on = fresh(request), await _one(request, "on")
        if on not in ("yes", "no"):
            raise Refused("On, or off?")
        await desk(lambda d: d.commission(by, on == "yes"))
        return go("/commission")

    @app.post("/mended")
    async def _(request: Request) -> Response:
        form = await _form(request)
        body, part = (form.get(x, [""])[0] for x in ("body", "part"))
        await desk(lambda d: d.mended(_by(request), body, part))
        return go("/")

    # ---- his wheels ----

    def maps() -> Maps:
        if record is None:
            raise Cant("these pages weren't told where his maps are")
        return Maps(record / "maps")

    async def wheels(order: Order | None = None, stop: int = 0) -> tuple[Now, bool]:
        """Straight to his program. Silent, if it doesn't answer."""
        if record is None:
            raise Silent("nobody knows where he is")
        return await asyncio.to_thread(ask, record, order, stop)

    async def written(by: str, order: Order) -> None:
        """Afterwards, so that it holds nothing up."""
        try:
            await desk(lambda d: d.drove(by, order))
        except Cant as e:
            unwritten.append(
                f"That somebody asked for '{order}' isn't written down: {e}."
            )
            del unwritten[:-5]

    async def driving(request: Request, order: Order, stop: int = 0) -> Response:
        by, done, now = _by(request), False, None
        try:
            now, done = await wheels(order, stop)
        except Silent:
            pass
        answer = show(
            request,
            "did",
            200 if done else 503,
            done=done,
            answers=now is not None,
            order=order,
            Order=Order,
        )
        if done:
            answer.background = BackgroundTask(written, by, order)
        return answer

    @app.get("/drive")
    async def _(request: Request) -> Response:
        now, places, no_map = None, list[str](), ""
        try:
            now, _ = await wheels()
        except Silent:
            pass
        try:
            floor = await asyncio.to_thread(lambda: maps().floor())
            places = sorted(floor.places) if floor else []
        except NoMap as e:
            no_map = str(e)
        return show(
            *(request, "drive"),
            now=now,
            places=places,
            no_map=no_map,
            unwritten=unwritten,
        )

    @app.post(STOP)
    async def _(request: Request) -> Response:
        return await driving(request, Order.STOP)

    @app.post("/drive/allow")
    async def _(request: Request) -> Response:
        return await driving(request, Order.ALLOW)

    @app.post("/drive/forbid")
    async def _(request: Request) -> Response:
        return await driving(request, Order.FORBID)

    @app.post("/drive/clear")
    async def _(request: Request) -> Response:
        form = await _form(request)
        if form.get("looked") != ["yes"]:
            raise Refused("Somebody has to have looked first.")
        number = form.get("stop", [""])[0]
        if not number.isdecimal():
            raise Refused("Which stop?")
        return await driving(request, Order.CLEAR, int(number))

    @app.post("/drive/go")
    async def _(request: Request) -> Response:
        place = await _one(request, "place")
        await desk(lambda d: d.go(_by(request), place))
        return go("/drive")

    # ---- the plan of the home. Always with a recent sign-in ----

    async def planned(floor: str) -> Floor:
        try:
            found = await asyncio.to_thread(lambda: maps().floor(floor))
        except NoMap as e:
            raise Refused(str(e)) from None
        assert found  # it was named
        return found

    @app.get("/plan")
    async def _(request: Request) -> Response:
        fresh(request)
        m = maps()
        return show(request, "floors", floors=m.floors(), here=m.here)

    @app.get("/plan/{floor}")
    async def _(request: Request, floor: str) -> Response:
        fresh(request)
        f = await planned(floor)
        return show(request, "plan", **plan.as_drawn(f), floor=floor, first=None)

    @app.get("/plan/{floor}/picture")
    async def _(request: Request, floor: str) -> Response:
        fresh(request)
        f = await planned(floor)
        return Response(await asyncio.to_thread(plan.png, f), media_type="image/png")

    @app.post("/plan/{floor}/here")
    async def _(request: Request, floor: str) -> Response:
        """He's on that one."""
        fresh(request)
        await planned(floor)
        maps().now_on(floor)
        return go("/plan")

    @app.post("/plan/{floor}")
    async def _(request: Request, floor: str) -> Response:
        """Somebody has touched the plan, or taken something off it."""
        fresh(request)
        form, f = await _form(request), await planned(floor)
        said = {k: v[0] for k, v in form.items()}
        what, first = plan.change(f, said)
        if first:
            return show(
                request, "plan", **plan.as_drawn(f), floor=floor, first=first, said=said
            )
        await asyncio.to_thread(lambda: maps().change(floor, **what))
        return go(f"/plan/{quote(floor)}")

    @app.get("/updates")
    async def _(request: Request) -> Response:
        fresh(request)
        return show(request, "updates", held=await desk(lambda d: d.held()))

    @app.post("/updates")
    async def _(request: Request) -> Response:
        by, name = fresh(request), await _one(request, "name")
        await desk(lambda d: d.let_in(by, name))
        return go("/updates")

    return app
