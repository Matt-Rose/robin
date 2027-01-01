"""Visitors whose voice and face he has learnt (order 98): an adult says whether he may
go on knowing them, or has one forgotten. Who they are comes from his mind, through
`Visitors`, and the files are deleted here.
"""

import asyncio
from collections.abc import Sequence

from fastapi import FastAPI, Request, Response

from robin.between import Listed, Standing
from robin.interface.pages.accounts import Refused
from robin.interface.pages.door import fresh
from robin.interface.pages.web import Web, field, go
from robin.interface.visitors import Kept


def waiting(each: Sequence[Listed]) -> int:
    """How many there's no yes for."""
    return sum(x.visitor.standing is not Standing.YES for x in each)


def add_visitors(app: FastAPI, web: Web) -> None:
    if web.visitors is None:
        return
    his = web.visitors

    @app.get("/visitors")
    async def _(request: Request) -> Response:
        return web.show(request, "visitors", each=await his(lambda v: v.visitors()))

    @app.post("/visitors/{number}/yes")
    async def _(request: Request, number: int) -> Response:
        by, who = fresh(request, "/visitors"), await field(request, "who")
        if who not in ("child", "adult"):
            raise Refused("Say whether they're a child first.")
        await his(lambda v: v.say_yes(by, number, who == "child"))
        return go("/visitors")

    @app.post("/visitors/{number}/forget")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request, "/visitors")
        await his(lambda v: v.forget_visitor(by, number))
        # If that fails, his program does it when it next gets the list.
        if web.record is not None:
            await asyncio.to_thread(Kept(web.record).forget, number)
        return await web.forgotten(request, by, "/visitors")
