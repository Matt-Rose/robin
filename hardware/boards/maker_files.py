"""Reads back the files that go to the board's maker, so that the checks and pictures
are of what will be made, and not of what KiCad thinks it drew."""

import re
import subprocess
import tempfile
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
import pcbnew
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).parent
SIDES = {"F_Cu": pcbnew.F_Cu, "B_Cu": pcbnew.B_Cu}
Image.MAX_IMAGE_PIXELS = None


@dataclass
class Hole:
    x: float
    y: float
    across: float


class MakerFiles:
    """One board's Gerbers and drill files. Positions are in mm on KiCad's sheet."""

    def __init__(self, name: str, dots_per_inch: int = 1000):
        self.name = name
        self.folder = HERE / name / "gerbers"
        self.dots_per_inch = dots_per_inch
        self.pixel = 25.4 / dots_per_inch
        self.board = pcbnew.LoadBoard(str(HERE / name / f"{name}.kicad_pcb"))
        edge = self.board.GetBoardEdgesBoundingBox()
        # The pictures go 1 mm past the board on each side.
        self.left = pcbnew.ToMM(edge.GetLeft()) - 1
        self.top = pcbnew.ToMM(edge.GetTop()) - 1
        self.width = pcbnew.ToMM(edge.GetWidth()) + 2
        self.height = pcbnew.ToMM(edge.GetHeight()) + 2

    def draw(self, layer: str, *, smooth: bool = False) -> np.ndarray:
        """One layer as a picture, from 0 to 1. `gerbv` draws it, and not KiCad."""
        (gerber,) = self.folder.glob(f"{self.name}-{layer}.*")
        corner = f"{self.left / 25.4:.4f}x{-(self.top + self.height) / 25.4:.4f}"
        window = f"{self.width / 25.4:.4f}x{self.height / 25.4:.4f}"
        with tempfile.NamedTemporaryFile(suffix=".png") as picture:
            command = ["gerbv", "-x", "png", "-B", "0", "-D", str(self.dots_per_inch)]
            command += ["-O", corner, "-W", window, "-b", "#000000", "-f", "#FFFFFFFF"]
            command += ["-a"] if smooth else []
            command += ["-o", picture.name, str(gerber)]
            # It always complains about its settings folder, so go by the picture.
            subprocess.run(command, capture_output=True)
            return np.array(Image.open(picture.name).convert("L")) / 255

    @cached_property
    def copper(self) -> dict[str, np.ndarray]:
        """Each side, with every separate piece of copper numbered from 1."""
        return {
            side: ndimage.label(self.draw(side) > 0.5, np.ones((3, 3)))[0]
            for side in SIDES
        }

    def holes(self, kind: str) -> list[Hole]:
        """`kind` is PTH, lined with copper, or NPTH, bare."""
        sizes: dict[str, float] = {}
        across = 0.0
        found = []
        for line in (self.folder / f"{self.name}-{kind}.drl").read_text().split("\n"):
            if size := re.match(r"T(\d+)C([\d.]+)", line):
                sizes[size[1]] = float(size[2])
            elif tool := re.match(r"T(\d+)$", line.strip()):
                across = sizes.get(tool[1], 0.0)
            elif place := re.match(r"X([-\d.]+)Y([-\d.]+)", line):
                found.append(Hole(float(place[1]), -float(place[2]), across))
        return found

    def pieces(self, side: str, x: float, y: float, reach: float) -> set[int]:
        """The numbers of the pieces of copper within reach of a place, in a square."""
        row = int((y - self.top) / self.pixel)
        column = int((x - self.left) / self.pixel)
        k = int(reach / self.pixel) + 1
        rows = slice(max(0, row - k), row + k + 1)
        columns = slice(max(0, column - k), column + k + 1)
        return set(np.unique(self.copper[side][rows, columns]).tolist()) - {0}
