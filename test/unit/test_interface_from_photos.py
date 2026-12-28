"""Photos of somebody, from a made-up Apple Photos library."""

import json
import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from robin.interface.trials import from_photos
from robin.interface.trials.from_photos import APPLES, Make

DAY = 86400
PEOPLE = {1: "Marigold Snail", 2: "Bertram", 3: "Zebulon"}


class Library:
    def __init__(self, path: Path) -> None:
        self.path = path
        (path / "database").mkdir(parents=True)
        self.db = sqlite3.connect(path / "database/Photos.sqlite")
        self.db.executescript("""
            CREATE TABLE ZASSET (Z_PK INTEGER PRIMARY KEY, ZUUID, ZWIDTH, ZHEIGHT,
                ZADJUSTMENTSSTATE, ZDATECREATED, ZKIND, ZHIDDEN, ZTRASHEDSTATE,
                ZVISIBILITYSTATE, ZISDETECTEDSCREENSHOT);
            CREATE TABLE ZADDITIONALASSETATTRIBUTES (ZASSET, ZTIMEZONEOFFSET,
                ZORIGINALSTABLEHASH);
            CREATE TABLE ZDETECTEDFACE (ZASSETFORFACE, ZPERSONFORFACE, ZCENTERX,
                ZCENTERY, ZSIZE, ZDETECTIONTYPE);
            CREATE TABLE ZPERSON (Z_PK, ZFULLNAME, ZDISPLAYNAME);
        """)
        self.db.executemany(
            "INSERT INTO ZPERSON VALUES (?, ?, NULL)", list(PEOPLE.items())
        )

    def photo(
        self,
        day: float,
        *faces: tuple[int | None, float],
        same: str | None = None,
        edited: int = 0,
        trashed: int = 0,
    ) -> int:
        """Who's in it, and how big their face is."""
        n = self.db.execute(
            "INSERT INTO ZASSET VALUES (NULL, NULL, 200, 100, ?, ?, 0, 0, ?, 0, 0)",
            (edited, day * DAY, trashed),
        ).lastrowid
        assert n
        uuid = f"{n:036}"
        self.db.execute("UPDATE ZASSET SET ZUUID = ? WHERE Z_PK = ?", (uuid, n))
        self.db.execute(
            "INSERT INTO ZADDITIONALASSETATTRIBUTES VALUES (?, 0, ?)", (n, same)
        )
        self.db.executemany(
            "INSERT INTO ZDETECTEDFACE VALUES (?, ?, 0.25, 0.75, ?, 1)",
            [(n, who, size) for who, size in faces],
        )
        self.db.commit()
        for where in ("originals", "resources/derivatives"):
            folder = self.path / where / "0"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{uuid}.jpeg").touch()
        return n


@pytest.fixture
def library(tmp_path: Path) -> Library:
    return Library(tmp_path / "library")


class Maker:
    """As photo.swift, but every picture is 200 by 100."""

    def __init__(self) -> None:
        self.given: list[list[str]] = []

    def __call__(self, _: Path) -> Make:
        def make(lines: Sequence[str]) -> list[str]:
            self.given = [x.split("\t") for x in lines]
            for x in self.given:
                Path(x[0]).touch()
            return [f"{x[0]}\t200\t100" for x in self.given]

        return make


type Run = Callable[..., list[dict[str, Any]]]


@pytest.fixture
def run(library: Library, tmp_path: Path) -> Run:
    def go(*more: str, maker: Maker | None = None) -> list[dict[str, Any]]:
        args = [str(library.path), str(tmp_path / "out"), "--person"]
        args += ["Marigold Snail=marigold", *more]
        from_photos.main(args, maker or Maker())
        return json.loads((tmp_path / "out/faces.json").read_text())

    return go


def numbers(listed: list[dict[str, Any]]) -> list[int]:
    return [int(Path(x["file"]).stem.split("-")[-1]) for x in listed]


def test_the_box_is_from_the_top_left_and_only_who_was_asked_for_has_a_name(
    library: Library, run: Run
) -> None:
    library.photo(1, (1, 0.1), (2, 0.1))
    (it,) = run()
    assert it["taken"].startswith("2001-01-02") and it["file"].startswith(
        "photos/marigold/"
    )
    box = {"left": 40, "top": 15, "width": 20, "height": 20, "kind": "person"}
    assert it["faces"] == [box | {"name": "marigold"}, box | {"name": None}]


def test_one_photo_of_each_day_the_one_with_the_biggest_face(
    library: Library, run: Run
) -> None:
    library.photo(1, (1, 0.1))
    big = library.photo(1.2, (1, 0.2))
    assert numbers(run()) == [big]


def test_what_wont_do_is_left_out(library: Library, run: Run) -> None:
    good = library.photo(1, (1, 0.1), same="a")
    library.photo(2, (1, 0.1), same="a")  # the same picture again
    library.photo(3, (1, 0.01))  # too small
    library.photo(4, (1, 0.1), (1, 0.1))  # there can't be two of her
    library.photo(5, (1, 0.1), trashed=1)
    library.photo(6, (2, 0.1))
    assert numbers(run()) == [good]


def test_alone_and_since(library: Library, run: Run) -> None:
    library.photo(1, (1, 0.1))
    library.photo(400, (1, 0.1), (None, 0.1))
    good = library.photo(401, (1, 0.1))
    assert numbers(run("--alone", "--since", "2002")) == [good]


def test_each_year_has_its_share(library: Library, run: Run) -> None:
    for day in range(100):
        library.photo(day, (1, 0.1))
    for day in range(400, 403):
        library.photo(day, (1, 0.1))
    years = [x["taken"][:4] for x in run("--most", "10")]
    assert years.count("2002") == 3 and years.count("2001") == 7


def test_strangers_are_in_photos_with_nobody_that_was_asked_for(
    library: Library, run: Run
) -> None:
    for day in (1, 2):  # only one of these is chosen as hers
        library.photo(day, (1, 0.1), (None, 0.1))
    good = library.photo(3, (2, 0.1))
    listed = run("--most", "1", "--strangers", "1000")
    assert numbers([x for x in listed if "/strangers/" in x["file"]]) == [good]


def test_an_edited_photo_is_never_the_one_from_before(
    library: Library, run: Run
) -> None:
    library.photo(1, (1, 0.1), edited=1)
    library.photo(2, (1, 0.1))
    maker = Maker()
    run(maker=maker)
    edited, plain = maker.given
    assert ["originals" in x for x in edited[3:]] == [False]
    assert len(plain[3:]) == 2


def test_only_its_owner_can_read_what_it_makes(
    library: Library, run: Run, tmp_path: Path
) -> None:
    library.photo(1, (1, 0.1))
    run()
    for x in [tmp_path / "out", *(tmp_path / "out").rglob("*")]:
        assert x.stat().st_mode & 0o077 == 0, x


def test_it_wont_write_over_anything_or_guess_at_a_name(
    library: Library, run: Run, tmp_path: Path
) -> None:
    library.photo(1, (1, 0.1))
    for bad in ("Tuppence=tuppence", "Bertram", "Bertram=strangers"):
        with pytest.raises(SystemExit):
            run("--person", bad)
        assert not (tmp_path / "out").exists()
    run()
    with pytest.raises(SystemExit):
        run()


def test_its_dates_are_from_2001() -> None:
    assert APPLES.isoformat() == "2001-01-01T00:00:00+00:00"
