"""Starts the adults' pages, or lets an adult add a device to sign in with.

    pixi run interface-pages                        # through joined.py, for his mind
    pixi run interface-pages --adults               # the ids of those who may sign in
    pixi run interface-pages --invite marigold      # a code for their phone to scan

It answers only on this Mac's own address, at the port in ~/.config/robin/pages.toml. A
web server with a certificate stands in front of it:

    origin = "https://robin.example.org"    # what a browser calls them
    port = 8020
"""

import argparse
import sys
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import segno
import uvicorn
from fastapi import FastAPI

from robin.between import Cant, Desks, Visitors
from robin.interface.pages.accounts import INVITED, Accounts, Refused
from robin.interface.pages.app import pages
from robin.interface.pages.passkeys import Site
from robin.shared.log import Log

CONFIG = Path("~/.config/robin/pages.toml")
FOLDER = Path("~/Library/Application Support/robin/pages")
FILE, LOG = "accounts.db", "pages.log"
HERE = "127.0.0.1"


class BadConfig(Exception):
    """Its text is for whoever started it."""


@dataclass(frozen=True)
class Config:
    site: Site
    port: int


def load(path: Path = CONFIG) -> Config:
    try:
        data = tomllib.loads(path.expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadConfig(f"{path} is missing") from None
    except OSError, UnicodeError, tomllib.TOMLDecodeError:
        raise BadConfig(f"{path} can't be read") from None
    origin, port = data.pop("origin", None), data.pop("port", None)
    if data:
        raise BadConfig(f"{path}: there's something in it that isn't origin or port")
    if not isinstance(origin, str) or not origin.startswith("https://"):
        raise BadConfig(f'{path}: origin must be a name, as "https://..."')
    name = origin.removeprefix("https://")
    # A passkey can't belong to a bare address, or to a name with no dot in it.
    letters = name.replace(".", "").replace("-", "")
    if "." not in name or not letters.isalnum() or letters.isdecimal():
        raise BadConfig(f"{path}: origin must be a name and nothing after it")
    if not isinstance(port, int) or not 1024 <= port < 65536:
        raise BadConfig(f"{path}: port must be a number from 1024 to 65535")
    return Config(Site(origin.lower()), port)


def server(app: FastAPI, port: int) -> uvicorn.Config:
    return uvicorn.Config(
        app,
        host=HERE,
        port=port,
        # Who's asking, as the web server in front says. Only one on this Mac is
        # believed: anybody else could claim to be at home.
        proxy_headers=True,
        forwarded_allow_ips=HERE,
        server_header=False,
        access_log=False,
        log_level="critical",  # what goes wrong is in the pages' own log, without words
    )


def serve(app: FastAPI, port: int) -> None:
    uvicorn.Server(server(app, port)).run()


def invitation(accounts: Accounts, id: str, site: Site) -> str:
    """An address, with the secret where a browser keeps it to itself."""
    return f"{site.origin}/welcome#{accounts.invite(id)}"


def show(address: str) -> None:
    segno.make(address, error="l", micro=False).terminal(compact=True)
    print("Scan it with the phone's camera, at home. Or open this on the new device:")
    print(address)
    minutes = INVITED.seconds // 60
    print(f"It works once, for {minutes} minutes. Whoever has it can get in as them.")


def main(
    desks: Desks,
    now: Callable[[], datetime],
    argv: Sequence[str],
    folder: Path = FOLDER,
    config: Path = CONFIG,
    run: Callable[[FastAPI, int], None] = serve,
    visitors: Callable[[], Visitors] | None = None,  # None: he learns none
) -> None:
    p = argparse.ArgumentParser("interface-pages", description="The adults' pages.")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--adults", action="store_true", help="who may sign in")
    which.add_argument("--invite", metavar="ID", help="a new device for this adult")
    a = p.parse_args(argv)
    folder = folder.expanduser()

    def accounts() -> Accounts:
        return Accounts(folder / FILE, now)

    try:
        if a.adults:
            print("\n".join(x.id for x in desks().adults()))
            return
        settings = load(config)
        if a.invite is not None:
            some = accounts()
            some.sync(desks().adults())
            show(invitation(some, a.invite, settings.site))
            some.close()
            return
    except (BadConfig, Cant, Refused) as e:
        sys.exit(str(e))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    log = Log(folder / LOG, now)
    try:
        record = folder.parent
        app = pages(
            desks, accounts, settings.site, log, record=record, visitors=visitors
        )
        run(app, settings.port)
    finally:
        log.close()
