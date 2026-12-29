"""An invented floor in files, as ROS 2 saves one: 100 cells by 80, each 50 mm wide,
with a wall all round, whose left lower corner is at (-1, -2)."""

import json
from pathlib import Path


def a_floor(folder: Path, places: bool = True) -> Path:
    folder.mkdir(parents=True)
    wide, high = 100, 80
    greys = bytes(
        0 if i in (0, wide - 1) or j in (0, high - 1) else 254
        for j in range(high)
        for i in range(wide)
    )
    (folder / "home.pgm").write_bytes(b"P5\n# made up\n100 80\n255\n" + greys)
    (folder / "home.yaml").write_text(
        "image: home.pgm\nmode: trinary\nresolution: 0.050\n"
        "origin: [-1.000, -2.000, 0]\nnegate: 0\n"
    )
    if places:
        said = {"places": {"the plant": [1, 0]}, "marks": [], "stands": None}
        (folder / "floor.json").write_text(json.dumps(said))
    return folder
