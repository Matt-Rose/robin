"""Draws a circuit board from a list of parts, on KiCad 7's own Python (pcbnew).

`safety_board.py` and `power_board.py` say what is on each board. This file turns that
into a KiCad file. Positions are in mm from the board's top left corner, seen from the
parts' side, with y downwards.

The copper comes from a router, Freerouting, which gives a different answer each time.
So its answer is kept beside each board as a `.ses` file, and `finish` uses that one
unless it's told to route afresh.
"""

import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pcbnew

# KiCad writes the time into what it makes. In UTC, that says nothing of where we are.
os.environ["TZ"] = "UTC"
time.tzset()

HERE = Path(__file__).parent
KICAD_LIBRARY = Path("/usr/share/kicad/footprints")
ROUTER = Path(os.environ.get("FREEROUTING", "freerouting-1.9.0.jar"))

# What KiCad's rules complain about, and is meant. README.md says why.
HARMLESS = {
    "courtyards_overlap",
    "lib_footprint_issues",
    "silk_edge_clearance",
    "silk_over_copper",
    "silk_overlap",
}

# Printed on every board, because the licence says that a board has to say where its
# design is.
LICENCE = ("Licence CERN-OHL-S-2.0", "github.com/Matt-Rose/robin")

FRONT, BACK = pcbnew.F_Cu, pcbnew.B_Cu
FRONT_TEXT, BACK_TEXT = pcbnew.F_SilkS, pcbnew.B_SilkS
COURTYARD = pcbnew.F_CrtYd
FAST = pcbnew.SHAPE_POLY_SET.PM_FAST

# Where the board's top left corner lies on KiCad's own sheet.
CORNER = (100.0, 100.0)

Point = tuple[float, float]


def units(length_mm: float) -> int:
    """KiCad counts in millionths of a mm."""
    return pcbnew.FromMM(length_mm)


def at(x: float, y: float):
    return pcbnew.VECTOR2I(units(CORNER[0] + x), units(CORNER[1] + y))


def square(side: float):
    return pcbnew.VECTOR2I(units(side), units(side))


def degrees(angle: float):
    return pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T)


def courtyard(part):
    """The room that a part needs, as a shape."""
    part.BuildCourtyardCaches()
    return part.GetCourtyard(COURTYARD)


def circle(x: float, y: float, radius: float) -> list[Point]:
    turn = [k * math.pi / 12 for k in range(24)]
    return [(x + radius * math.cos(a), y + radius * math.sin(a)) for a in turn]


class Board:
    def __init__(self, name: str, width: float, height: float, corner_radius: float):
        self.folder = HERE / name
        self.folder.mkdir(exist_ok=True)
        self.path = str(self.folder / f"{name}.kicad_pcb")
        self.session = self.folder / f"{name}.ses"
        self.width, self.height = width, height
        self.board = pcbnew.CreateEmptyBoard()
        self.board.SetFileName(self.path)
        self.nets = {}
        self.parts = {}
        self.track_rules: list[tuple[str, float, list[str], float]] = []
        self._limits()
        self._keep_copper_off_the_edge()
        self._outline(corner_radius)

    # What the board is made of

    def part(
        self,
        ref: str,
        shape: str,
        x: float,
        y: float,
        turn: float,
        value: str,
        pads: dict[str, str | None],
        *,
        middle: bool = True,
        label: str | None = None,
        label_at: Point | None = None,
    ):
        """Puts a part on the board.

        `shape` is a KiCad footprint. `pads` gives the net of each pad, or None for
        one that's joined to nothing. x and y are the middle of the room that it needs,
        or with `middle=False`, its first pad or wherever its maker counts from.
        `label` is printed on the board: "" for nothing, and the part's name by default.
        """
        library, _, footprint = shape.partition(":")
        folder = HERE if library == "robin" else KICAD_LIBRARY
        part = pcbnew.FootprintLoad(str(folder / f"{library}.pretty"), footprint)
        assert part, shape
        part.SetReference(ref)
        part.SetValue(value)
        part.SetFPID(pcbnew.LIB_ID(library, footprint))
        self.board.Add(part)
        part.SetPosition(at(0, 0))
        part.SetOrientationDegrees(turn)
        if middle:
            offset = at(0, 0) - courtyard(part).BBox().GetCenter()
            part.SetPosition(at(x, y) + offset)
        else:
            part.SetPosition(at(x, y))

        joined = set()
        for pad in part.Pads():
            if pad.GetNumber() in pads:
                joined.add(pad.GetNumber())
                if net := pads[pad.GetNumber()]:
                    pad.SetNet(self.net(net))
        assert joined == set(pads), (ref, set(pads) - joined)

        part.Value().SetVisible(False)
        self._label(part, label, label_at)
        self.parts[ref] = part
        return part

    def _label(self, part, label: str | None, label_at: Point | None) -> None:
        room = courtyard(part).BBox()
        upright = label_at is None and room.GetHeight() > 1.3 * room.GetWidth()
        name = part.Reference()
        name.SetTextSize(square(0.8))
        name.SetTextThickness(units(0.15))
        name.SetPosition(at(*label_at) if label_at else room.GetCenter())
        name.SetTextAngle(degrees(90 if upright else 0))
        name.SetVisible(label is None)
        if label:
            middle = room.GetCenter()
            x, y = label_at or (
                pcbnew.ToMM(middle.x) - CORNER[0],
                pcbnew.ToMM(middle.y) - CORNER[1],
            )
            turn = 90 if upright else 0
            self.text(f"{part.GetReference()} {label}", x, y, 0.8, turn=turn)

    def screw_hole(self, x: float, y: float, across: float, head: float) -> None:
        """A bare hole, with no copper under the screw's head."""
        hole = pcbnew.FOOTPRINT(self.board)
        count = sum(ref.startswith("H") for ref in self.parts)
        hole.SetReference(f"H{count + 1}")
        hole.SetValue(f"hole {across}")
        hole.SetAttributes(
            pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES
        )
        pad = pcbnew.PAD(hole)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetSize(square(across))
        pad.SetDrillSize(square(across))
        pad.SetLayerSet(pad.UnplatedHoleMask())
        hole.Add(pad)
        hole.Reference().SetVisible(False)
        hole.Value().SetVisible(False)
        ring = pcbnew.FP_SHAPE(hole, pcbnew.SHAPE_T_CIRCLE)
        ring.SetCenter(pcbnew.VECTOR2I(0, 0))
        ring.SetEnd(pcbnew.VECTOR2I(units(head / 2), 0))
        ring.SetLayer(COURTYARD)
        ring.SetWidth(units(0.05))
        hole.Add(ring)
        self.board.Add(hole)
        hole.SetPosition(at(x, y))
        self.parts[hole.GetReference()] = hole
        self.keep_out(circle(x, y, head / 2), FRONT, BACK)

    def text(
        self,
        words: str,
        x: float,
        y: float,
        size: float,
        *,
        back: bool = False,
        turn: float = 0,
        align_left: bool = False,
        italic: bool = False,
    ) -> None:
        text = pcbnew.PCB_TEXT(self.board)
        text.SetText(words)
        text.SetPosition(at(x, y))
        text.SetLayer(BACK_TEXT if back else FRONT_TEXT)
        text.SetMirrored(back)
        text.SetTextSize(square(size))
        text.SetTextThickness(units(max(0.15, size * 0.15)))  # thinner won't print
        text.SetTextAngle(degrees(turn))
        text.SetHorizJustify(
            pcbnew.GR_TEXT_H_ALIGN_LEFT if align_left else pcbnew.GR_TEXT_H_ALIGN_CENTER
        )
        text.SetItalic(italic)
        self.board.Add(text)

    def net(self, name: str):
        if name not in self.nets:
            self.nets[name] = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(self.nets[name])
        return self.nets[name]

    def pad(self, ref: str, number: str) -> Point:
        """Where one of a part's pads is."""
        for pad in self.parts[ref].Pads():
            if pad.GetNumber() == number:
                place = pad.GetPosition()
                return (
                    pcbnew.ToMM(place.x) - CORNER[0],
                    pcbnew.ToMM(place.y) - CORNER[1],
                )
        raise KeyError(f"{ref}.{number}")

    def move(self, ref: str, dx: float, dy: float) -> None:
        part = self.parts[ref]
        place = part.GetPosition()
        part.SetPosition(pcbnew.VECTOR2I(place.x + units(dx), place.y + units(dy)))

    # Copper

    def track(self, net: str, points: list[Point], width: float, layer: int) -> None:
        """Copper that the router may not move."""
        for start, end in zip(points, points[1:], strict=False):
            track = pcbnew.PCB_TRACK(self.board)
            track.SetStart(at(*start))
            track.SetEnd(at(*end))
            track.SetWidth(units(width))
            track.SetLayer(layer)
            track.SetNet(self.net(net))
            track.SetLocked(True)
            self.board.Add(track)

    def via(self, net: str, x: float, y: float) -> None:
        """A lined hole that joins both sides."""
        via = pcbnew.PCB_VIA(self.board)
        via.SetPosition(at(x, y))
        via.SetWidth(units(0.8))
        via.SetDrill(units(0.4))
        via.SetNet(self.net(net))
        via.SetLocked(True)
        self.board.Add(via)

    def pour(
        self,
        net: str,
        points: list[Point],
        layer: int,
        *,
        priority: int = 0,
        solid: bool = False,
        name: str = "",
    ) -> None:
        """Fills an area with copper. The higher priority wins where two overlap.

        `solid` joins pads to it all round, for heavy currents. Otherwise they have
        spokes, which are easier to solder.
        """
        zone = self._zone(points, layer)
        zone.SetNet(self.net(net))
        zone.SetAssignedPriority(priority)
        zone.SetLocalClearance(units(0.25))
        zone.SetMinThickness(units(0.25))
        zone.SetThermalReliefGap(units(0.3))
        zone.SetThermalReliefSpokeWidth(units(0.6))
        zone.SetPadConnection(
            pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL
        )
        zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if name:
            zone.SetZoneName(name)
        self.board.Add(zone)

    def keep_out(
        self,
        points: list[Point],
        *layers: int,
        tracks_only: bool = False,
        pours_only: bool = False,
        name: str = "",
    ) -> None:
        """No copper here. With `tracks_only`, a pour may still fill it, and with
        `pours_only` a track may still cross it."""
        zone = self._zone(points, *layers)
        zone.SetZoneName(name)
        zone.SetIsRuleArea(True)
        zone.SetDoNotAllowTracks(not pours_only)
        zone.SetDoNotAllowVias(not pours_only)
        zone.SetDoNotAllowCopperPour(not tracks_only)
        zone.SetDoNotAllowPads(False)
        zone.SetDoNotAllowFootprints(False)
        self.board.Add(zone)

    def lift_keep_outs(self, name: str) -> None:
        for zone in list(self.board.Zones()):
            if zone.GetIsRuleArea() and zone.GetZoneName() == name:
                self.board.Remove(zone)

    def _zone(self, points: list[Point], *layers: int):
        zone = pcbnew.ZONE(self.board)
        chosen = pcbnew.LSET()
        for layer in layers:
            chosen.AddLayer(layer)
        zone.SetLayerSet(chosen)
        outline = zone.Outline()
        outline.NewOutline()
        for point in points:
            place = at(*point)
            outline.Append(place.x, place.y)
        return zone

    @property
    def inside(self) -> list[Point]:
        """All of the board but half a mm round its edge, for the ground pours."""
        right, bottom = self.width - 0.5, self.height - 0.5
        return [(0.5, 0.5), (right, 0.5), (right, bottom), (0.5, bottom)]

    # Rules

    def _limits(self) -> None:
        """What a cheap board maker can do, with some to spare."""
        rules = self.board.GetDesignSettings()
        rules.m_TrackMinWidth = units(0.2)
        rules.m_MinClearance = units(0.2)
        rules.m_ViasMinSize = units(0.6)
        rules.m_MinThroughDrill = units(0.3)
        rules.m_CopperEdgeClearance = units(0.4)
        rules.m_HoleClearance = units(0.25)
        rules.m_HoleToHoleMin = units(0.25)
        rules.m_MinResolvedSpokes = 1

    def ordinary_tracks(
        self, width: float, clearance: float = 0.2, via: Point = (0.8, 0.4)
    ) -> None:
        """`via` is a hole between the layers: across its copper, and its drill."""
        ordinary = self.board.GetDesignSettings().m_NetSettings.m_DefaultNetClass
        ordinary.SetClearance(units(clearance))
        ordinary.SetTrackWidth(units(width))
        ordinary.SetViaDiameter(units(via[0]))
        ordinary.SetViaDrill(units(via[1]))

    def special_tracks(
        self, name: str, width: float, nets: list[str], clearance: float
    ) -> None:
        """Width and clearance for some nets. Only the router hears of them: KiCad 7's
        Python can't set them on the board."""
        self.track_rules.append((name, width, nets, clearance))

    def _keep_copper_off_the_edge(self) -> None:
        w, h, margin = self.width, self.height, 0.35
        for left, top, right, bottom in (
            (0, 0, w, margin),
            (0, h - margin, w, h),
            (0, 0, margin, h),
            (w - margin, 0, w, h),
        ):
            strip = [(left, top), (right, top), (right, bottom), (left, bottom)]
            self.keep_out(strip, FRONT)
            self.keep_out(strip, BACK)

    def _outline(self, r: float) -> None:
        w, h = self.width, self.height
        for start, end in (
            ((r, 0), (w - r, 0)),
            ((w, r), (w, h - r)),
            ((w - r, h), (r, h)),
            ((0, h - r), (0, r)),
        ):
            side = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_SEGMENT)
            side.SetStart(at(*start))
            side.SetEnd(at(*end))
            self._edge(side)
        for centre, start in (
            ((r, r), (0, r)),
            ((w - r, r), (w - r, 0)),
            ((w - r, h - r), (w, h - r)),
            ((r, h - r), (r, h)),
        ):
            bend = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_ARC)
            bend.SetCenter(at(*centre))
            bend.SetStart(at(*start))
            bend.SetArcAngleAndEnd(degrees(90))
            self._edge(bend)

    def _edge(self, line) -> None:
        line.SetLayer(pcbnew.Edge_Cuts)
        line.SetWidth(units(0.1))
        self.board.Add(line)

    # Routing, filling and checking

    def route(self, *, afresh: bool) -> None:
        """Adds the router's copper: its saved answer, or a new one that replaces it."""
        self._reload()
        if afresh:
            self._ask_the_router()
        self._read_session()

    def _ask_the_router(self, passes: int = 60) -> None:
        question = self.folder / f"{self.folder.name}.dsn"
        assert pcbnew.ExportSpecctraDSN(self.board, str(question))
        words = question.read_text()
        for rule in self.track_rules:
            words = self._add_rule(words, *rule)
        question.write_text(words)
        self.session.unlink(missing_ok=True)
        command = ["xvfb-run", "-a", "java", "-jar", str(ROUTER)]
        command += ["-de", str(question), "-do", str(self.session)]
        command += ["-mp", str(passes), "-mt", "1", "-da"]
        ran = subprocess.run(command, capture_output=True, text=True, timeout=560)
        assert self.session.exists(), ran.stdout[-1500:] + ran.stderr[-1500:]

    def _add_rule(
        self, words: str, name: str, width: float, nets: list[str], clearance: float
    ) -> str:
        """Moves some nets out of the router's ordinary class, into one of their own."""
        nets = [net for net in nets if net in self.nets]
        start = words.index("(class ")
        end = words.index("(circuit", start)
        ordinary = words[start:end]
        for net in nets:
            ordinary = re.sub(
                rf'(?<=\s)"?{re.escape(net)}"?(?=[\s)])', "", ordinary, count=1
            )
        vias = re.search(r"\(circuit\s*\(use_via [^)]*\)\s*\)", words[end:])
        assert vias
        names = " ".join(f'"{net}"' for net in nets)
        rule = f"(rule (width {width * 1000:g}) (clearance {clearance * 1000:g}))"
        special = f"(class {name} {names}\n{vias.group(0)}\n{rule}\n)\n"
        return words[:start] + special + ordinary + words[end:]

    def _read_session(self) -> None:
        words = self.session.read_text()
        words = words[words.index("(routes") :]
        resolution = re.search(r"\(resolution um (\d+)\)", words)
        assert resolution
        per_mm = float(resolution.group(1)) * 1000

        def place(x: str, y: str) -> Point:
            return float(x) / per_mm, -float(y) / per_mm

        def key(layer: int, a: Point, b: Point):
            ends = [(round(x, 3), round(y, 3)) for x, y in (a, b)]
            return layer, frozenset(ends)

        def mm(point) -> Point:
            return pcbnew.ToMM(point.x), pcbnew.ToMM(point.y)

        # The router repeats the tracks that it was given: put none of those in twice.
        there = {
            key(track.GetLayer(), mm(track.GetStart()), mm(track.GetEnd()))
            for track in self.board.GetTracks()
        }
        holes = {
            (round(mm(via.GetPosition())[0], 2), round(mm(via.GetPosition())[1], 2))
            for via in self.board.GetTracks()
            if via.GetClass() == "PCB_VIA"
        }
        (networks,) = [x for x in parse(words) if x[0] == "network_out"]
        for network in networks[1:]:
            net = self.net(network[1])
            for item in network[2:]:
                if item[0] == "wire":
                    _, side, width, *numbers = item[1]
                    layer = {"F.Cu": FRONT, "B.Cu": BACK}[side]
                    points = [
                        place(x, y)
                        for x, y in zip(numbers[::2], numbers[1::2], strict=True)
                    ]
                    for a, b in zip(points, points[1:], strict=False):
                        if a == b or key(layer, a, b) in there:
                            continue
                        track = pcbnew.PCB_TRACK(self.board)
                        track.SetStart(pcbnew.VECTOR2I(units(a[0]), units(a[1])))
                        track.SetEnd(pcbnew.VECTOR2I(units(b[0]), units(b[1])))
                        track.SetWidth(units(float(width) / per_mm))
                        track.SetLayer(layer)
                        track.SetNet(net)
                        self.board.Add(track)
                elif item[0] == "via":
                    sizes = re.search(r"_(\d+):(\d+)_um", item[1])
                    assert sizes
                    x, y = place(item[2], item[3])
                    if (round(x, 2), round(y, 2)) in holes:
                        continue
                    via = pcbnew.PCB_VIA(self.board)
                    via.SetPosition(pcbnew.VECTOR2I(units(x), units(y)))
                    via.SetWidth(units(int(sizes[1]) / 1000))
                    via.SetDrill(units(int(sizes[2]) / 1000))
                    via.SetNet(net)
                    self.board.Add(via)

    def _reload(self) -> None:
        """Saves the board and reads it back. KiCad doesn't join up the nets of a board
        that was made in memory, and then neither fills nor exports it properly."""
        pcbnew.SaveBoard(self.path, self.board)
        self.board = pcbnew.LoadBoard(self.path)
        self.parts = {part.GetReference(): part for part in self.board.GetFootprints()}
        self.nets = {str(name): net for name, net in self.board.GetNetsByName().items()}

    def finish(self) -> None:
        """Fills the pours, saves, and stops if KiCad's own rules find a mistake."""
        self._reload()
        self.board.BuildConnectivity()
        pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())
        pcbnew.SaveBoard(self.path, self.board)
        report = self.folder / f"{self.folder.name}-drc.txt"
        board = pcbnew.LoadBoard(self.path)
        pcbnew.WriteDRCReport(board, str(report), pcbnew.EDA_UNITS_MILLIMETRES, True)
        found = re.findall(r"^\[(\w+)\]", report.read_text(), re.MULTILINE)
        wrong = sorted(set(found) - HARMLESS)
        if wrong:
            sys.exit(f"WRONG: {', '.join(wrong)}. See {report}")
        print(f"{self.folder.name}: drawn, and KiCad's rules find no mistake")


def parse(words: str) -> list:
    """Nested brackets to nested lists."""
    tokens = iter(re.findall(r'"[^"]*"|\(|\)|[^\s()]+', words))

    def inside() -> list:
        items = []
        for token in tokens:
            if token == ")":
                break
            items.append(inside() if token == "(" else token.strip('"'))
        return items

    return inside()[0]
