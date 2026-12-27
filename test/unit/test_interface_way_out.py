"""There's only one way out for his words, and it's say.py."""

from pathlib import Path

import pytest
from program import MOUTH, ROBIN, everything, his, named, no_way_out

HIS = his("interface", "shared", "between.py")


@pytest.mark.parametrize("path", HIS, ids=named)
def test_nothing_but_say_can_send_his_words_out(path: Path) -> None:
    no_way_out(path, HIS)


def test_there_is_something_to_look_at() -> None:
    of_it = {"hearing.py", "voice.py", "lines.py", "pushover.py", "terminal.py"}
    assert of_it <= {p.name for p in HIS}
    assert (ROBIN / MOUTH).is_file() and ROBIN / MOUTH not in HIS
    trials = everything("interface/trials")
    assert trials and not {*trials} & {*HIS}
