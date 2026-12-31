"""Signing in, which only works with a passkey, and the devices that hold one."""

from collections.abc import Callable, Mapping
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from robin.interface.pages.accounts import LONGEST_IN, Accounts, Person, Refused
from robin.interface.pages.door import asker, fresh, session_of
from robin.interface.pages.passkeys import No, Passkeys
from robin.interface.pages.web import Web, answer_of, go, our_page
from robin.shared.log import Event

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


def _invited(accounts: Accounts, given: Mapping[str, Any]) -> Person:
    secret = given.get("invitation")
    person = accounts.invited(secret) if isinstance(secret, str) else None
    if person is None:
        raise Refused("That code doesn't work any more. Make a new one at the Mac.")
    return person


def add_signing(app: FastAPI, web: Web) -> None:
    def signed_in(token: str) -> Response:
        answer = JSONResponse({})
        answer.set_cookie(
            web.cookie,
            token,
            max_age=int(LONGEST_IN.total_seconds()),
            secure=web.safe,
            httponly=True,
            samesite="strict",
        )
        return answer

    async def opened(check: Callable[[Accounts], str]) -> Response:
        """Whether it worked is all that the log hears of it."""
        try:
            token = await web.who(check)
        except No:
            web.log.note(Event.SIGN_IN, good=False)
            raise
        web.log.note(Event.SIGN_IN, good=True)
        return signed_in(token)

    @app.get("/sign-in")
    async def _(request: Request, next: str = "/") -> Response:
        if request.state.session:
            return go(our_page(next))
        return web.show(request, "sign-in", next=our_page(next))

    @app.post("/sign-in/ask")
    async def _(request: Request) -> Response:
        return JSONResponse(await web.who(lambda a: Passkeys(a, web.site).ask()))

    @app.post("/sign-in/answer")
    async def _(request: Request) -> Response:
        answer = await answer_of(request)

        def check(a: Accounts) -> str:
            return a.open(Passkeys(a, web.site).answered(answer))

        return await opened(check)

    # A new device. What comes after the # in the address is the invitation, and a
    # browser never sends that by itself: passkeys.js puts it in with the rest.

    @app.get("/welcome")
    async def _(request: Request) -> Response:
        return web.show(request, "welcome")

    @app.post("/welcome/ask")
    async def _(request: Request) -> Response:
        given = await answer_of(request)
        return JSONResponse(
            await web.who(lambda a: Passkeys(a, web.site).add(_invited(a, given)))
        )

    @app.post("/welcome/answer")
    async def _(request: Request) -> Response:
        given = await answer_of(request)

        def check(a: Accounts) -> str:
            person = _invited(a, given)
            Passkeys(a, web.site).added(person, given.get("answer"), device(request))
            a.accepted(person)
            return a.open(person)

        return await opened(check)

    @app.post("/sign-out")
    async def _(request: Request) -> Response:
        session = session_of(request)
        await web.who(lambda a: a.sign_out(session))
        answer = go("/sign-in")
        answer.delete_cookie(
            web.cookie, secure=web.safe, httponly=True, samesite="strict"
        )
        return answer

    @app.get("/prove")
    async def _(request: Request, next: str = "/") -> Response:
        return web.show(request, "prove", next=our_page(next))

    @app.post("/prove/ask")
    async def _(request: Request) -> Response:
        me = session_of(request).person
        return JSONResponse(await web.who(lambda a: Passkeys(a, web.site).ask(me)))

    @app.post("/prove/answer")
    async def _(request: Request) -> Response:
        session, answer = session_of(request), await answer_of(request)

        def check(a: Accounts) -> None:
            Passkeys(a, web.site).answered(answer, session.person)
            a.prove(session)

        await web.who(check)
        return JSONResponse({})

    # ---- how I sign in ----

    @app.get("/me")
    async def _(request: Request) -> Response:
        fresh(request)
        me = asker(request)
        have = await web.who(lambda a: a.passkeys(me))
        return web.show(request, "me", passkeys=have)

    @app.post("/me/passkeys/ask")
    async def _(request: Request) -> Response:
        fresh(request, "/me")
        me = session_of(request).person
        return JSONResponse(await web.who(lambda a: Passkeys(a, web.site).add(me)))

    @app.post("/me/passkeys/answer")
    async def _(request: Request) -> Response:
        fresh(request, "/me")
        me, answer = session_of(request).person, await answer_of(request)
        await web.who(
            lambda a: Passkeys(a, web.site).added(me, answer, device(request))
        )
        return JSONResponse({})

    @app.post("/me/passkeys/{number}/remove")
    async def _(request: Request, number: int) -> Response:
        fresh(request, "/me")
        session = session_of(request)
        await web.who(lambda a: a.remove_passkey(session, number))
        return go("/me")
