"""What his mind lets the adults read and change: what was said, what he remembers and
has in mind, how he's set, whether he's on, and his updates. It all comes through
`Desk`, and what goes wrong there comes as `Cant`.
"""

import re
from collections.abc import Callable, Mapping
from time import monotonic
from typing import Any

from fastapi import FastAPI, Request, Response

from robin.between import Cant, Desk, Kind, Setting, Value
from robin.interface.pages.accounts import Refused
from robin.interface.pages.door import Door, asker, fresh
from robin.interface.pages.visitors import waiting
from robin.interface.pages.web import Web, field, form_of, go

NOBODY = "He knows nobody with that number."
SOME = 30  # conversations on a page
SLOW = 2.0  # s. A refusal that took longer waited for his record, and so would the next
ALL = 10_000  # and the most that are looked through for one that's still to be read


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


def first_page(d: Desk, before: int | None, unsure: str) -> dict[str, Any]:
    """Each part by itself, so that one that can't be had hides none of the others. It
    has to say so: a part that's only missing would look like nothing to read."""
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
    return found | {"cant": why | ({"adults": unsure} if unsure else {})}


def add_his_mind(app: FastAPI, web: Web, door: Door) -> None:
    async def asks_for_a_yes(cant: dict[str, str]) -> int:
        """After 7 days without one a visitor is forgotten, so the first page says."""
        if web.visitors is None:
            return 0
        try:
            return waiting(await web.visitors(lambda v: v.visitors()))
        except Cant as e:
            cant["visitors"] = str(e)
            return 0

    # ---- what was said ----

    @app.get("/")
    async def _(request: Request, before: int | None = None) -> Response:
        found = await web.desk(lambda d: first_page(d, before, door.unsure))
        visitors = await asks_for_a_yes(found["cant"])
        return web.show(
            *(request, "home"), some=SOME, before=before, visitors=visitors, **found
        )

    @app.get("/talk/{number}")
    async def _(request: Request, number: int) -> Response:
        talk, notes = await web.desk(
            lambda d: (d.conversation(number), d.notes(number))
        )
        if talk is None:
            return web.problem(
                request, 404, "There's no conversation with that number."
            )
        return web.show(request, "talk", talk=talk, notes=notes)

    @app.post("/talk/{number}/read")
    async def _(request: Request, number: int) -> Response:
        # It can't be undone, and the conversation may be deleted by itself after it.
        by, shown = fresh(request, f"/talk/{number}"), await field(request, "shown")
        await web.desk(lambda d: d.read(by, number, shown))
        return go("/")

    @app.post("/talk/{number}/mark/{turn}")
    async def _(request: Request, number: int, turn: int) -> Response:
        form = await form_of(request)
        good, why = (form.get(x, [""])[0] for x in ("good", "why"))
        if good not in ("yes", "no"):
            raise Refused("Was it good, or bad?")
        await web.desk(
            lambda d: d.mark(asker(request), turn, good == "yes", why.strip())
        )
        return go(f"/talk/{number}#turn-{turn}")

    @app.get("/talk/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return web.show(request, "delete", what="conversation", number=number)

    @app.post("/talk/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request)
        gone = await web.desk(lambda d: d.delete(by, number))
        return web.show(request, "deleted", gone=gone)

    # ---- what he remembers ----

    @app.get("/notes")
    async def _(request: Request) -> Response:
        return web.show(request, "notes", notes=await web.desk(lambda d: d.notes()))

    @app.get("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        fresh(request)
        return web.show(request, "delete", what="note", number=number)

    @app.post("/note/{number}/delete")
    async def _(request: Request, number: int) -> Response:
        by = fresh(request)
        gone = await web.desk(lambda d: d.delete_note(by, number))
        return web.show(request, "deleted", gone=gone)

    # ---- what he has in mind ----

    @app.get("/knows")
    async def _(request: Request) -> Response:
        page, people = await web.desk(lambda d: (d.his_page(None), d.known()))
        return web.show(request, "knows", page=page, people=people)

    async def putting_right(
        request: Request, person: int | None, words: str = "", why: str = ""
    ) -> Response:
        page = await web.desk(lambda d: d.his_page(person))
        if page is None:
            return web.problem(request, 404, NOBODY)
        return web.show(request, "correct", page=page, words=words, why=why)

    async def put_it_right(request: Request, person: int | None) -> Response:
        by, form = fresh(request), await form_of(request)
        words = form.get("words", [""])[0]
        lines = form.get("wrong", [])
        if not all(re.fullmatch("[0-9]{1,18}", x) for x in lines):
            raise Refused("Which lines are wrong?")
        wrong = {int(x) for x in lines}
        try:
            await web.desk(lambda d: d.correct(by, person, words, wrong))
        except Cant as e:  # they needn't write it all again
            answer = await putting_right(request, person, words, str(e))
            answer.status_code = max(answer.status_code, 409)
            return answer
        return web.show(request, "corrected", person=person)

    @app.get("/knows/correct")
    async def _(request: Request) -> Response:
        fresh(request)
        return await putting_right(request, None)

    @app.post("/knows/correct")
    async def _(request: Request) -> Response:
        return await put_it_right(request, None)

    @app.get("/knows/{number}")
    async def _(request: Request, number: int) -> Response:
        page = await web.desk(lambda d: d.his_page(number))
        if page is None:
            return web.problem(request, 404, NOBODY)
        return web.show(request, "knows", page=page, people=[])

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
        await web.desk(lambda d: d.settle(by, number))
        return go("/")

    # ---- how he's set, and how he is ----

    @app.get("/settings")
    async def _(request: Request) -> Response:
        fresh(request)
        settings, changes = await web.desk(lambda d: (d.settings(), d.changes(20)))
        return web.show(request, "settings", settings=settings, changes=changes)

    @app.post("/settings")
    async def _(request: Request) -> Response:
        by, form = fresh(request), await form_of(request)
        version = form.get("version", [""])[0]

        def change(d: Desk) -> None:
            if values := as_values(list(d.settings().each), form):
                d.change(by, version, values)

        await web.desk(change)
        return go("/settings")

    @app.get("/commission")
    async def _(request: Request) -> Response:
        fresh(request)
        on, why_not = await web.desk(lambda d: (d.commissioned(), d.not_ready()))
        return web.show(request, "commission", on=on, why_not=why_not)

    @app.post("/commission")
    async def _(request: Request) -> Response:
        by, on = fresh(request), await field(request, "on")
        if on not in ("yes", "no"):
            raise Refused("On, or off?")
        await web.desk(lambda d: d.commission(by, on == "yes"))
        return go("/commission")

    @app.post("/mended")
    async def _(request: Request) -> Response:
        form = await form_of(request)
        body, part = (form.get(x, [""])[0] for x in ("body", "part"))
        await web.desk(lambda d: d.mended(asker(request), body, part))
        return go("/")

    @app.get("/updates")
    async def _(request: Request) -> Response:
        fresh(request)
        return web.show(request, "updates", held=await web.desk(lambda d: d.held()))

    @app.post("/updates")
    async def _(request: Request) -> Response:
        by, name = fresh(request), await field(request, "name")
        await web.desk(lambda d: d.let_in(by, name))
        return go("/updates")
