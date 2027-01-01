"""agent/README.md says where everything is. Somebody who's new begins there, so a file
that isn't in it may as well not be."""

import re
from collections import Counter
from pathlib import Path

from robin.agent import mind

README = Path(__file__).parents[2] / "agent" / "README.md"


def test_every_file_of_his_mind_is_in_the_readme_once() -> None:
    text = README.read_text()
    [part] = re.findall(r"^## Where everything is\n(.*?)^## ", text, re.M | re.S)
    part = part.split("| Elsewhere |")[0]
    rows = [line.split("|")[1] for line in part.splitlines() if line.startswith("| `")]
    named = Counter(re.findall(r"`(\w+\.py)`", " ".join(rows)))
    files = {f.name for f in Path(mind.__file__).parent.glob("*.py")}
    assert named == Counter(files - {"__init__.py"})
