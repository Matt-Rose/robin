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
from datetime import datetime
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from robin.between import Cant, Desk, Desks, Kind, Setting, Value
from robin.interface.pages.accounts import (
    LONGEST_IN,
    Accounts,
    Refused,
    Session,
    Slow,
    Wrong,
)
from robin.interface.pages.passkeys import No, Passkeys, Site
from robin.shared.log import Event, Log

HERE = Path(__file__).parent
PUBLIC = frozenset(["/sign-in", "/sign-in/ask", "/sign-in/answer"])
STATIC = "/static/"  # the look of the pages, and passkeys.js. The same for everybody
MOST = 64 << 10  # bytes that anybody may send
SOME = 30  # conversations on a page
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
    filters |= {"when": _when, "clock": _clock}
    return env


def pages(
    desks: Desks,
    accounts: Callable[[], Accounts],
    site: Site,
    log: Log,
    again: float = AGAIN,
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
        except Cant:
            return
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
        return show(request, "sign-in", next=_path(next), said="")

    @app.post("/sign-in")
    async def _(request: Request) -> Response:
        form = await _form(request)
        name, password, after = (
            form.get(x, [""])[0] for x in ("name", "password", "next")
        )
        client = request.client.host if request.client else ""
        try:
            token = await who(
                lambda a: a.open(
                    a.check_password(name, password, client), device(request)
                )
            )
        except Wrong:
            log.note(Event.SIGN_IN, good=False)
            said = "That isn't right."
        except Slow as e:
            log.note(Event.SIGN_IN, good=False, wait=e.wait.total_seconds())
            seconds = int(e.wait.total_seconds()) + 1
            wait = f"{seconds} s" if seconds < 100 else f"{seconds // 60 + 1} minutes"
            said = f"Too many wrong tries. Wait {wait}. A passkey works meanwhile."
        else:
            log.note(Event.SIGN_IN, good=True)
            return signed_in(go(_path(after)), token)
        return show(request, "sign-in", 403, next=_path(after), said=said)

    @app.post("/sign-in/ask")
    async def _(request: Request) -> Response:
        return JSONResponse(await who(lambda a: Passkeys(a, site).ask()))

    @app.post("/sign-in/answer")
    async def _(request: Request) -> Response:
        answer = await _answer(request)

        def check(a: Accounts) -> str:
            return a.open(Passkeys(a, site).answered(answer), device(request))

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
        me = _by(request)
        have = await who(lambda a: bool(a.passkeys(me)))
        return show(request, "prove", next=_path(next), passkey=have, said="")

    @app.post("/prove")
    async def _(request: Request) -> Response:
        form = await _form(request)
        password, after = (form.get(x, [""])[0] for x in ("password", "next"))
        session, client = _session(request), request.client
        me = session.person.id

        def check(a: Accounts) -> None:
            a.check_password(me, password, client.host if client else "")
            a.prove(session)

        try:
            await who(check)
        except Wrong, Slow:
            log.note(Event.SIGN_IN, good=False)
            have = await who(lambda a: bool(a.passkeys(me)))
            said = "That isn't right, or there have been too many wrong tries."
            return show(
                request, "prove", 403, next=_path(after), passkey=have, said=said
            )
        return go(_path(after))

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
        have, password = await who(lambda a: (a.passkeys(me), a.has_password(me)))
        return show(request, "me", passkeys=have, password=password)

    @app.post("/me/password")
    async def _(request: Request) -> Response:
        fresh(request, "/me")
        form, person = await _form(request), _session(request).person
        new, again = (form.get(x, [""])[0] for x in ("new", "again"))
        if new != again:
            raise Refused("The two weren't the same. Nothing was changed.")

        def change(a: Accounts) -> str:
            a.set_password(person.id, new)
            return a.open(person, device(request))

        return signed_in(go("/me"), await who(change))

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
            return {
                "talks": d.conversations(before, SOME),
                # However old: otherwise newer ones would push it off the page.
                "unread": [t for t in d.conversations(None, ALL) if t.unread],
                "requests": d.to_forget(),
                "faults": d.faults(),
                "held": d.held(),
                "waiting": d.waiting(),
                "spending": d.spending(),
                "commissioned": d.commissioned(),
            }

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

    @app.post("/note/{number}/keep")
    async def _(request: Request, number: int) -> Response:
        await desk(lambda d: d.keep_note(_by(request), number))
        return go("/notes")

    @app.get("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return show(request, "delete", what="note", number=number)

    @app.post("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request)
        gone = await desk(lambda d: d.delete_note(by, number))
        return show(request, "deleted", gone=gone)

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
