"""Sends a new version of Robin's program to him, without a new card.

    pixi run body-deploy                 # to the body in ~/.config/robin/card
    pixi run body-deploy robin-1.local   # by its name on the network, or its address

He installs it as soon as he's asleep, with the updating light on, and restarts. What's
in body/system/image doesn't go along: a change there needs a fresh card.
"""

import argparse
import hashlib
import shlex
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import card

THERE = "/run/robin-update"


def keeper(folder: Path, where: str, port: int = 22) -> list[str]:
    """Only a Pi with the identity that the card was given is spoken to."""
    known = folder / "ssh_host_ed25519_key.pub"
    kind, key, *_ = known.read_text().split()
    hosts = folder / "known_hosts"
    hosts.write_text(f"{card.read(folder).name} {kind} {key}\n")
    options = [f"HostKeyAlias={card.read(folder).name}", "StrictHostKeyChecking=yes"]
    options += [f"UserKnownHostsFile={hosts}", "IdentitiesOnly=yes", "BatchMode=yes"]
    # Wi-Fi goes without a word. His end does the same: sshd_config.d/robin.conf
    options += ["ServerAliveInterval=5", "ServerAliveCountMax=3"]
    ssh = ["ssh", "-F", "/dev/null", "-i", str(folder / "keeper"), "-p", str(port)]
    return [*ssh, *(x for o in options for x in ("-o", o)), f"keeper@{where}"]


def again(ssh: list[str], services: str) -> None:
    """Starts what was stopped for a person's sake, or tells them that it's stopped."""
    for _ in range(3):
        try:
            command = [*ssh, f"sudo systemctl start {services}"]
            if not subprocess.run(command, timeout=30).returncode:
                return
        except subprocess.TimeoutExpired:
            pass
    print(f"He can't be reached, and this may still be stopped: {services}.")
    print("Switch him off and on, and it starts.")


def send(ssh: list[str], tar: Path, version: str) -> None:
    """All of it, or nothing, even if the connection breaks: the version goes last, and
    he looks for that. One that he hasn't installed yet stays whole until then."""
    with tar.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    there = f"""set -e
cd {THERE}
cat > part
echo {shlex.quote(sha + "  part")} | sha256sum -c --quiet
mv part program.{sha}
echo {shlex.quote(sha + " " + version)} > version.part
mv version.part program.version"""
    with tar.open("rb") as f:
        run = [*ssh, f"sudo sh -c {shlex.quote(there)}"]
        subprocess.run(run, check=True, stdin=f)


def main() -> int:
    p = argparse.ArgumentParser(description="Sends Robin a new version of his program.")
    p.add_argument("where", nargs="?", help="his name on the network, or his address")
    p.add_argument(
        "--folder", type=Path, default=card.FOLDER, help="the private folder"
    )
    p.add_argument("--port", type=int, default=22)
    a = p.parse_args()
    try:
        name, commit = card.read(a.folder).name, card.version()
        ssh = keeper(a.folder, a.where or f"{name}.local", a.port)
        if subprocess.run([*ssh, "true"]).returncode:
            raise card.Refused(f"{name} doesn't answer.")
        version = f"{datetime.now(UTC):%Y-%m-%d} {commit}"
        with tempfile.TemporaryDirectory() as scratch:
            tar = Path(scratch) / "program.tar.zst"
            card.program(tar)
            send(ssh, tar, version)
    except card.Refused as e:
        print(e)
        return 1
    print(f"{name} has {version}. He installs it once he's asleep, and restarts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
