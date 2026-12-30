"""How far out is his lidar? He stands still in front of a plain wall, at four
distances, and then with a thin leg in front of it. How to do it, and what the figures
mean: body/README.md, "How far out is his lidar?".

    pixi run lidar-wall FOLDER --side 1800      # the wall is bare 1.8 m to each side

Run it on a laptop beside him, or over SSH from a phone. Every turn is kept in FOLDER,
which is a plan of somebody's home: keep it private. Both of his programs are stopped
meanwhile, and started again at the end. No wheel turns.
"""

import argparse
import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import card
import deploy
from braking import Ask, Run, held, keep

from robin.body.shape import FRONT, LIDAR
from robin.body.wall import Unfit, judge, leg, told, told_leg
from robin.body.wire import Slice

PI = "/opt/robin/.pixi/envs/body/bin/python -m robin.body.wall_look /etc/robin"
HIS = "robin robin-drive"
SECONDS = 30  # 300 turns
AHEAD = round(FRONT - LIDAR[0])  # mm from his lidar's middle to his bumper
WALLS = 500, 1000, 2000, 4000  # mm from his lidar's middle
LEG_AT = 1000
LEGS = {
    "leg-plain": "a thin leg of light wood, 2 to 4 cm wide",
    "leg-dark": "a dark or shiny one, just as thin",
}


def slices(text: str) -> list[Slice]:
    return [
        Slice(x["at"], x["each"], x["start"], x["step"], tuple(x["mm"]))
        for x in map(json.loads, text.splitlines())
    ]


def one(
    run: Run,
    ask: Ask,
    folder: Path,
    name: str,
    words: str,
    said: Callable[[list[Slice]], list[str]],
) -> bool:
    """Until it's done, or whoever is there leaves it out."""
    print(f"\n{words}")
    while True:
        if ask("Enter: go, and step out of his way.  s: leave it out.  ").strip():
            return False
        done = run(f"cd /opt/robin && sudo -u robin {PI} {SECONDS}")
        if done.returncode or not done.stdout.endswith("\n"):
            print(f"Nothing was recorded: {done.stderr.strip() or 'it was cut off'}")
            continue
        try:
            lines = said(slices(done.stdout))
        except Unfit as e:
            print(f"That one doesn't count. {e}")
            continue
        print("\n".join([*lines, f"  {keep(folder, name, done.stdout)}"]))
        return True


def session(run: Run, ask: Ask, folder: Path, side: float) -> int:
    """How many of the six were done."""
    count = 0
    for far in WALLS:
        count += one(
            run,
            ask,
            folder,
            f"wall-{far}",
            f"Put him square to the wall, with his bumper {far - AHEAD} mm from it.",
            lambda s, far=far: told(judge(s, far, side), far),
        )
    for name, what in LEGS.items():
        count += one(
            run,
            ask,
            folder,
            name,
            f"His bumper {LEG_AT - AHEAD} mm from the wall. Right in front of him, 5 cm"
            f" from the wall, stand {what}.",
            lambda s: told_leg(leg(s, LEG_AT, side)),
        )
    return count


def main() -> int:
    p = argparse.ArgumentParser(description="How far out is his lidar?")
    p.add_argument("into", type=Path, help="a private folder, for the recordings")
    p.add_argument("--side", type=float, required=True, help="mm of bare wall each way")
    p.add_argument("--where", help="his name on the network, or his address")
    p.add_argument("--keys", type=Path, default=card.FOLDER)
    a = p.parse_args()
    if a.side < 600:
        p.error("he needs 600 mm of bare wall to each side of him, or more")
    a.into.mkdir(parents=True, exist_ok=True)
    ssh = deploy.keeper(a.keys, a.where or f"{card.read(a.keys).name}.local")

    def run(command: str) -> subprocess.CompletedProcess[str]:
        return held(ssh, command)

    try:
        if run(f"sudo systemctl stop {HIS}").returncode:
            print("He doesn't answer.")
            return 1
        count = session(run, input, a.into, a.side)
        print(f"\n{count} of {len(WALLS) + len(LEGS)} done.")
        return 0 if count else 1
    except subprocess.TimeoutExpired:
        print("He stopped answering. Nothing more was recorded.")
    except KeyboardInterrupt, EOFError:
        print()
    finally:
        deploy.again(ssh, HIS)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
