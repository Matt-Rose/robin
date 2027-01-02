"""Is each pin joined to what it should be, and to nothing else?

It follows the copper in the maker's files: what touches on each side, and what the
plated holes join. What should be joined is listed below. That list was typed from the
circuit's own page and the parts' datasheets, and not from the layout, so that a mistake
in the layout's list of nets shows up here.
"""

import sys

import pcbnew
from maker_files import SIDES, MakerFiles

# Each line: a name for people, then every pin that must be joined, and no other.
SAFETY_BOARD = """
relay pulse: A1L.20 R1.1 U2.2
U2 output: U2.3 R2.1
after R2: R2.2 C1.1
node X: C1.2 D1.1 D2.2
gate: D2.1 C2.2 R3.2 D5.1 R5.1 D3.2
Q1 gate: R5.2 Q1.1
charger pull: D3.1 R4.1
XLR 2: R4.2 J2.3
XLR 3: R7.2 J2.4
GP13: A1L.17 R7.1 D9.2
Pico 3V3: A1R.5 D9.1 U5.8 R22.2 C12.1
12 V: J6.1 F5.2
stop A: F5.1 J6.2
K86: J6.3 J6.4 R6.2 D4.1
hold: R6.1 D4.2 C3.1
K85: J6.5 Q1.3 C3.2
K87: J6.6 R8.2
sense: R8.1 R9.1 C5.1 A1R.10
5 V: J5.1 D6.2 U3.3 C8.1 U1.14 U2.14 C10.1 C11.1 J1.1
VSYS: D6.1 C4.1 A1R.2
3V3 sensors: U3.2 C9.1 A2.1 J3.1 J7.1 J8.1
reset: A1R.11 S3.1
stop 2: A1L.16 J2.1
lights in: A1R.12 U1.2
lights out: U1.3 R20.1
lights: R20.2 J1.2
SDA0: A1L.6 A2.4 J3.4
SCL0: A1L.7 A2.3 J3.3
mux reset: A1L.5 A2.5
SDA1: A1L.9 J7.3 J8.3
SCL1: A1L.10 J7.4 J8.4
LP up: A1L.11 J7.5
LP down: A1L.12 J8.5
bump L: A1L.14 J9.1
bump R: A1L.15 J9.2
tail switch, spare: A1R.16 J2.6
motor tx: A1L.1 U5.4
motor rx: A1L.2 U5.1 R22.1
motor drive: A1L.4 U5.2 U5.3 R21.1
RS485 A: U5.6 R25.1 R27.1
RS485 B: U5.7 R26.1 R28.1
left motor A: R25.2 J4.1
left motor B: R26.2 J4.2
right motor A: R27.2 J13.1
right motor B: R28.2 J13.2
ground: A1L.3 A1L.8 A1L.13 A1L.18 A1R.3 A1R.8 A1R.13 A1R.18 A2.2 C2.1 C4.2 C5.2 C8.2 \
C9.2 C10.2 C11.2 C12.2 D1.2 D5.2 J1.3 J2.2 J2.5 J3.2 J4.3 J5.2 J5.3 J7.2 J8.2 \
J9.3 J9.4 J13.3 Q1.2 R1.2 R3.1 R9.2 R21.2 S3.2 U1.1 U1.4 U1.5 U1.7 U1.9 U1.10 \
U1.12 U1.13 U2.1 U2.4 U2.5 U2.7 U2.9 U2.10 U2.12 U2.13 U3.1 U5.5
"""

POWER_BOARD = """
in: J11.3 Q2.3 R11.2 R13.1 C6.2 C13.1 R24.1 D7.1
out: J11.1 J11.2 Q2.2 R14.1 RL1.1
ground: J11.4 J12.3 R15.2 C7.2 R18.2 D11.2 R24.2 U4.2 D7.2 D8.2 R10.2 R10B.2 TP2.1
K: U4.3 R11.1 R12.1
gate: R12.2 R13.2 C6.1 Q2.1
trim: R14.2 R14B.2
middle: R14B.1 R15.1 C7.1 R16.1 R19.1 D10.1
reference: R16.2 U4.1
S: C13.2 R18.1 D11.1 R17.1
pulse: R17.2 D10.2
test: R19.2 TP1.1
motors: J11.5 D8.1 R10.1 R10B.1 RL2.1
lamp on: RL1.2 J12.1
lamp motors: RL2.2 J12.2
"""


def joined_pins(files: MakerFiles) -> list[set[str]]:
    """Which pins the copper joins, such as {"R1.1", "U2.2"}."""
    parent: dict[tuple[str, int], tuple[str, int]] = {}

    def group(piece: tuple[str, int]) -> tuple[str, int]:
        parent.setdefault(piece, piece)
        while parent[piece] != piece:
            piece = parent[piece]
        return piece

    def touching(x: float, y: float, reach: float, sides) -> list[tuple[str, int]]:
        return [(s, n) for s in sides for n in files.pieces(s, x, y, reach)]

    for hole in files.holes("PTH"):
        first, *others = touching(hole.x, hole.y, hole.across / 2 + 0.05, SIDES)
        for other in others:
            parent[group(other)] = group(first)

    pins: dict[tuple[str, int], set[str]] = {}
    for part in files.board.GetFootprints():
        for pad in part.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            place = pad.GetPosition()
            reach = pcbnew.ToMM(pad.GetDrillSize().x) / 2 + 0.05
            sides = [side for side, layer in SIDES.items() if pad.IsOnLayer(layer)]
            x, y = pcbnew.ToMM(place.x), pcbnew.ToMM(place.y)
            name = f"{part.GetReference()}.{pad.GetNumber()}"
            groups = {group(piece) for piece in touching(x, y, reach, sides)}
            assert len(groups) == 1, (name, groups)
            pins.setdefault(groups.pop(), set()).add(name)
    return list(pins.values())


def read(listing: str) -> dict[str, frozenset[str]]:
    wanted = {}
    for line in listing.strip().split("\n"):
        what, _, pins = line.partition(": ")
        wanted[what] = frozenset(pins.split())
    return wanted


def check(name: str, listing: str) -> bool:
    found = {frozenset(pins) for pins in joined_pins(MakerFiles(name))}
    wanted = read(listing)
    for what, pins in wanted.items():
        if pins not in found:
            differ = [sorted(other ^ pins) for other in found if other & pins]
            print(f"  WRONG: {what}. Missing or extra: {differ}")
    right = sum(pins in found for pins in wanted.values())
    print(f"{name}: {right} of {len(wanted)} joined groups are right")
    others = found - set(wanted.values())
    alone = sorted(pin for pins in others if len(pins) == 1 for pin in pins)
    print("  joined to nothing:", " ".join(alone) or "none")
    unlisted = [sorted(pins) for pins in others if len(pins) > 1]
    if unlisted:
        print("  WRONG: joined, and not on the list:", unlisted)
    return right == len(wanted) and not unlisted


if __name__ == "__main__":
    boards = (("power-board", POWER_BOARD), ("safety-board", SAFETY_BOARD))
    sys.exit(not all([check(name, listing) for name, listing in boards]))
