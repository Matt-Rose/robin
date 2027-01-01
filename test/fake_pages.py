"""The adults' pages with an invented household, to look at: `pixi run fake-pages`.

Open the address that it prints on this Mac, and add a passkey. Nothing in it is real,
and all of it goes when it's stopped. Afterwards, delete the passkey for "localhost".
"""

import sys
import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import uvicorn
from interface_desk import PretendHouse

from robin.between import Desk, Fault, Held, Listed, Standing, Visitor
from robin.interface.pages.accounts import Accounts
from robin.interface.pages.app import pages
from robin.interface.pages.passkeys import Site
from robin.interface.pages.starting import invitation
from robin.shared.log import Log

PORT = 8791


def now() -> datetime:
    return datetime.now().astimezone()


def household() -> PretendHouse:
    """A few days of it."""
    house = PretendHouse()
    d = house.desk
    d.now = now() - timedelta(days=2)
    c, turn = house.says("My tortoise is called Zebulon, and he eats lettuce")
    house.says("Is it a snail or a slug?\nIt hasn't got a shell.", c)
    n = house.noted(turn, "Tuppence has a tortoise called Zebulon.")
    house.dreams(n, "Tuppence's tortoise, Zebulon, has stopped eating lettuce.")
    house.dreams(n, "She has a tortoise called Zebulon.", "Tuppence")
    house.dreams(n, "She thinks that a slug is a snail without a house.", "Tuppence")
    d.now += timedelta(days=1)
    c, turn = house.says("<b>Bold</b> & I fell off the wall and my arm looks wrong")
    house.flagged(turn, 3)
    c, turn = house.says("Please forget what I said about the biscuits")
    house.asked_to_forget(turn, "what I said about the biscuits")
    d.now = now()
    house.says("Good morning, Robin")
    d.wrong.append(
        Fault(
            "robin", "camera", "left", "no picture", "suspected",
            now() - timedelta(hours=5), 3, "He can't see to his left",
        )
    )  # fmt: skip
    d.kept_back.append(Held("a new voice 1.2", "it wouldn't start on robin"))
    d.unsent.append("Robin has spent a lot. (no connection to Pushover)")
    for n, (name, standing) in enumerate(
        (("Fern", Standing.TODAY), ("Birch", Standing.YES)), 1
    ):
        by = "Bertram" if standing is Standing.YES else None
        d.learnt[n] = Listed(Visitor(n, name, standing), now(), by)
    return house


def main(run: Callable[..., None] = uvicorn.run) -> None:
    house = household()

    def desk() -> Desk:
        return house.desk

    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "accounts.db"
        first = Accounts(file, now)
        first.sync(house.desk.adults())
        log = Log(Path(folder) / "pages.log", now)
        port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
        site = Site(f"http://localhost:{port}")
        print(invitation(first, house.adult, site), flush=True)
        first.close()
        app = pages(
            desk, lambda: Accounts(file, now), site, log, visitors=lambda: house.desk
        )
        run(app, host="127.0.0.1", port=port, access_log=False, log_level="warning")
        log.close()


if __name__ == "__main__":
    main()
