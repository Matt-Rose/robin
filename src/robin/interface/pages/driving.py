"""Where he drives: stopping him, letting him drive, sending him somewhere, and the
plan of the home, which always needs a recent sign-in.
"""

import asyncio
from urllib.parse import quote

from fastapi import FastAPI, Request, Response
from starlette.background import BackgroundTask

from robin.between import Cant, Order
from robin.interface.maps import Floor, Maps, NoMap
from robin.interface.pages import plan
from robin.interface.pages.accounts import Refused
from robin.interface.pages.door import STOP, asker, fresh
from robin.interface.pages.web import Web, field, form_of, go
from robin.interface.reins import Now, Silent, ask


def add_driving(app: FastAPI, web: Web) -> None:
    unwritten: list[str] = []  # what was asked of his wheels, and isn't in the record

    def maps() -> Maps:
        if web.record is None:
            raise Cant("these pages weren't told where his maps are")
        return Maps(web.record / "maps")

    async def wheels(order: Order | None = None, stop: int = 0) -> tuple[Now, bool]:
        """Straight to his program. Silent, if it doesn't answer."""
        if web.record is None:
            raise Silent("nobody knows where he is")
        return await asyncio.to_thread(ask, web.record, order, stop)

    async def written(by: str, order: Order) -> None:
        """Afterwards, so that it holds nothing up."""
        try:
            await web.desk(lambda d: d.drove(by, order))
        except Cant as e:
            unwritten.append(
                f"That somebody asked for '{order}' isn't written down: {e}."
            )
            del unwritten[:-5]

    async def driving(request: Request, order: Order, stop: int = 0) -> Response:
        by, done, now = asker(request), False, None
        try:
            now, done = await wheels(order, stop)
        except Silent:
            pass
        answer = web.show(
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
        return web.show(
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
        form = await form_of(request)
        if form.get("looked") != ["yes"]:
            raise Refused("Somebody has to have looked first.")
        number = form.get("stop", [""])[0]
        if not number.isdecimal():
            raise Refused("Which stop?")
        return await driving(request, Order.CLEAR, int(number))

    @app.post("/drive/go")
    async def _(request: Request) -> Response:
        place = await field(request, "place")
        await web.desk(lambda d: d.go(asker(request), place))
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
        return web.show(request, "floors", floors=m.floors(), here=m.here)

    @app.get("/plan/{floor}")
    async def _(request: Request, floor: str) -> Response:
        fresh(request)
        f = await planned(floor)
        return web.show(request, "plan", **plan.as_drawn(f), floor=floor, first=None)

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
        form, f = await form_of(request), await planned(floor)
        said = {k: v[0] for k, v in form.items()}
        what, first = plan.change(f, said)
        if first:
            return web.show(
                request, "plan", **plan.as_drawn(f), floor=floor, first=first, said=said
            )
        await asyncio.to_thread(lambda: maps().change(floor, **what))
        return go(f"/plan/{quote(floor)}")
