"""Is there room round the wiring that could hold the motors' relay closed?

- **The gate's three nets:** anything that leaks into them could turn the relay on, so
  only ground may lie near. Both sides of the board count at once, because copper
  beneath is as close as copper beside.
- **The coil and the stop button:** here ground is the wrong neighbour. A bridge from
  K85 to it closes the relay whatever the Pico does, and one from K86 to 12 V goes round
  the stop button. What solder can bridge is bare copper, so that's what is measured,
  against bare copper and against tracks under the green lacquer.

Measured on the maker's files.
"""

import sys

import numpy as np
import pcbnew
from maker_files import SIDES, MakerFiles
from scipy import ndimage

GUARDED = ("X", "GATE", "Q1G")  # the same as in safety_board.py
LEAST_GAP = 1.0  # mm

COIL = ("V12", "STOP_A", "K86", "K85", "HOLD")  # and this
# A bridge between these blows F5 or changes nothing. Neither closes the relay.
HARMLESS = ({"V12", "STOP_A"}, {"K86", "K85", "HOLD"})
MASKS = {"F_Cu": "F_Mask", "B_Cu": "B_Mask"}


def names_of_pieces(files: MakerFiles) -> dict[str, dict[int, str]]:
    """Which net each piece of copper belongs to, by the pads and tracks on it."""
    names: dict[str, dict[int, str]] = {side: {} for side in SIDES}

    def name(side: str, place, net: str, reach: float) -> None:
        x, y = pcbnew.ToMM(place.x), pcbnew.ToMM(place.y)
        for piece in files.pieces(side, x, y, reach):
            names[side].setdefault(piece, net)

    for part in files.board.GetFootprints():
        for pad in part.Pads():
            hole = pcbnew.ToMM(pad.GetDrillSize().x)
            for side, layer in SIDES.items():
                if pad.GetNetname() and pad.IsOnLayer(layer):
                    reach = hole / 2 + 0.05 if hole else 0
                    name(side, pad.GetPosition(), pad.GetNetname(), reach)
    for track in files.board.GetTracks():
        via = track.GetClass() == "PCB_VIA"
        reach = pcbnew.ToMM(track.GetWidth()) / 2 if via else 0
        for side, layer in SIDES.items():
            if track.IsOnLayer(layer):
                name(side, track.GetStart(), track.GetNetname(), reach)
                name(side, track.GetEnd(), track.GetNetname(), reach)
    return names


def distance(files: MakerFiles, shape: np.ndarray) -> np.ndarray:
    """From each dot to the shape, less a dot, so that no gap reads too large."""
    if not shape.any():
        return np.full(shape.shape, np.inf)
    return ndimage.distance_transform_edt(~shape) * files.pixel - files.pixel


def gate_is_guarded(files: MakerFiles, copper) -> bool:
    nets = {net for side in SIDES for net in copper[side]}
    empty = np.zeros_like(files.copper["F_Cu"], dtype=bool)

    def both(net: str) -> np.ndarray:
        return copper["F_Cu"].get(net, empty) | copper["B_Cu"].get(net, empty)

    good = True
    for guarded in GUARDED:
        away = distance(files, both(guarded))
        gaps = {
            net: round(float(away[both(net)].min()), 2)
            for net in nets - set(GUARDED) - {"GND"}
        }
        nearest = sorted(gaps.items(), key=lambda item: item[1])[:4]
        good = good and nearest[0][1] >= LEAST_GAP
        print(guarded, "nearest, in mm:", nearest)
    return good


def coil_is_clear(files: MakerFiles, copper) -> bool:
    good = True
    for net in COIL:
        gaps: dict[str, float] = {}
        for side in SIDES:
            if net not in copper[side]:
                continue
            bare = files.draw(MASKS[side]) > 0.5
            from_bare = distance(files, copper[side][net] & bare)
            from_all = distance(files, copper[side][net])
            for other, shape in copper[side].items():
                if other == net or any({net, other} <= x for x in HARMLESS):
                    continue
                gap = from_all[shape & bare].min(initial=np.inf)
                gap = min(gap, from_bare[shape].min(initial=np.inf))
                gaps[other] = min(gaps.get(other, np.inf), round(float(gap), 2))
        nearest = sorted(gaps.items(), key=lambda item: item[1])[:4]
        good = good and nearest[0][1] >= LEAST_GAP
        print(net, "nearest that solder could reach, in mm:", nearest)
    return good


def main() -> bool:
    files = MakerFiles("safety-board")
    names = names_of_pieces(files)
    copper: dict[str, dict[str, np.ndarray]] = {}
    for side in SIDES:
        pieces: dict[str, list[int]] = {}
        for piece, net in names[side].items():
            pieces.setdefault(net, []).append(piece)
        copper[side] = {n: np.isin(files.copper[side], x) for n, x in pieces.items()}
    guarded, clear = gate_is_guarded(files, copper), coil_is_clear(files, copper)
    return guarded and clear


if __name__ == "__main__":
    sys.exit(not main())
