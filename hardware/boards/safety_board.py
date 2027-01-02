"""The safety board, 55 x 84 mm: the Pico that decides whether the wheels may turn.

    python3 safety_board.py            # draws it, with the router's saved copper
    python3 safety_board.py --afresh   # asks the router again, and keeps its new answer

After either, run `make.sh`, which writes the maker's files and checks them.

The robot's back is at the top of the drawing, and his left side on the right. What each
net is for is in `HARDWARE.md`.
"""

import math
import sys

import pcbnew
from board import (
    BACK,
    CORNER,
    FAST,
    FRONT,
    LICENCE,
    Board,
    Point,
    at,
    units,
)

WIDTH, HEIGHT = 55, 84

RESISTOR = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
RESISTOR_2W = "Resistor_THT:R_Axial_DIN0411_L9.9mm_D3.6mm_P15.24mm_Horizontal"
RESISTOR_0805 = "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"
SMALL_DIODE = "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
DIODE_1A = "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal"
CERAMIC = "Capacitor_THT:C_Disc_D4.7mm_W2.5mm_P5.00mm"
CAN_5MM = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"
CAN_6MM = "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"
SOCKET_20 = "Connector_PinSocket_2.54mm:PinSocket_1x20_P2.54mm_Vertical"
SOCKET_5 = "Connector_PinSocket_2.54mm:PinSocket_1x05_P2.54mm_Vertical"
CHIP_14 = "Package_DIP:DIP-14_W7.62mm"
BUTTON = "Button_Switch_THT:SW_Tactile_SPST_Angled_PTS645Vx58-2LFS"
RESETTABLE_FUSE = "Fuse:Fuse_2920_7451Metric_Pad2.10x5.45mm_HandSolder"

# Anything that leaks into these three could hold the motors' relay closed, so only
# ground may lie beside or beneath them (oversight's review, 29 Dec 2026).
GUARDED = ("X", "GATE", "Q1G")
GUARD_GAP = 1.06  # so that at least 1.0 is left once it's made

# The relay's coil and the stop button. A bridge from K85 to ground closes the relay
# whatever the Pico does, and one from K86 to 12 V goes round the stop button. So these
# are drawn by hand too, and nothing comes within 1 mm (review 2, item 3).
COIL = ("V12", "STOP_A", "K86", "K85", "HOLD")

# Where U3's heat goes. Some tracks have to pass below it on the back.
COOL_BACK = [(23.6, 0.9), (45.1, 0.9), (45.1, 12.8), (23.6, 12.8)]
COOL = (  # no other track may cross these
    (FRONT, [(37.7, 5.2), (45.1, 5.2), (45.1, 14.6), (37.7, 14.6)]),
    (BACK, [(34.6, 5.2), (45.1, 5.2), (45.1, 12.8), (34.6, 12.8)]),
)

board = Board("safety-board", WIDTH, HEIGHT, corner_radius=2)


def pico() -> None:
    """On two 20-way sockets, with its USB plug towards the robot's back."""
    board.part(
        "A1L",
        SOCKET_20,
        3.5,
        10.87,
        0,
        "20-way 2.54 mm socket (Pico 2, pins 1 to 20)",
        {
            "1": "GP0_TX",
            "2": "GP1_RX",
            "3": "GND",
            "4": "GP2_DRIVE",
            "5": "GP3_MUXRST",
            "6": "GP4_SDA0",
            "7": "GP5_SCL0",
            "8": "GND",
            "9": "GP6_SDA1",
            "10": "GP7_SCL1",
            "11": "GP8_LPUP",
            "12": "GP9_LPDN",
            "13": "GND",
            "14": "GP10_BUMPL",
            "15": "GP11_BUMPR",
            "16": "GP12_STOP",
            "17": "GP13_CHG",
            "18": "GND",
            "20": "GP15_PULSE",
        },
        middle=False,
        label="",
    )
    # This socket counts down the Pico's other side, so its 1 is the Pico's pin 40.
    board.part(
        "A1R",
        SOCKET_20,
        21.28,
        10.87,
        0,
        "20-way 2.54 mm socket (Pico 2, pins 40 to 21)",
        {
            "2": "VSYS",
            "3": "GND",
            "5": "3V3",
            "8": "GND",
            "10": "GP26_SENSE",
            "11": "RUN",
            "12": "GP22_LIGHTS",
            "13": "GND",
            "16": "GP19_TAIL",
            "18": "GND",
            "19": "GP17",
            "20": "GP16",
        },
        middle=False,
        label="",
    )
    board.part(
        "S3",
        BUTTON,
        8.5,
        2.75,
        0,
        "right-angle 6 mm button, C&K PTS645VL58-2LFS (reset)",
        {"1": "RUN", "2": "GND", "": None},
        middle=False,
        label="",
    )


def multiplexer() -> None:
    """Adafruit's board stands over this one, on a socket and two 11 mm spacers."""
    x, y = 33.7, 1.0  # the middle of its back edge
    board.part(
        "A2",
        SOCKET_5,
        x - 5.08,
        y + 38.1,
        90,
        "5-way 2.54 mm socket (Adafruit PCA9548, 5626)",
        {"1": "3V3S", "2": "GND", "3": "GP5_SCL0", "4": "GP4_SDA0", "5": "GP3_MUXRST"},
        middle=False,
        label="",
    )
    board.screw_hole(x - 7.62, y + 2.54, 2.7, head=5.2)
    board.screw_hole(x + 7.75, y + 2.54, 2.7, head=5.2)


def side_plug(ref: str, kind: str, y: float, use: str, nets: list[str]) -> None:
    """A plug that's entered from the robot's left. PH is JST's 2 mm row, XH its 2.5."""
    n = len(nets)
    if kind == "PH":
        shape = f"Connector_JST:JST_PH_S{n}B-PH-K_1x{n:02}_P2.00mm_Horizontal"
        name, from_edge = f"JST S{n}B-PH-K-S ({use})", 6.25
    else:
        shape = f"Connector_JST:JST_XH_S{n}B-XH-A_1x{n:02}_P2.50mm_Horizontal"
        name, from_edge = f"JST S{n}B-XH-A ({use})", 9.2
    board.part(ref, shape, 46, y, 90, name, numbered(nets), label="")
    board.move(ref, WIDTH - from_edge - board.pad(ref, "1")[0], 0)


def front_plug(ref: str, x: float, use: str, nets: list[str]) -> None:
    n = len(nets)
    shape = f"Connector_JST:JST_PH_S{n}B-PH-K_1x{n:02}_P2.00mm_Horizontal"
    name = f"JST S{n}B-PH-K-S ({use})"
    board.part(ref, shape, x, 78, 0, name, numbered(nets), label="")
    board.move(ref, 0, HEIGHT - 6.25 - board.pad(ref, "1")[1])


def numbered(nets: list[str]) -> dict[str, str | None]:
    return {str(i): net for i, net in enumerate(nets, 1)}


def plugs() -> None:
    sda0, scl0, sda1, scl1 = "GP4_SDA0", "GP5_SCL0", "GP6_SDA1", "GP7_SCL1"
    side_plug("J1", "PH", 9.6, "lights", ["5V", "LIGHTS", "GND"])
    # The last one is a spare, for a tail switch, which works against the ground on 5.
    tail = ["GP12_STOP", "GND", "CHG2", "CHG3", "GND", "GP19_TAIL"]
    side_plug("J2", "PH", 21.2, "tail", tail)
    side_plug("J3", "PH", 33.8, "battery sensor", ["3V3S", "GND", scl0, sda0])
    side_plug("J4", "PH", 43.4, "left motor", ["LEFT_A", "LEFT_B", "GND"])
    side_plug("J5", "XH", 53.1, "5 V in", ["5V", "GND", "GND"])
    relay = ["V12", "STOP_A", "K86", "K86", "K85", "M87"]
    side_plug("J6", "XH", 67.9, "relay and stop button", relay)
    for pad in board.parts["J6"].Pads():  # narrower, so that they're 1 mm apart
        size = pad.GetSize()
        pad.SetSize(pcbnew.VECTOR2I(units(1.45), size.y))
    front_plug("J7", 12.0, "look-up sensor", ["3V3S", "GND", sda1, scl1, "GP8_LPUP"])
    front_plug("J8", 25.1, "look-down sensor", ["3V3S", "GND", sda1, scl1, "GP9_LPDN"])
    # In this order, so that nothing is shorted if it's plugged in where J3's belongs.
    bumper = ["GP10_BUMPL", "GP11_BUMPR", "GND", "GND"]
    front_plug("J9", 37.2, "bumper", bumper)
    # Upright, because no edge has room for another that lies down.
    board.part(
        "J13",
        "Connector_JST:JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical",
        2.5,
        65.4,
        90,
        "JST B3B-PH-K-S (right motor)",
        numbered(["RIGHT_A", "RIGHT_B", "GND"]),
        label="",
    )


def under_the_pico() -> None:
    """Two level shifters, from the Pico's 3.3 V to 5 V. Spare inputs go to ground."""
    supply = {"7": "GND", "14": "5V"}
    spare = dict.fromkeys(["1", "4", "5", "9", "10", "12", "13"], "GND")
    shifter = "SN74AHCT125N"
    lights = {**supply, **spare, "2": "GP22_LIGHTS", "3": "LIGHTS5"}
    relay = {**supply, **spare, "2": "GP15_PULSE", "3": "PUMP"}
    board.part("U1", CHIP_14, 12.4, 27.2, 0, f"{shifter} (lights)", lights)
    board.part("U2", CHIP_14, 12.4, 49.2, 0, f"{shifter} (relay)", relay)
    board.part("C11", CERAMIC, 12.4, 38.2, 0, "100n X7R", {"1": "5V", "2": "GND"})
    board.part("C10", CERAMIC, 12.4, 16.2, 0, "100n X7R", {"1": "5V", "2": "GND"})
    two("R20", RESISTOR, 12.4, 12.9, 0, "330", "LIGHTS5", "LIGHTS", "330")


def two(ref, shape, x, y, turn, value, one, other, label=None) -> None:
    """A part with two legs, which most are."""
    board.part(ref, shape, x, y, turn, value, {"1": one, "2": other}, label=label)


def relay_pump() -> None:
    """Turns the Pico's pulses into a steady voltage on the gate. No pulses, no gate."""
    left, right = 9.7, 19.45
    rows = [62.75, 65.8, 68.85, 71.6, 74.4]
    two("R1", RESISTOR, left, rows[0], 0, "4k7", "GP15_PULSE", "GND", "4k7")
    two("R2", RESISTOR, left, rows[1], 0, "220", "PUMP", "CP", "220")
    two("C1", CERAMIC, left, rows[2], 0, "1u 25V X7R", "CP", "X")
    two("D1", SMALL_DIODE, left, rows[3], 0, "BAT85", "X", "GND")
    two("D2", SMALL_DIODE, left, rows[4], 180, "BAT85", "GATE", "X")
    # The charger's wire pulls the gate down by itself, without the Pico.
    two("R4", RESISTOR, right, rows[0], 0, "10", "CHG2R", "CHG2", "10R")
    two("D3", SMALL_DIODE, right, rows[1], 0, "BAT85", "CHG2R", "GATE")
    two("R3", RESISTOR, right, rows[2], 0, "100k 1%", "GND", "GATE", "100k")
    two("D5", SMALL_DIODE, right, rows[3], 180, "5V6 0.5W zener", "GATE", "GND", "5V6")
    two("C2", CERAMIC, right + 0.6, rows[4], 0, "220n 25V X7R", "GND", "GATE")


def relay_coil() -> None:
    """Q1 switches the coil. C3 then holds the relay for long enough to brake."""
    board.part(
        "C3",
        "robin:C3_lying_D12.5_L25_P5",
        31.0,
        43.6,
        0,
        "2200u 25V 105C 12.5x25 mm",
        {"1": "HOLD", "2": "K85"},
        middle=False,
    )
    two("R5", RESISTOR, 29.4, 73.5, 0, "100", "GATE", "Q1G", "100R")
    board.part(
        "Q1",
        "Package_TO_SOT_SMD:SOT-23",
        36.6,
        73.4,
        0,
        "AO3400A",
        {"1": "Q1G", "2": "GND", "3": "K85"},
        label_at=(36.6, 71.2),
    )
    # Its pads are cut short on the inside, so that ground fits between gate and drain.
    for pad in board.parts["Q1"].Pads():
        outwards = units(0.2 if pad.GetNumber() == "3" else -0.2)
        place = pad.GetPosition()
        pad.SetSize(pcbnew.VECTOR2I(units(1.075), units(0.6)))
        pad.SetPosition(pcbnew.VECTOR2I(place.x + outwards, place.y))
        pad.SetLocalCoord()  # or KiCad forgets the move when it saves
    two("R6", RESISTOR_2W, 40.7, 66.6, 90, "47 2W", "HOLD", "K86", "47R 2W")
    two("D4", DIODE_1A, 40.2, 50.7, 90, "1N5819", "K86", "HOLD")
    fuse = "Bourns MF-SM100/33"
    two("F5", RESETTABLE_FUSE, 38.4, 21.2, 0, fuse, "STOP_A", "V12", "1.1A")


def supplies() -> None:
    """Under the multiplexer, so nothing here may be over 7 mm high."""
    board.part(
        "U3",
        "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
        39.3,
        10.7,
        0,
        "3.3 V 1 A regulator, 1117 pin order (choose after the sensor test)",
        {"1": "GND", "2": "3V3S", "3": "5V"},
    )
    low = "7 mm high at most"
    two("C8", CAN_5MM, 26.4, 9.6, 0, f"22u 16V, {low}", "5V", "GND", "")
    two("C9", CAN_5MM, 32.0, 9.6, 0, f"22u 16V, {low}", "3V3S", "GND", "")
    two("C4", CAN_6MM, 27.0, 15.9, 0, f"100u 16V, {low}", "VSYS", "GND", "")
    two("D6", DIODE_1A, 37.0, 16.2, 180, "1N5819", "VSYS", "5V")


def cooling() -> None:
    """Lined holes round U3's tab, which is its output, to join the copper on both
    sides. The pours come after the routing, and no other track may cut them."""
    left, tab = [
        (pcbnew.ToMM(p.GetPosition().x) - CORNER[0], board.pad("U3", "2")[1])
        for p in sorted(board.parts["U3"].Pads(), key=lambda p: p.GetPosition().x)
        if p.GetNumber() == "2"
    ]
    x, y = tab
    board.track("3V3S", [left, tab], 0.8, FRONT)
    for dx in (-1.2, 0, 1.2):
        board.track("3V3S", [(x + dx, y - 3.5), (x + dx, y)], 0.6, FRONT)
        board.via("3V3S", x + dx, y - 3.5)
        board.via("3V3S", x + dx, y - 2.7)
    for dy in (-1.6, -0.8, 0, 0.8, 1.6):
        board.track("3V3S", [(x, y + dy), (x + 1.9, y + dy)], 0.6, FRONT)
        board.via("3V3S", x + 1.9, y + dy)
    for layer, area in COOL:
        board.keep_out(area, layer, tracks_only=True, name="cooling")


def cooling_pours() -> None:
    for layer, area in (COOL[0], (BACK, COOL_BACK)):
        board.pour("3V3S", area, layer, priority=3, solid=True)


def senses() -> None:
    """The motors' supply after the relay, and whether the charger is plugged in."""
    two("R8", RESISTOR, 28.2, 20.85, 0, "100k 1%", "GP26_SENSE", "M87", "100k")
    two("R9", RESISTOR, 28.2, 23.85, 0, "22k 1%", "GP26_SENSE", "GND", "22k")
    two("C5", CERAMIC, 27.1, 26.85, 0, "100n X7R", "GP26_SENSE", "GND")
    two("R7", RESISTOR, 38.3, 25.75, 0, "2k2", "GP13_CHG", "CHG3", "2k2")
    two("D9", SMALL_DIODE, 38.3, 28.55, 0, "BAT85", "3V3", "GP13_CHG")


def motors_link() -> None:
    """RS485. R21 keeps it listening, and R22 quiet, while the Pico restarts.

    Each motor has a plug of its own, with a resistor in each wire. So a lead that's
    shorted or pulled out deafens one motor and not both (review 2, item 17).
    """
    board.part(
        "U5",
        "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
        39.6,
        32.9,
        0,
        "THVD1400DR, and no substitute",
        {
            "1": "GP1_RX",
            "2": "GP2_DRIVE",
            "3": "GP2_DRIVE",
            "4": "GP0_TX",
            "5": "GND",
            "6": "RS_A",
            "7": "RS_B",
            "8": "3V3",
        },
    )
    two("R21", RESISTOR, 28.4, 29.85, 0, "10k", "GP2_DRIVE", "GND", "10k")
    two("R22", RESISTOR, 28.4, 32.85, 0, "10k", "GP1_RX", "3V3", "10k")
    two("C12", CERAMIC, 27.1, 35.85, 0, "100n X7R", "3V3", "GND")
    for ref, y, one, other in (
        ("R28", 37.3, "RS_B", "RIGHT_B"),
        ("R26", 39.2, "RS_B", "LEFT_B"),
        ("R25", 41.1, "RS_A", "LEFT_A"),
        ("R27", 43.0, "RS_A", "RIGHT_A"),
    ):
        two(ref, RESISTOR_0805, 43.9, y, 0, "47", one, other, "")


def lettering() -> None:
    # On the parts' side: what each plug is for, and what the multiplexer would hide.
    for words, y in (("LIGHTS", 9.6), ("TAIL", 21.2), ("BATT I2C", 33.8)):
        board.text(words, 51.6, y, 0.8, turn=90)
    board.text("MOTOR L", 51.6, 43.4, 0.8, turn=90)
    board.text("MOTOR R", 2.4, 73.3, 0.8, turn=90)
    for words, y in (("5V IN", 53.2), ("RELAY", 67.9)):
        board.text(words, 48.2, y, 0.8, turn=90)
    for words, x in (("LOOK UP", 12), ("LOOK DOWN", 25.1), ("BUMPER", 37.2)):
        board.text(words, x, 80.2, 0.9)
    board.text("RESET", 10.75, 8.0, 0.8)
    board.text("USB", 12.4, 10.4, 0.8)
    board.text("C8 22u", 26.4, 6.45, 0.8)
    board.text("C9 22u", 32.0, 6.45, 0.8)
    board.text("C4 100u", 32.6, 13.55, 0.8)

    # On the solder side: each pin's name, beside its pin.
    for ref, names in (
        ("J1", ["5V", "LED", "0V"]),
        ("J2", ["STOP", "0V", "CHG2", "CHG3", "0V", "SPARE"]),
        ("J3", ["3V3", "0V", "SCL", "SDA"]),
        ("J4", ["LA", "LB", "0V"]),
        ("J5", ["5V", "0V", "0V"]),
        ("J6", ["12V", "STOP1", "STOP1", "K86", "K85", "M87"]),
    ):
        gap = 1.9 if ref in ("J5", "J6") else 1.6  # XH pads are larger
        for number, name in enumerate(names, 1):
            x, y = board.pad(ref, str(number))
            board.text(name, x - gap, y, 0.8, back=True, align_left=True)
    for ref in ("J7", "J8"):
        for number, name in enumerate(["3V3", "0V", "SDA", "SCL", "LP"], 1):
            x, y = board.pad(ref, str(number))
            board.text(name, x, y - 1.9, 0.8, back=True, turn=90)
    for number, name in enumerate(["L", "R", "0V", "0V"], 1):
        x, y = board.pad("J9", str(number))
        board.text(name, x, y - 1.8, 0.8, back=True)

    for number, name in enumerate(["RA", "RB", "0V"], 1):
        x, y = board.pad("J13", str(number))
        board.text(name, x + 1.95, y, 0.8, back=True)

    board.text("ROBIN SAFETY BOARD v1", 28.5, 59.5, 1.4, back=True, turn=90)
    # It would stop the Pico's program: see the repository's `decisions.md`, 7.
    warning = "BOOTSEL stays covered on purpose"
    board.text(warning, 31.2, 59.5, 0.85, back=True, turn=90)
    for words, x in zip(LICENCE, (33.6, 35.4), strict=True):
        board.text(words, x, 59.5, 0.85, back=True, turn=90)

    # Out of sight, facing the shelf: Puck's farewell, the last couplet of A Midsummer
    # Night's Dream, where he calls himself Robin.
    middle = WIDTH / 2
    first, last = (
        "Give me your hands, if we be friends,",
        "And Robin shall restore amends.",
    )
    board.text(first, middle, 80.35, 1.1, back=True, italic=True)
    board.text(last, middle, 82.2, 1.1, back=True, italic=True)


def guarded_tracks() -> None:
    """Drawn by hand, short and direct, before the router may touch the rest."""
    pad = board.pad
    d5 = pad("D5", "1")
    for net, points in (
        ("X", [pad("C1", "2"), (9.45, 71.6), pad("D1", "1"), pad("D2", "2")]),
        ("GATE", [pad("D2", "1"), (14.91, 73.0), (21.8, 73.0), d5]),
        ("GATE", [pad("D3", "2"), pad("R3", "2"), d5, (23.26, 73.0), pad("C2", "2")]),
        ("GATE", [(23.26, 73.0), (23.76, 73.5), pad("R5", "1")]),
        ("Q1G", [pad("R5", "2"), (34.4, 73.5), pad("Q1", "1")]),
    ):
        board.track(net, points, 0.3, FRONT)


def bumper_tracks() -> None:
    """Round the corner by the edges, out of the way of everything else."""
    pad = board.pad
    (x, left), (_, right) = pad("A1L", "14"), pad("A1L", "15")
    (jx, jy), (kx, ky) = pad("J9", "1"), pad("J9", "2")
    inner = [(x, left), (4.7, left + 1.2), (4.7, 60.1), (4.2, 60.6), (4.2, 69.2)]
    inner += [(3.5, 69.9), (3.5, 75.9), (6.6, 79.0), (jx - 0.6, 79.0), (jx, jy)]
    outer = [(x, right), (2.2, right + 1.3), (2.2, 60.3), (3.7, 61.8), (3.7, 69.0)]
    outer += [(3.0, 69.7), (3.0, 76.1), (6.4, 79.5), (kx - 1.1, 79.5), (kx, ky)]
    board.track("GP10_BUMPL", inner, 0.25, BACK)
    board.track("GP11_BUMPR", outer, 0.25, BACK)


def motor_tracks() -> None:
    """From the link's chip to the four resistors."""
    pad = board.pad
    (ax, ay), (bx, by) = pad("U5", "6"), pad("U5", "7")
    b = [(bx, by), (43.55, by), (43.55, 36.2), pad("R28", "1"), pad("R26", "1")]
    a = [(ax, ay), (40.1, ay), (40.1, 36.0), (41.7, 37.6), (41.7, 40.5)]
    board.track("RS_B", b, 0.25, FRONT)
    board.track("RS_A", [*a, pad("R25", "1"), pad("R27", "1")], 0.25, FRONT)


def coil_tracks() -> None:
    """By hand as well. The two 12 V ones run under the plugs, along the edge."""
    pad = board.pad
    via, side = (39.4, 70.6), 46.5
    below, drain = pad("J6", "5"), pad("Q1", "3")
    for net, points, layer in (
        (
            "V12",
            [pad("J6", "1"), (53.6, pad("J6", "1")[1]), (53.6, 13.9), (side, 13.9)],
            FRONT,
        ),
        ("V12", [(side, 13.9), (side, pad("F5", "2")[1]), pad("F5", "2")], FRONT),
        (
            "STOP_A",
            [pad("J6", "2"), (51.9, pad("J6", "2")[1]), (51.9, 28.5), (45.5, 28.5)],
            BACK,
        ),
        ("STOP_A", [(45.5, 28.5), (45.5, 23), (38.7, 23), (36.9, 21.2)], BACK),
        ("STOP_A", [(36.9, 21.2), pad("F5", "1")], FRONT),
        ("K86", [pad("J6", "3"), pad("J6", "4"), (43.5, pad("J6", "4")[1])], FRONT),
        ("K86", [(43.5, pad("J6", "4")[1]), (43.5, 61.8), pad("R6", "2")], FRONT),
        ("K86", [pad("R6", "2"), pad("D4", "1")], FRONT),
        ("K85", [drain, (38.6, 73.4), (39.4, 72.6), via], FRONT),
        ("K85", [via, below], BACK),
        ("K85", [via, (28.5, 59.7), pad("C3", "2")], FRONT),
        ("HOLD", [pad("R6", "1"), (37.6, 71.1), (37.6, 48.2), pad("D4", "2")], BACK),
        ("HOLD", [pad("D4", "2"), (38.2, 43.6), pad("C3", "1")], BACK),
    ):
        board.track(net, points, 0.6, layer)
    board.via("K85", *via)
    board.via("STOP_A", 36.9, 21.2)


def lights_tracks() -> None:
    """Round U3's copper, where the router rarely finds the way."""
    pad = board.pad
    words = [pad("J1", "2"), (46.3, 9.6), (46.3, 13.6), (24.3, 13.6), (22.84, 12.14)]
    board.track("LIGHTS", [*words, (19.5, 12.14), pad("R20", "2")], 0.2, BACK)
    supply = [pad("J1", "1"), (47.4, 12.95), (47.4, 14.5), (33.6, 14.5)]
    board.track("5V", [*supply, pad("D6", "2")], 0.6, BACK)


def near(
    nets: tuple[str, ...],
    gap: float,
    sides: tuple[int, ...],
    *,
    pads_only: bool = False,
) -> list[list[Point]]:
    """Everything within `gap` of these nets' copper on these sides.

    `pads_only` leaves out the tracks, and Q1, whose own legs are closer than that."""
    area = pcbnew.SHAPE_POLY_SET()

    def add(a: Point, b: Point, reach: float) -> None:
        """Everything within reach of the line from a to b."""
        heading = math.atan2(b[1] - a[1], b[0] - a[0])
        reach /= math.cos(math.pi / 32)  # so that the corners' flats are outside it
        shape = pcbnew.SHAPE_POLY_SET()
        shape.NewOutline()
        for end, start in ((b, heading - math.pi / 2), (a, heading + math.pi / 2)):
            for k in range(17):
                angle = start + k * math.pi / 16
                x, y = (
                    end[0] + reach * math.cos(angle),
                    end[1] + reach * math.sin(angle),
                )
                shape.Append(at(x, y).x, at(x, y).y)
        area.BooleanAdd(shape, FAST)

    def place(point) -> Point:
        return pcbnew.ToMM(point.x) - CORNER[0], pcbnew.ToMM(point.y) - CORNER[1]

    for track in [] if pads_only else board.board.GetTracks():
        if track.GetNetname() in nets and any(track.IsOnLayer(x) for x in sides):
            reach = pcbnew.ToMM(track.GetWidth()) / 2 + gap
            add(place(track.GetStart()), place(track.GetEnd()), reach)
    for ref, part in board.parts.items():
        if pads_only and ref == "Q1":
            continue
        for pad in part.Pads():
            if pad.GetNetname() not in nets:
                continue
            if not any(pad.IsOnLayer(side) for side in sides):
                continue
            x, y = place(pad.GetPosition())
            wide, high = pcbnew.ToMM(pad.GetSize().x), pcbnew.ToMM(pad.GetSize().y)
            if pad.GetOrientationDegrees() % 180:
                wide, high = high, wide
            across, along = max(wide - high, 0) / 2, max(high - wide, 0) / 2
            half = min(wide, high) / 2
            rounding = {
                pcbnew.PAD_SHAPE_RECT: 0,
                pcbnew.PAD_SHAPE_ROUNDRECT: pcbnew.ToMM(pad.GetRoundRectCornerRadius()),
            }.get(pad.GetShape(), half)
            reach = (half - rounding) * math.sqrt(2) + rounding + gap
            add((x - across, y - along), (x + across, y + along), reach)
    lines = [area.COutline(i) for i in range(area.OutlineCount())]
    return [[place(x.CPoint(k)) for k in range(x.PointCount())] for x in lines]


def fence() -> None:
    """Keeps the router's tracks away from the nets that were drawn by hand.

    Ground may still fill it. `check_guard.py` measures the gaps on the finished board.
    """
    for points in near(GUARDED, GUARD_GAP, (FRONT, BACK)):
        for layer in (FRONT, BACK):
            board.keep_out(points, layer, tracks_only=True, name="fence")
    for layer in (FRONT, BACK):
        for points in near(COIL, GUARD_GAP, (layer,)):
            board.keep_out(points, layer, tracks_only=True, name="fence")


def pull_back_the_ground() -> None:
    """From the coil's bare pads, where a blob of solder could reach it, and from all of
    K85, because a bridge from that to ground is what closes the relay."""
    for layer in (FRONT, BACK):
        coil = near(COIL, GUARD_GAP, (layer,), pads_only=True)
        for points in coil + near(("K85",), GUARD_GAP, (layer,)):
            board.keep_out(points, layer, pours_only=True)


def main() -> None:
    for y in (2, HEIGHT - 2):
        for x in (2, WIDTH - 2):
            board.screw_hole(x, y, 2.2, head=6.8)
    pico()
    multiplexer()
    plugs()
    under_the_pico()
    relay_pump()
    relay_coil()
    supplies()
    cooling()
    senses()
    motors_link()
    lettering()
    guarded_tracks()
    bumper_tracks()
    motor_tracks()
    coil_tracks()
    lights_tracks()

    board.ordinary_tracks(0.2, via=(0.6, 0.3))  # it's full
    board.special_tracks("Wide", 0.8, ["5V", "VSYS", "3V3S"], 0.2)
    board.special_tracks("Ground", 0.4, ["GND"], 0.2)
    pump = ["GP15_PULSE", "PUMP", "CP", *GUARDED]
    board.special_tracks("Relay", 0.3, pump, 0.3)
    fence()
    board.route(afresh="--afresh" in sys.argv)
    board.lift_keep_outs("fence")
    board.lift_keep_outs("cooling")
    cooling_pours()
    pull_back_the_ground()
    board.pour("GND", board.inside, BACK, name="gnd")
    board.pour("GND", board.inside, FRONT, name="gndf")
    board.finish()


if __name__ == "__main__":
    main()
