"""A small Linux machine on this Mac, under qemu, that takes commands over SSH.

It builds the card, because the maker's tool runs only on Debian, and it tries a card
out, because it can lose its power as often as we like. Nothing on the network can
reach it: its only door is a port on this Mac.
"""

import contextlib
import hashlib
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from types import TracebackType
from typing import Self

CACHE = Path.home() / ".cache/robin/card"
SHARE = Path("/opt/homebrew/share/qemu/edk2-aarch64-code.fd")

DEBIAN = "https://cloud.debian.org/images/cloud/trixie/20261217-2695/"
DEBIAN_NAME = "debian-13-generic-arm64-20261217-2695.qcow2"
DEBIAN_SHA512 = (
    "659b0c994ed75fc74aeeb1b199b25c584caac2128726546343165e9b5bf5598f"
    "838cd6ed72c0a8114498722b796bb5cb3b39fce2a7c435f7f431b3ba03b10a9d"
)


class Failed(Exception):
    """With what the machine said, for whoever has to find out why."""


def private(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def debian() -> Path:
    """Debian's own image, downloaded once and checked every time that it is."""
    path = private(CACHE) / DEBIAN_NAME
    if not path.exists():
        print("Downloading Debian, 430 MB.", flush=True)
        part = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSLo", part, DEBIAN + DEBIAN_NAME], check=True)
        with part.open("rb") as f:
            if hashlib.file_digest(f, "sha512").hexdigest() != DEBIAN_SHA512:
                raise SystemExit("That isn't the Debian that this was written for.")
        part.rename(path)
    return path


def our_key() -> Path:
    key = private(CACHE) / "ssh_key"
    if not key.exists():
        make = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "robin", "-f", key]
        subprocess.run(make, check=True)
    return key


def layer(on: Path, disk: Path) -> Path:
    """A new disk that starts as a copy of `on`, and only holds what's different."""
    disk.unlink(missing_ok=True)
    make = ["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", on, disk]
    subprocess.run([*make, "30G"], check=True)
    return disk


def seed(folder: Path) -> Path:
    """What Debian's image reads at its first start: who may come in."""
    (folder / "seed").mkdir()
    (folder / "seed/meta-data").write_text("instance-id: robin\n")
    public = our_key().with_suffix(".pub").read_text().strip()
    text = f"#cloud-config\ndisable_root: false\nssh_authorized_keys: ['{public}']\n"
    (folder / "seed/user-data").write_text(text)
    out = folder / "seed.iso"
    make = ["hdiutil", "makehybrid", "-quiet", "-iso", "-joliet"]
    make += ["-default-volume-name", "cidata", "-o", str(out), str(folder / "seed")]
    subprocess.run(make, check=True)
    return out


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


class Machine:
    """Running, from `with` on. Leaving it is pulling the plug."""

    def __init__(
        self,
        drives: list[str],
        extra: list[str] | None = None,
        user: str = "root",
        key: Path | None = None,
        memory: int = 4096,
        processors: int = 4,
        network: str = "",
    ) -> None:
        self.port = free_port()
        self._user, self._key = user, key or our_key()
        self._folder = Path(tempfile.mkdtemp(prefix="robin-machine-"))
        self.console = self._folder / "console.log"
        self._command = [
            *("qemu-system-aarch64", "-M", "virt", "-accel", "hvf", "-cpu", "host"),
            *("-smp", str(processors), "-m", str(memory), "-display", "none"),
            *("-serial", f"file:{self.console}", "-monitor", "none", "-no-reboot"),
            *(
                "-nic",
                f"user,model=virtio,hostfwd=tcp:127.0.0.1:{self.port}-:22{network}",
            ),
            *("-device", "virtio-rng-pci"),
            *(x for d in drives for x in ("-drive", d)),
            *(extra or ["-bios", str(SHARE)]),
        ]
        self._process: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> Self:
        self.on()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.pull_the_plug()
        shutil.rmtree(self._folder, ignore_errors=True)

    def on(self) -> None:
        self._process = subprocess.Popen(self._command, stdin=subprocess.DEVNULL)

    def pull_the_plug(self) -> None:
        if self._process:
            self._process.kill()
            self._process.wait()
            self._process = None

    def wait_off(self, seconds: float = 60) -> None:
        """Until it has switched itself off."""
        assert self._process
        self._process.wait(seconds)

    def is_on(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def said(self) -> str:
        with contextlib.suppress(OSError):
            return self.console.read_text(errors="replace")
        return ""

    def _ssh(self) -> list[str]:
        options = ["StrictHostKeyChecking=no", "UserKnownHostsFile=/dev/null"]
        options += ["LogLevel=ERROR", "BatchMode=yes", "ConnectTimeout=5"]
        options += ["IdentitiesOnly=yes", "ServerAliveInterval=15"]
        return [
            "-F",
            "/dev/null",
            "-i",
            str(self._key),
            *(x for o in options for x in ("-o", o)),
        ]

    def try_(
        self, command: str, seconds: float = 60, send: bytes | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        where = ["-p", str(self.port), f"{self._user}@127.0.0.1", command]
        return subprocess.run(
            ["ssh", *self._ssh(), *where],
            input=send,
            stdin=subprocess.DEVNULL if send is None else None,
            capture_output=True,
            timeout=seconds,
        )

    def run(self, command: str, seconds: float = 60, send: bytes | None = None) -> str:
        done = self.try_(command, seconds, send)
        out = (done.stdout + done.stderr).decode(errors="replace")
        if done.returncode:
            raise Failed(
                f"{command[:200]}\nended with {done.returncode}:\n{out[-4000:]}"
            )
        return done.stdout.decode(errors="replace")

    def wait(self, seconds: float = 120) -> None:
        """Until it takes commands."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not self.is_on():
                break
            with contextlib.suppress(subprocess.TimeoutExpired):
                if self.try_("true", 10).returncode == 0:
                    return
            time.sleep(0.5)
        raise Failed("it doesn't answer. It last said:\n" + self.said()[-3000:])

    def give(self, what: Path, where: str) -> None:
        """A file, or a folder with what's in it. Never what git ignores."""
        skip = ["--exclude=__pycache__", "--exclude=.pixi", "--exclude=.git"]
        # Or macOS adds files of its own
        env = {**os.environ, "COPYFILE_DISABLE": "1"}
        tar = [
            "tar",
            "-C",
            str(what.parent),
            "--no-xattrs",
            *skip,
            "-czf",
            "-",
            what.name,
        ]
        data = subprocess.run(tar, check=True, capture_output=True, env=env).stdout
        self.run(f"mkdir -p {where} && tar -C {where} -xzf - -o", 300, data)

    def fetch(self, what: str, where: Path, seconds: float = 900) -> None:
        source = f"{self._user}@127.0.0.1:{what}"
        copy = ["scp", "-q", *self._ssh(), "-P", str(self.port), source, str(where)]
        subprocess.run(copy, check=True, timeout=seconds)
