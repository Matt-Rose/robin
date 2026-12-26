"""Can this folder be used as the private one? If not, which file and field is wrong.

pixi run agent-folder PATH

It never shows what's in a file, so its answer can be passed on.
"""

import argparse
import sys
from pathlib import Path

from robin.agent.private import LAYOUT, Refused, load


def main() -> None:
    p = argparse.ArgumentParser(description="Checks a private folder.")
    p.add_argument("folder", type=Path)
    try:
        load(p.parse_args().folder.expanduser())
    except Refused as e:
        for problem in e.problems:
            print(problem)
        n = len(e.problems)
        sys.exit(f"It can't be used: {n} problem{'s' * (n > 1)}.")
    print(f"It can be used. Its layout is version {LAYOUT}.")


if __name__ == "__main__":
    main()
