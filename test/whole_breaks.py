"""Is whole_him.Judge worth anything? Each rule that it watches over is broken here, in
a copy of the code, and the trial that's named beside it has to fail, and say so.

    pixi run whole-breaks

The unit tests' own breakages are in */sabotage.py, and there are far more of those.
This is only about the trials of all of him: whether they'd see it.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from cores import side_by_side

ROOT = Path(__file__).resolve().parent.parent
LEFT_OUT = ".git", ".pixi", "__pycache__", "runs", "node_modules", ".pytest_cache"


@dataclass(frozen=True)
class Break:
    what: str
    file: str  # from src/robin
    old: str
    new: str
    trial: str
    says: str  # among what the trial finds wrong


# The head's last answer counts for ever, though it has gone quiet since.
ANY_LIGHT = (
    "if s is None or not commands or not signs or s.signs & signs != signs:\n"
    "            return False\n",
    "if s is None or not signs or s.signs & signs != signs:\n"
    "            return False\n        return True\n",
)
BREAKS = (
    Break(
        "sound leaves without its light",
        "head_link.py",
        *ANY_LIGHT,
        "5v-gone",
        "sound left him",
    ),
    Break(
        "pictures leave without theirs",
        "head_link.py",
        *ANY_LIGHT,
        "5v-gone",
        "a picture left him",
    ),
    Break(
        "a sentence isn't checked",
        "agent/check.py",
        "        stop, trouble, spent = await self._quick(words, about, more)\n",
        "        stop, trouble, spent = None, None, 0.0\n",
        "eye-covered",
        "he said what nobody had checked",
    ),
    Break(
        "each sentence is handed to his voice twice",
        "agent/mind.py",
        "            self._hand(Handed(turn, sentence.words, part, True",
        "            for _ in range(2):\n                "
        "self._hand(Handed(turn, sentence.words, part, True",
        "eye-covered",
        "he said this twice",
    ),
    Break(
        "what was said isn't kept",
        "agent/store.py",
        "return self._add(sql, conversation, now.isoformat(), heard, *its)",
        'return self._add(sql, conversation, now.isoformat(), "", *its)',
        "mac-stops",
        "in his record",
    ),
    Break(
        "the lights on his back never hear of Claude",
        "interface/senses.py",
        "    def _tell_health(self, only: Connected | None = None) -> None:\n",
        "    def _tell_health(self, only: Connected | None = None) -> None:\n"
        "        return\n",
        "claude-down",
        "light on his back",
    ),
    Break(
        "he isn't told what's wrong with him",
        "agent/ailments.py",
        "        if not wrong:\n            return {}\n",
        "        return {}\n",
        "gyro-gone",
        "he was told that this is wrong with him",
    ),
    Break(
        "nobody's phone hears of it",
        "agent/ailments.py",
        "        for body in sorted({f.body for f in mute}):\n",
        "        for body in ():\n",
        "phones-hear-of-usb-gone",
        "no phone heard of it",
    ),
    Break(
        "he never dreams",
        "agent/mind.py",
        "            each.create_task(self._now_and_then(self.dream))\n",
        "",
        "a-night",
        "he didn't dream",
    ),
)


def _try(b: Break) -> str:
    """Why it wasn't seen, or ""."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(*LEFT_OUT))
        file = copy / "src/robin" / b.file
        text = file.read_text()
        if (n := text.count(b.old)) != 1:
            return f"OUT OF DATE: that's {n} times in {b.file}"
        file.write_text(text.replace(b.old, b.new))
        where = os.pathsep.join(str(copy / x) for x in ("src", "test"))
        home = Path(folder) / "home"  # no key is there, so nothing can be spent
        home.mkdir()
        p = subprocess.run(
            [sys.executable, str(copy / "test/whole_tries.py"), "--here", b.trial],
            env={**os.environ, "PYTHONPATH": where, "HOME": str(home)},
            capture_output=True,
            text=True,
        )
    if p.returncode == 0:
        return f"NOT SEEN by {b.trial}"
    return "" if b.says in p.stdout else f"{b.trial} said only: {p.stdout}{p.stderr}"


def main() -> int:
    bad = 0
    for b, why in zip(BREAKS, side_by_side(_try, BREAKS), strict=True):
        bad += bool(why)
        print(f"{'FAILED' if why else 'seen  '} {b.what}", flush=True)
        if why:
            print("  " + why.strip().replace("\n", "\n  "), flush=True)
    print(f"{len(BREAKS) - bad} of {len(BREAKS)} were seen.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
