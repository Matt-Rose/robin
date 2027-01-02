"""Writes each board's list of parts, from the finished board."""

import csv
import re
from pathlib import Path

import pcbnew

HERE = Path(__file__).parent


def in_order(ref: str) -> list[int | str]:
    """So that R2 comes before R10."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", ref)]


for name in ("safety-board", "power-board"):
    board = pcbnew.LoadBoard(str(HERE / name / f"{name}.kicad_pcb"))
    parts: dict[tuple[str, str], list[str]] = {}
    for part in board.GetFootprints():
        ref = part.GetReference()
        if not ref.startswith("H"):  # a hole
            kind = part.GetValue(), str(part.GetFPID().GetLibItemName())
            parts.setdefault(kind, []).append(ref)
    rows = [
        (sorted(refs, key=in_order), value, shape)
        for (value, shape), refs in parts.items()
    ]
    rows.sort(key=lambda row: in_order(row[0][0]))
    with open(HERE / name / f"{name}-parts.csv", "w", newline="") as file:
        sheet = csv.writer(file)
        sheet.writerow(["Where", "How many", "Part", "Shape on the board"])
        for refs, value, shape in rows:
            sheet.writerow([" ".join(refs), len(refs), value, shape])
