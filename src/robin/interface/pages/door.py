"""Who may come in.

**Nothing is shown to anybody who isn't signed in.** That's decided in one place,
`Door`, for every path but those in PUBLIC, so a page that's forgotten is refused, and
not open. It also refuses whoever isn't at home, another name than the pages' own,
and anything sent from another site. What can't be undone needs a sign-in of the last
quarter of an hour: `fresh`.
"""

import asyncio
from collections.abc import Awaitable, Callable
from ipaddress import ip_address, ip_network
from urllib.parse import quote

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError

from robin.between import Cant
from robin.interface.pages.accounts import Refused, Session
from robin.interface.pages.passkeys import No
from robin.interface.pages.web import Web, go, our_page

PUBLIC = frozenset(
    f"/{page}{step}"
    for page in ("sign-in", "welcome")
    for step in ("", "/ask", "/answer")
)
STOP = "/drive/stop"  # waits for nothing but whether somebody's signed in
STATIC = "/static/"  # the look of the pages, and passkeys.js. The same for everybody
MOST = 64 << 10  # bytes that anybody may send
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


class Stale(Exception):
    """They signed in a while ago, so they have to prove that it's still them. Then they
    go on to `after`."""

    def __init__(self, after: str) -> None:
        super().__init__()
        self.after = after


def fresh(request: Request, after: str | None = None) -> str:
    """Who it is, if they've just signed in."""
    session = session_of(request)
    if not session.fresh:
        raise Stale(after or request.url.path)
    return session.person.id


def session_of(request: Request) -> Session:
    return request.state.session


def asker(request: Request) -> str:
    return session_of(request).person.id


def at_home(address: str) -> bool:
    """An address that nobody outside can have."""
    try:
        it = ip_address(address.split("%")[0])
    except ValueError:
        return False
    return any(it in x for x in HOME)


class Door:
    def __init__(self, web: Web, again: float) -> None:
        self._web, self._again, self._looked = web, again, -again
        self.unsure = ""  # why the mind couldn't say who the adults are, if it couldn't

    def add_to(self, app: FastAPI) -> None:
        app.middleware("http")(self._guard)
        app.add_exception_handler(Cant, self._cant)
        app.add_exception_handler(Refused, self._cant)
        app.add_exception_handler(No, self._no)
        app.add_exception_handler(Stale, self._stale)
        app.add_exception_handler(RequestValidationError, self._odd)
        app.add_exception_handler(404, self._missing)
        app.add_exception_handler(405, self._missing)

    async def _guard(self, request: Request, call_next: Next) -> Response:
        try:
            answer = await self._refusal(request) or await call_next(request)
        except Exception as e:
            self._web.log.crash(e)
            text = "Something went wrong here. It's in the log."
            answer = self._web.problem(request, 500, text)
        for name, value in HEADERS.items():
            answer.headers[name] = value
        return answer

    async def _refusal(self, request: Request) -> Response | None:
        web, path = self._web, request.url.path
        request.state.session = None
        if not at_home(request.client.host if request.client else ""):
            return web.problem(request, 403, "These pages are only for at home.")
        if request.headers.get("host") != web.site.host:
            return web.problem(request, 421, "These pages have another name.")
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("origin") != web.site.origin:
                return web.problem(request, 403, "That came from another site.")
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or int(size) > MOST:
                return web.problem(request, 413, "That's too much at once.")
        if path.startswith(STATIC):
            return None
        if path != STOP:
            await self._sync()
        if token := request.cookies.get(web.cookie):
            request.state.session = await web.who(lambda a: a.session(token))
        if request.state.session is not None or path in PUBLIC:
            return None
        if request.method in ("GET", "HEAD"):
            return go(f"/sign-in?next={quote(our_page(path))}")
        return web.problem(request, 401, "You aren't signed in any more.")

    async def _sync(self) -> None:
        """Who the adults are. If the mind can't say, it's those that it said last."""
        now = asyncio.get_running_loop().time()
        if now - self._looked < self._again:
            return
        try:
            adults = await self._web.desk(lambda d: d.adults())
        except Cant as e:
            # Whoever was taken out stays signed in meanwhile. The first page says so.
            self.unsure = str(e)
            return
        self.unsure = ""
        await self._web.who(lambda a: a.sync(adults))
        self._looked = now

    async def _cant(self, request: Request, e: Exception) -> Response:
        return self._web.problem(
            request, 503 if request.method == "GET" else 409, str(e)
        )

    async def _no(self, request: Request, _: Exception) -> Response:
        return self._web.problem(request, 403, "That didn't work. Try again.")

    async def _stale(self, request: Request, e: Exception) -> Response:
        after = e.after if isinstance(e, Stale) else "/"
        return go(f"/prove?next={quote(our_page(after))}")

    async def _missing(self, request: Request, _: Exception) -> Response:
        return self._web.problem(request, 404, "There's nothing here.")

    async def _odd(self, request: Request, _: Exception) -> Response:
        return self._web.problem(
            request, 400, "That isn't something that these pages ask."
        )
