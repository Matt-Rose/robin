"""The adults' pages with an invented household, to look at: `pixi run fake-pages`.

Open http://localhost:8791 on this Mac, and sign in as marigold, with the password
"a snail in the garden". Nothing in it is real, and all of it goes when it's stopped.
"""

import sys
import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import uvicorn
from interface_desk import PretendHouse

from robin.between import Desk, Fault, Held
from robin.interface.pages.accounts import Accounts
from robin.interface.pages.app import pages
from robin.interface.pages.passkeys import Site
from robin.shared.log import Log

PASSWORD = "a snail in the garden"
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
    house.noted(turn, "Tuppence has a tortoise called Zebulon.")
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
    return house


def main(run: Callable[..., None] = uvicorn.run) -> None:
    house = household()

    def desk() -> Desk:
        return house.desk

    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "accounts.db"
        first = Accounts(file, now)
        first.sync(house.desk.adults())
        first.set_password(house.adult, PASSWORD)
        first.close()
        log = Log(Path(folder) / "pages.log", now)
        port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
        site = Site(f"http://localhost:{port}")
        print(f'{site.origin}, as {house.adult}, with "{PASSWORD}"', flush=True)
        app = pages(desk, lambda: Accounts(file, now), site, log)
        run(app, host="127.0.0.1", port=port, access_log=False, log_level="warning")
        log.close()


if __name__ == "__main__":
    main()
