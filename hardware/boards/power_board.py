"""The power board, 56 x 40 mm: cuts off a low battery, and takes what a braking wheel
sends back.

    python3 power_board.py            # draws it, with the router's saved copper
    python3 power_board.py --afresh   # asks the router again, and keeps its new answer

After either, run `make.sh`, which writes the maker's files and checks them.

How the cut-off works: Q2 is the switch, and U4 holds it on for as long as the battery,
divided by R14 and R15, is over U4's own 2.5 V. Once it's off nothing holds it on, so it
stays off, even when the battery springs back. C13 starts it: a battery that arrives
suddenly, as when he's switched on, gives it one push.
"""

import sys

from board import BACK, FRONT, LICENCE, Board, circle, units

WIDTH, HEIGHT = 56, 40

RESISTOR = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
RESISTOR_1W = "Resistor_THT:R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal"
SMALL_DIODE = "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
CLAMP = "Diode_THT:D_DO-201AE_P15.24mm_Horizontal"
CERAMIC = "Capacitor_THT:C_Disc_D4.7mm_W2.5mm_P5.00mm"
CAN_5MM = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"
TERMINALS = (
    "TerminalBlock_Phoenix:"
    "TerminalBlock_Phoenix_MKDS-1,5-5-5.08_1x05_P5.08mm_Horizontal"
)
LAMP_PLUG = "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical"
TEST_PAD = "TestPoint:TestPoint_THTPad_D2.0mm_Drill1.0mm"

board = Board("power-board", WIDTH, HEIGHT, corner_radius=2)


def two(ref, shape, x, y, turn, value, one, other, label=None, label_at=None) -> None:
    """A part with two legs, which most are."""
    pads = {"1": one, "2": other}
    board.part(ref, shape, x, y, turn, value, pads, label=label, label_at=label_at)


def terminals() -> None:
    board.part(
        "J11",
        TERMINALS,
        9.5,
        35.2,
        0,
        "5-way 5.08 mm screw terminal, 10 A or more",
        {"1": "OUT", "2": "OUT", "3": "IN", "4": "GND", "5": "M87"},
        middle=False,
        label="",
    )
    board.part(
        "J12",
        LAMP_PLUG,
        39.6,
        35.4,
        0,
        "JST B3B-XH-A (lamps)",
        {"1": "LAMP_ON", "2": "LAMP_MOT", "3": "GND"},
        label="",
    )


def switch() -> None:
    board.part(
        "Q2",
        "Package_TO_SOT_THT:TO-220-3_Horizontal_TabDown",
        12,
        26.9,
        0,
        "IRF4905, with an M3 nylon screw and nut: its tab is live",
        {"1": "GATE", "2": "OUT", "3": "IN", "": None},
        middle=False,
        label="IRF4905",
        label_at=(14.5, 18.5),
    )
    two("R13", RESISTOR, 2.3, 14, 90, "100k", "IN", "GATE", "100k")
    two("R12", RESISTOR, 5.4, 14, 90, "10k", "K", "GATE", "10k")
    two("C6", CERAMIC, 4, 24, 90, "2u2 25V X7R", "GATE", "IN")


def motors_side() -> None:
    """The clamps, and what empties the motors' supply once the relay opens."""
    two("D7", CLAMP, 30.2, 25.2, 0, "1.5KE18A", "IN", "GND", "1.5KE18A")
    two("D8", CLAMP, 30.2, 19.3, 180, "1.5KE18A", "M87", "GND", "1.5KE18A")
    two("R10", RESISTOR_1W, 48.0, 26.6, 0, "1k 1W", "M87", "GND", "1k 1W")
    spare = "1k 1W (only if the bench asks)"
    two("R10B", RESISTOR_1W, 48.0, 22.6, 0, spare, "M87", "GND", "(spare)")


def sensing() -> None:
    left, middle, right = 25.0, 34.9, 44.8
    rows = [2.2, 5.3, 8.4, 11.5, 14.6]
    # The start: one push through C13 when the battery arrives.
    two("C13", CAN_5MM, 10.2, 4.2, 0, "47u 25V", "IN", "S", "47u", (10.8, 0.95))
    # R24 is only there in case the wire from the on/off switch breaks. The switch
    # itself empties this board when it's off.
    two("R24", RESISTOR, left, rows[0], 0, "1M", "IN", "GND", "1M")
    two("R18", RESISTOR, left, rows[1], 0, "100k", "S", "GND", "100k")
    two("D11", SMALL_DIODE, left, rows[2], 0, "1N4148", "S", "GND")
    two("R17", RESISTOR, left, rows[3], 0, "1k", "S", "S2", "1k")
    two("D10", SMALL_DIODE, left, rows[4], 180, "1N4148", "MID", "S2")
    # The divider. C7 rides out short dips, and R14B trims it to 11.2 V.
    two("C7", CAN_5MM, 16.4, 4.2, 0, "47u 25V", "MID", "GND", "47u", (16.9, 0.95))
    two("R15", RESISTOR, middle, rows[0], 0, "10k 1%", "MID", "GND", "10k0")
    two("R16", RESISTOR, middle, rows[1], 0, "10k", "MID", "REF", "10k")
    two("R19", RESISTOR, middle, rows[2], 0, "1k", "MID", "TEST", "1k")
    two("R14B", RESISTOR, middle, rows[3], 0, "trim, about 1k 1%", "MID", "NX", "trim")
    two("R14", RESISTOR, middle, rows[4], 0, "33k2 1%", "OUT", "NX", "33k2")
    two("R11", RESISTOR, right, rows[0], 0, "4k7", "K", "IN", "4k7")
    board.part(
        "U4",
        "Package_TO_SOT_THT:TO-92_Inline_Wide",
        45.7,
        6.9,
        0,
        "onsemi TL431BCLPG or TI TL431BCLP: another maker's legs may differ",
        {"1": "REF", "2": "GND", "3": "K"},
        label_at=(41.2, 6.4),
    )


def lamps_and_tests() -> None:
    two("RL1", RESISTOR, 44.8, 11.6, 0, "1k5", "OUT", "LAMP_ON", "1k5")
    two("RL2", RESISTOR, 44.8, 14.7, 0, "1k5", "M87", "LAMP_MOT", "1k5")
    board.part("TP1", TEST_PAD, 53.4, 11, 0, "test pad", {"1": "TEST"}, label="")
    board.part("TP2", TEST_PAD, 53.4, 15.4, 0, "ground pad", {"1": "GND"}, label="")


def heavy_tracks() -> None:
    """Up to 4 A goes to the Pi and the 5 V supply, on both sides of the board."""
    for layer in (FRONT, BACK):
        board.track("OUT", [(9.5, 35.2), (14.58, 35.2)], 2.4, layer)
        board.track("OUT", [(14.58, 35.2), (14.54, 26.9)], 2.2, layer)
        from_switch = [(19.66, 35.2), (19.66, 31), (17.3, 28), (17.08, 26.9)]
        board.track("IN", from_switch, 1.8, layer)
        board.track("IN", [(19.66, 31), (22.58, 25.2)], 2, layer)
    to_bleed = [(29.82, 35.2), (29.82, 31.2), (38.4, 31.2), (40.4, 29.2), (41.65, 26.6)]
    board.track("M87", to_bleed, 2, FRONT)
    board.track("M87", [(41.65, 26.6), (41.65, 22.6)], 1.6, FRONT)
    board.track("M87", [(41.65, 22.6), (37.82, 19.3)], 1.6, FRONT)
    board.track("OUT", [(14.54, 26.9), (14.54, 24.2)], 2.2, FRONT)


def light_tracks() -> None:
    """Two long ones that the router made a mess of."""
    k = [(6.0, 17.2), (6.0, 11.3), (16.3, 1.0), (39.8, 1.0)]
    k = [board.pad("R12", "1"), *k, board.pad("R11", "1")]
    board.track("K", k, 0.3, BACK)
    supply = [(22.4, 1.0), (47.4, 1.0)]
    supply = [board.pad("R24", "1"), *supply, board.pad("R11", "2")]
    board.track("IN", supply, 0.3, FRONT)


def round_the_tab() -> None:
    """Q2's metal tab is joined to OUT, and so are its screw and nut. So no track runs
    beneath the tab, and no copper lies near the nut."""
    tab = [(9.1, 6.9), (19.9, 6.9), (19.9, 22.7), (9.1, 22.7)]
    board.keep_out(tab, FRONT, tracks_only=True)
    board.keep_out(circle(14.54, 10.2, 5.0), BACK)


def heavy_pours() -> None:
    out = [
        (7, 29.7),
        (13.4, 29.7),
        (13.4, 25.6),
        (15.75, 25.6),
        (15.75, 29),
        (16.9, 31.2),
        (16.9, 39.3),
        (7, 39.3),
    ]
    supply = [
        (16.1, 23.5),
        (25, 23.5),
        (25, 27.3),
        (22.3, 30.5),
        (22.3, 39.3),
        (17.5, 39.3),
        (17.5, 30.6),
        (16.1, 29),
    ]
    motors = [
        (27.4, 39.3),
        (27.4, 30.6),
        (39, 30.6),
        (40.2, 28),
        (40.2, 23.6),
        (36, 21),
        (36, 17.6),
        (40, 17.6),
        (43, 21.5),
        (43, 29),
        (39.8, 32.2),
        (32.2, 32.2),
        (32.2, 39.3),
    ]
    # Cools Q2 through its tab.
    tab = [
        (9.1, 7.0),
        (19.9, 7.0),
        (19.9, 22.7),
        (15.75, 23),
        (15.75, 26.5),
        (13.3, 26.5),
        (13.3, 23),
        (9.1, 22.7),
    ]
    for layer in (FRONT, BACK):
        board.pour("OUT", out, layer, priority=5, solid=True)
        board.pour("IN", supply, layer, priority=5, solid=True)
    board.pour("M87", motors, FRONT, priority=5, solid=True)
    board.pour("OUT", tab, FRONT, priority=4, solid=True)


def wide_spokes() -> None:
    """The terminal and both clamps carry the most. Solid copper would take the heat out
    of an iron, so they have spokes 1.2 mm wide, on both sides."""
    for ref, number in (("J11", "4"), ("D7", "2"), ("D8", "2")):
        for pad in board.parts[ref].Pads():
            if pad.GetNumber() == number:
                pad.SetThermalSpokeWidth(units(1.2))


def lettering() -> None:
    # Each terminal's name, and on the solder side where its wire goes.
    for i, name in enumerate(("OUT F1", "OUT F2", "IN S2", "GND", "MOT 87")):
        x = 9.5 + 5.08 * i
        board.text(name.split()[0], x, 28.75, 0.8)
        board.text(name, x, 31.5, 0.8, back=True)
    for i, name in enumerate(("ON", "MOT", "0V")):
        board.text(name, 37.1 + 2.5 * i, 31.2, 0.8)
    board.text("LAMPS", 39.6, 37.4, 0.8, back=True)
    board.text("TEST", 53.2, 9.1, 0.8)
    board.text("0V", 53.4, 17.3, 0.8)
    board.text("ROBIN POWER BOARD v1", 28, 22.3, 1.4, back=True)
    board.text("OPENS AT 11.2 V", 11.9, 19.5, 0.8, back=True)
    board.text("0V TO TEST TRIPS IT", 11.9, 21, 0.8, back=True)
    for words, y in zip(LICENCE, (27.7, 29.2), strict=True):
        board.text(words, 30.2, y, 0.8, back=True)


def main() -> None:
    for y in (3.2, HEIGHT - 3.2):
        for x in (3.2, WIDTH - 3.2):
            board.screw_hole(x, y, 2.7, head=5.8)
    terminals()
    switch()
    motors_side()
    sensing()
    lamps_and_tests()
    lettering()
    heavy_tracks()
    light_tracks()
    round_the_tab()

    board.ordinary_tracks(0.35)
    board.pour("GND", board.inside, BACK, name="gnd")
    board.route(afresh="--afresh" in sys.argv)
    board.pour("GND", board.inside, FRONT, name="gndf")
    heavy_pours()
    wide_spokes()
    board.finish()


if __name__ == "__main__":
    main()
