"""An adult's own voice: teaching it to him, and having him forget it. Each does it for
themselves, and only after a recent sign-in, so that nobody who picks up a phone can
teach him theirs instead. What he does with it: lessons.py and whose_voice.py.
"""

import asyncio

from fastapi import FastAPI, Request, Response

from robin.interface.lessons import LASTS, Now, Silent, ask
from robin.interface.pages.accounts import Refused
from robin.interface.pages.door import asker, fresh
from robin.interface.pages.web import Web, go
from robin.interface.whose_voice import forget, learnt

AGAIN = 2  # s until the page looks again, during a lesson


def add_voices(app: FastAPI, web: Web) -> None:
    async def his(**what: str) -> Now | None:
        """None: he doesn't answer."""
        if web.record is None:
            return None
        try:
            return await asyncio.to_thread(ask, web.record, **what)
        except Silent:
            return None

    @app.get("/voice")
    async def _(request: Request) -> Response:
        me, now = asker(request), await his()
        page = web.show(
            *(request, "voice"),
            now=now,
            mine=now is not None and now.person == me,
            sentences=Now().of,
            learnt=learnt(web.record, me) if web.record else None,
            minutes=round(LASTS / 60),
        )
        if now is not None and now.person == me and not now.over:
            page.headers["Refresh"] = str(AGAIN)
        return page

    async def begin(request: Request, how: str) -> Response:
        me = fresh(request, "/voice")
        now = await his(**{how: me})
        if now is None:
            raise Refused("He doesn't answer. He has to be running.")
        if now.person != me:
            raise Refused("Somebody else is teaching him theirs just now.")
        return go("/voice")

    @app.post("/voice/learn")
    async def _(request: Request) -> Response:
        return await begin(request, "learn")

    @app.post("/voice/repeat")
    async def _(request: Request) -> Response:
        return await begin(request, "repeat")

    @app.post("/voice/stop")
    async def _(request: Request) -> Response:
        await his(stop=asker(request))
        return go("/voice")

    @app.post("/voice/forget")
    async def _(request: Request) -> Response:
        me = fresh(request, "/voice")
        await his(stop=me)
        if web.record is not None:
            await asyncio.to_thread(forget, web.record, me)
        return await web.forgotten(request, me, "/voice")
