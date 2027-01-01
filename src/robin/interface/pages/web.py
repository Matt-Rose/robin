"""What all of the adults' pages are made with: his mind and the accounts, each in a
thread of its own, how a page is shown, and how a form is read."""

import asyncio
import re
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs

from fastapi import Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from robin.between import Cant, Desk, Kind, Standing, Visitors
from robin.interface.pages.accounts import Accounts, Refused, Session
from robin.interface.pages.passkeys import No, Site
from robin.shared.log import Log

HERE = Path(__file__).parent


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


class Web:
    def __init__(
        self,
        desks: Callable[[], Desk],
        accounts: Callable[[], Accounts],
        site: Site,
        log: Log,
        record: Path | None,
        visitors: Callable[[], Visitors] | None = None,
    ) -> None:
        self.desk, self.who = Lane(desks), Lane(accounts)
        self.visitors = Lane(visitors) if visitors else None
        self.site, self.log = site, log
        self.record = record  # its folder: his program answers there, and his maps
        self.safe = site.origin.startswith("https://")
        # With that name a browser insists on TLS.
        self.cookie = "__Host-robin" if self.safe else "robin"
        self._templates = _templates()

    async def close(self) -> None:
        await self.who.close(lambda a: a.close())
        await self.desk.close(lambda _: None)
        if self.visitors:
            await self.visitors.close(lambda _: None)

    def show(
        self, request: Request, name: str, status: int = 200, **what: Any
    ) -> HTMLResponse:
        session: Session | None = getattr(request.state, "session", None)
        page = self._templates.get_template(f"{name}.html").render(
            me=session and session.person,
            Kind=Kind,
            Standing=Standing,
            learns_visitors=self.visitors is not None,
            path=request.url.path,
            **what,
        )
        return HTMLResponse(page, status)

    async def forgotten(self, request: Request, by: str, back: str) -> Response:
        """A voice or a face is gone from here. Now from his copies."""
        try:
            said = await self.desk(lambda d: d.forgotten(by))
        except Cant as e:
            said = f"His copies still have it, until tonight. {e}"
        if not said:
            return go(back)
        return self.show(request, "forgotten", said=said, back=back)

    def problem(self, request: Request, status: int, text: str) -> Response:
        if request.url.path.endswith(("/ask", "/answer")):
            return JSONResponse({"problem": text}, status)
        return self.show(request, "problem", status, text=text)


def go(path: str) -> Response:
    return RedirectResponse(path, 303)


def our_page(text: str) -> str:
    """Where to go next. Only ever a page of ours."""
    return text if re.fullmatch(r"/([a-z0-9-]+(/[a-z0-9-]+)*)?", text) else "/"


async def form_of(request: Request) -> dict[str, list[str]]:
    text = (await request.body()).decode("utf-8", "replace")
    try:
        return parse_qs(text, keep_blank_values=True, max_num_fields=500)
    except ValueError:
        raise Refused("That's too much at once.") from None


async def field(request: Request, name: str) -> str:
    return (await form_of(request)).get(name, [""])[0]


async def answer_of(request: Request) -> Mapping[str, Any]:
    try:
        given: object = await request.json()
    except ValueError:
        raise No from None
    if not isinstance(given, dict):
        raise No
    return cast(Mapping[str, Any], given)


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
