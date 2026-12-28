"""Starts the adults' pages, or gives an adult a password.

    pixi run interface-pages                        # with order 58: see joined.py
    pixi run interface-pages --adults               # the ids of those who may sign in
    pixi run interface-pages --password marigold    # asks for one, twice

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
from getpass import getpass
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from robin.between import Cant, Desks
from robin.interface.pages.accounts import Accounts, Refused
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


def _password(accounts: Accounts, id: str, ask: Callable[[str], str]) -> str:
    first = ask("A new password, at least 12 letters: ")
    if first != ask("Once more: "):
        raise Refused("The two weren't the same. Nothing was changed.")
    accounts.set_password(id, first)
    return "That's set. Whoever was signed in as them is signed out."


def main(
    desks: Desks,
    now: Callable[[], datetime],
    argv: Sequence[str],
    folder: Path = FOLDER,
    config: Path = CONFIG,
    ask: Callable[[str], str] = getpass,
    run: Callable[[FastAPI, int], None] = serve,
) -> None:
    p = argparse.ArgumentParser("interface-pages", description="The adults' pages.")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--adults", action="store_true", help="who may sign in")
    which.add_argument("--password", metavar="ID", help="give this adult one")
    a = p.parse_args(argv)
    folder = folder.expanduser()

    def accounts() -> Accounts:
        return Accounts(folder / FILE, now)

    try:
        if a.adults:
            print("\n".join(x.id for x in desks().adults()))
            return
        if a.password is not None:
            some = accounts()
            some.sync(desks().adults())
            print(_password(some, a.password, ask))
            some.close()
            return
        settings = load(config)
    except (BadConfig, Cant, Refused) as e:
        sys.exit(str(e))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    log = Log(folder / LOG, now)
    try:
        run(pages(desks, accounts, settings.site, log), settings.port)
    finally:
        log.close()
