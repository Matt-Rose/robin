"""Draws each board as it will arrive, from the maker's files: both sides, dark green
with white lettering and gold pads."""

import cv2
import numpy as np
from maker_files import HERE, MakerFiles


def colour(red: int, green: int, blue: int) -> np.ndarray:
    return np.array([blue, green, red], float)  # OpenCV's order


PAPER = colour(250, 248, 244)
BARE = colour(8, 62, 48)
COPPER = colour(16, 92, 70)  # under the green
PAD = colour(214, 176, 92)
LETTERS = colour(245, 245, 238)


def draw(files: MakerFiles, side: str) -> np.ndarray:
    layers = [f"{side}_Cu", f"{side}_Mask", f"{side}_Silkscreen", "Edge_Cuts"]
    copper, openings, letters, edge = (files.draw(k, smooth=True) for k in layers)
    line = (edge > 0.3).astype(np.uint8)
    mask = np.zeros((line.shape[0] + 2, line.shape[1] + 2), np.uint8)
    cv2.floodFill(line, mask, (2, 2), 2)  # from a corner, so it fills the outside
    inside = line != 2

    picture = np.ones((*line.shape, 3)) * PAPER
    picture[inside] = BARE
    for where, paint in (
        (copper, COPPER),
        (openings * copper, PAD),
        (letters * (1 - openings), LETTERS),
    ):
        share = (where * inside)[..., None]
        picture = picture * (1 - share) + share * paint
    for hole in [*files.holes("PTH"), *files.holes("NPTH")]:
        middle = (
            int((hole.x - files.left) / files.pixel),
            int((hole.y - files.top) / files.pixel),
        )
        radius = int(hole.across / 2 / files.pixel)
        cv2.circle(picture, middle, radius, PAPER.tolist(), -1, cv2.LINE_AA)
    picture = picture.astype(np.uint8)
    return picture[:, ::-1] if side == "B" else picture


for name in ("safety-board", "power-board"):
    files = MakerFiles(name, dots_per_inch=600)
    for side, word in (("F", "front"), ("B", "back")):
        cv2.imwrite(str(HERE / name / f"{name}-{word}.png"), draw(files, side))
