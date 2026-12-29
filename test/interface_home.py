"""An invented home, all on one floor, for trying whether he can find his way: a hall
with four rooms off it. Nobody lives in it. Never put a real one here: it's public."""

from room import Leg, Piece, Room, Wall, box, table

DOOR = 780  # mm, between the frames. Ordinary for an inside door


def across(
    y: float, x1: float, x2: float, *doors: float, wide: float = DOOR
) -> list[Piece]:
    """A wall along x, with a door around each of these."""
    at, found = x1, list[Piece]()
    for door in doors:
        found.append(Wall(at, y, door - wide / 2, y))
        at = door + wide / 2
    return [*found, Wall(at, y, x2, y)]


def along(x: float, y1: float, y2: float) -> list[Piece]:
    return [Wall(x, y1, x, y2)]


def chair(x: float, y: float) -> list[Piece]:
    """Only its legs are where the lidar looks."""
    return [
        *(Leg(x + i * 190, y + j * 190, 18, 0, 450) for i in (-1, 1) for j in (-1, 1)),
        *box(x, y, 420, 420, 450, 480),
    ]


def home(door: float = DOOR) -> Room:
    """9 m by 7. The hall lies along x, 1.2 m wide, with y from -600 to 600."""
    return Room(
        outside=[
            *across(-3600, -1000, 8000),
            *across(3400, -1000, 8000),
            *along(-1000, -3600, 3400),
            *along(8000, -3600, 3400),
        ],
        hall=[
            *across(600, -1000, 8000, 1200, 6100, wide=door),
            *across(-600, -1000, 8000, 2000, 5600, wide=door),
        ],
        between=[*along(3300, 600, 3400), *along(3900, -3600, -600)],
        # The living room: x to 3300, y from 600.
        sofa=box(300, 2950, 2000, 850, 0, 800),
        low_table=table(700, 1950, 900, 500),
        shelves=box(3130, 2300, 300, 1400, 0, 1900),
        # The kitchen: x from 3300, y from 600.
        cupboards=box(5700, 3080, 4400, 600, 0, 900),
        table=table(4500, 1750, 1300, 800),
        chair_1=chair(4200, 1150),
        chair_2=chair(4900, 2350),
        # A bedroom: x to 3900, y to -600.
        bed=box(200, -2650, 2000, 1500, 0, 550),
        desk=table(3300, -3200, 1100, 600),
        # Another: x from 3900, y to -600.
        bed_2=box(7000, -2900, 1900, 1000, 0, 550),
        wardrobe=box(4250, -2700, 600, 1500, 0, 2000),
    )


BEGIN = 0.0, 0.0
PLACES = {  # mm. Where somebody might ask him to come
    "the living room": (2300.0, 1500.0),
    "the kitchen": (6300.0, 1700.0),
    "the bed": (1900.0, -2300.0),
    "the other bedroom": (5700.0, -1900.0),
    "the end of the hall": (7300.0, 0.0),
}
# How somebody would walk him round once, so that he sees every room.
ROUND = [
    *[(1200, 0), (1200, 1300), (2300, 1500), (1200, 1200), (1200, 0)],
    *[(2000, 0), (2000, -1300), (1900, -2300), (2000, -1200), (2000, 0)],
    *[(5600, 0), (5600, -1300), (5700, -1900), (5600, -1200), (5600, 0)],
    *[(6100, 0), (6100, 1300), (6300, 1700), (6100, 1200), (6100, 0)],
    *[(7300, 0), (0, 0)],
]
