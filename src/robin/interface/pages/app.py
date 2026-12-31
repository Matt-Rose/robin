"""The adults' pages, as a web server answers for them.

    app = pages(desks, accounts, Site("https://robin.example.org"), log)

`door.py` says who may come in, for all of them at once. `signing.py`, `his_mind.py`,
`driving.py` and `voices.py` answer for the pages. Nothing here is written to the log
but kinds, places and counts.
"""

from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from robin.between import Desks
from robin.interface.pages.accounts import Accounts
from robin.interface.pages.door import STATIC, Door
from robin.interface.pages.driving import add_driving
from robin.interface.pages.his_mind import add_his_mind
from robin.interface.pages.passkeys import Site
from robin.interface.pages.signing import add_signing
from robin.interface.pages.voices import add_voices
from robin.interface.pages.web import HERE, Web
from robin.shared.log import Log

AGAIN = 60.0  # s between looking who the adults are


def pages(
    desks: Desks,
    accounts: Callable[[], Accounts],
    site: Site,
    log: Log,
    again: float = AGAIN,
    record: Path | None = None,
) -> FastAPI:
    web = Web(desks, accounts, site, log, record)

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncGenerator[None]:
        yield
        await web.close()

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=life)
    app.mount(STATIC.rstrip("/"), StaticFiles(directory=HERE / "static"))
    door = Door(web, again)
    door.add_to(app)
    add_signing(app, web)
    add_his_mind(app, web, door)
    add_driving(app, web)
    add_voices(app, web)
    return app
