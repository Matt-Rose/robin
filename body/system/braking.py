"""The stops on the floor, one at a time, each started by somebody beside him. How to do
a session, and why: bench/README.md, "Braking on the floor".

    pixi run braking FOLDER --floor A --battery full             # at 250 mm/s
    pixi run braking FOLDER --floor A --battery full --speed -100
    pixi run braking FOLDER --still                              # level, then nose up

Run it on a laptop that you can carry, or over SSH from a phone, with a hand on his stop
button. Each recording is in FOLDER before the next can start. Meanwhile robin-drive is
stopped, so nothing else can drive him, and it's started again at the end.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import card
import deploy

PI = "/opt/robin/.pixi/envs/body/bin/python -m robin.body.braking /etc/robin"
LONGEST = 60  # s for one

type Run = Callable[[str], subprocess.CompletedProcess[str]]
type Ask = Callable[[str], str]


def held(ssh: list[str], command: str) -> subprocess.CompletedProcess[str]:
    """What the Pi reads from here stays open, and silent, for as long as this end is
    there. When it closes, whatever closed it, he stops."""
    ours, its = os.pipe()
    try:
        return subprocess.run(
            [*ssh, command], stdin=ours, capture_output=True, text=True, timeout=LONGEST
        )
    finally:
        os.close(its)
        os.close(ours)


def keep(folder: Path, name: str, text: str) -> Path:
    n = 1
    while (path := folder / f"{name}-{n:02}.jsonl").exists():
        n += 1
    path.write_text(text)
    return path


def one(run: Run, folder: Path, name: str, what: str, looked: bool) -> bool:
    """`what` is as robin.body.braking wants it."""
    command = f"cd /opt/robin && sudo -u robin {PI} {shlex.quote(what)}"
    done = run(command + " looked" * looked)
    if done.returncode or not done.stdout.endswith("\n"):
        print(f"Nothing was recorded: {done.stderr.strip() or 'it was cut off'}")
        return False
    print(f"  {keep(folder, name, done.stdout)}")
    return True


def stops(run: Run, ask: Ask, folder: Path, plan: dict[str, object]) -> None:
    """Until the person has had enough. Only what they type starts one."""
    towards = "forwards" if int(str(plan["speed"])) > 0 else "in reverse"
    print(f"{abs(int(str(plan['speed'])))} mm/s {towards}. A metre clear? Hand ready?")
    name = f"{plan['floor']}-{plan['speed']}-{plan['battery']}"
    while True:
        said = ask(
            "Enter: he sets off at once.  l: I've looked at him, nothing is wrong, and"
            " he sets off.  q: that's all.  "
        )
        if said.strip() == "q":
            return
        if said.strip() in ("", "l"):
            one(run, folder, name, json.dumps(plan), said.strip() == "l")


def still(run: Run, ask: Ask, folder: Path) -> None:
    for what, where in (
        ("level", "standing level"),
        ("nose-up", "with both front wheels on a book, 3 cm or more thick"),
    ):
        ask(f"Put him {where}, and press Enter.  ")
        while not one(run, folder, what, what, False):
            ask("Enter to try again.  ")


def main() -> int:
    p = argparse.ArgumentParser(description="Records how he brakes on the floor.")
    p.add_argument("into", type=Path, help="this session's folder, for the recordings")
    p.add_argument("--where", help="his name on the network, or his address")
    p.add_argument("--still", action="store_true", help="which way round the gyro is")
    p.add_argument("--floor", help="one capital letter")
    p.add_argument("--battery", choices=["full", "low"])
    p.add_argument("--speed", type=int, default=250, help="mm/s. Below 0: in reverse")
    p.add_argument("--dusty", action="store_true", help="his wheels are")
    p.add_argument("--keys", type=Path, default=card.FOLDER)
    a = p.parse_args()
    if not a.still and not (a.floor and a.battery):
        p.error("say --floor and --battery, or --still")
    a.into.mkdir(parents=True, exist_ok=True)
    ssh = deploy.keeper(a.keys, a.where or f"{card.read(a.keys).name}.local")

    def run(command: str) -> subprocess.CompletedProcess[str]:
        return held(ssh, command)

    try:
        if run("sudo systemctl stop robin-drive").returncode:
            print("He doesn't answer.")
            return 1
        if a.still:
            still(run, input, a.into)
        else:
            plan = {"speed": a.speed, "floor": a.floor, "battery": a.battery}
            stops(run, input, a.into, plan | {"dusty": a.dusty})
    except subprocess.TimeoutExpired:
        print("He stopped answering. Nothing more was recorded.")
    except KeyboardInterrupt, EOFError:
        print()
    finally:
        deploy.again(ssh, "robin-drive")
    return 0


if __name__ == "__main__":
    sys.exit(main())
