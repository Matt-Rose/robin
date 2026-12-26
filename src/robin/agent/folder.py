"""Can this folder be used as the private one? If not, which file and field is wrong.

pixi run agent-folder PATH

It checks the examples in it too, which he's judged by. It never shows what's in a file,
so its answer can be passed on.
"""

import argparse
import sys
from pathlib import Path

from robin.agent.judge.examples import load_examples
from robin.agent.passes import fixed_rules
from robin.agent.private import LAYOUT, Refused, load
from robin.agent.prompts import load_prompts


def main() -> None:
    p = argparse.ArgumentParser(description="Checks a private folder.")
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder.expanduser()
    try:
        settings = load(folder).settings
    except Refused as e:
        for problem in e.problems:
            print(problem)
        n = len(e.problems)
        sys.exit(f"It can't be used: {n} problem{'s' * (n > 1)}.")
    print(f"It can be used. Its layout is version {LAYOUT}.")
    rules = fixed_rules(load_prompts())
    examples, problems = load_examples(
        folder / "examples", rules, settings, private=True
    )
    print(f"{len(examples)} examples can be read.")
    if problems:
        for problem in problems:
            print(problem)
        sys.exit("He can't be judged by the rest of them.")


if __name__ == "__main__":
    main()
