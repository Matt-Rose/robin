"""Is every part of him plugged in where we think it is? For the first time that he's
switched on, and after he's been opened. What it asks for: body/README.md, "Is he wired
right?".

    pixi run wired

Run it on a laptop beside him, or over SSH from a phone. Both of his programs are
stopped meanwhile, and started again at the end.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import card
import deploy

PI = "/opt/robin/.pixi/envs/body/bin/python -m robin.body.wired /etc/robin"
HIS = "robin robin-drive"


def check(ssh: list[str]) -> int:
    """0: all is right. The programs start again, whatever happens."""
    try:
        if subprocess.run([*ssh, f"sudo systemctl stop {HIS}"]).returncode:
            print("He doesn't answer.")
            return 1
        # -t: if this end goes away, so does the check, and his wheels stop with it
        command = f"cd /opt/robin && sudo -u robin {PI}"
        return subprocess.run([*ssh, "-t", command]).returncode
    except KeyboardInterrupt:
        return 1
    finally:
        deploy.again(ssh, HIS)


def main() -> int:
    p = argparse.ArgumentParser(description="Is he plugged together rightly?")
    p.add_argument("--where", help="his name on the network, or his address")
    p.add_argument("--keys", type=Path, default=card.FOLDER)
    a = p.parse_args()
    return check(deploy.keeper(a.keys, a.where or f"{card.read(a.keys).name}.local"))


if __name__ == "__main__":
    sys.exit(main())
