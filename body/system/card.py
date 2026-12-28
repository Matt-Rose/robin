"""Makes the card that the Pi starts from.

    pixi run card --prepare     # once: makes the private folder, and asks for the Wi-Fi
    pixi run card --build       # builds a system, and writes no card
    pixi run card disk4         # builds one, writes it to that card, and reads it back
    pixi run card disk4 --last  # writes the last one again

Design: body/README.md, "A fresh card".
"""

import argparse
import getpass
import hashlib
import plistlib
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import write_card
from machine import CACHE, Machine, debian, layer, private, seed

from robin.body.around import is_angle

ROOT = Path(__file__).resolve().parent.parent.parent
FOLDER = Path.home() / ".config/robin/card"
# The last is where his shape is written: shape.py
PROGRAM = [
    *("src/robin", "body/system", "pyproject.toml", "pixi.lock"),
    "safety-controller/core/config.hpp",
]
DEVICES = "/dev"
LINES = ["parked", "sleep"]  # what he says without the Mac. Only if there are any
KEEP = 2  # images. They hold the Wi-Fi password, so only this account may read them
SMALLEST, BIGGEST = 7 * 10**9, 140 * 10**9  # bytes, for a card

RIG = "https://github.com/raspberrypi/rpi-image-gen"
RIG_COMMIT = "465677024ad3396144819fdb81646cce882af14f"  # v2.10.0
PIXI = (
    "https://github.com/prefix-dev/pixi/releases/download/v0.87.0/"
    "pixi-aarch64-unknown-linux-musl.tar.gz"
)
PIXI_SHA256 = "d30d089b12d00802d01cb5c87a5a74b2259feee045b4fef75956249910c08f34"


class Refused(Exception):
    """For the owner to read. Nothing has been written."""


# ---- the private folder ----


@dataclass(frozen=True)
class Private:
    """robin.toml in that folder, which never goes in this repository."""

    name: str  # this body's
    mac: str  # the Mac's name on the network, such as something.local
    port: int
    country: str  # two letters, for the Wi-Fi's rules
    wifi: str
    password: str
    wake_sha256: str
    head: str = "/dev/ttyAMA4"  # UART4. A guess, until there's a Pi
    safety: str = "/dev/robin-safety"  # the safety controller, on USB: 60-robin.rules
    lidar: str = "/dev/ttyAMA2"  # "" for one that has none
    gyro: str = "/dev/ttyAMA3"
    lidar_front: float = 0  # degrees. See around.py, for both
    gyro_left: int = 1
    battery_out: int = 1  # or -1. See start.py


def outside(folder: Path) -> Path:
    if folder.resolve().is_relative_to(ROOT):
        raise Refused(f"{folder} is inside this repository, which is public.")
    return folder


def needed(name: str) -> list[str]:
    return [
        f"{name}.pem",
        f"{name}.key",
        "mac.pem",
        "keeper.pub",
        "ssh_host_ed25519_key",
    ]


def read(folder: Path) -> Private:
    outside(folder)
    try:
        p = Private(**tomllib.loads((folder / "robin.toml").read_text()))
    except (OSError, TypeError, tomllib.TOMLDecodeError) as e:
        raise Refused(f"{folder}/robin.toml: {e}. Try --prepare.") from e
    if not re.fullmatch("[a-z0-9-]+", p.name) or not re.fullmatch(
        "[A-Z]{2}", p.country
    ):
        raise Refused("robin.toml: the name or the country isn't in the right form.")
    if not is_angle(p.lidar_front) or p.gyro_left not in (1, -1):
        raise Refused("robin.toml: lidar_front is in degrees, and gyro_left 1 or -1.")
    if not 8 <= len(p.password) <= 63:
        raise Refused("robin.toml: a Wi-Fi password has 8 to 63 characters.")
    missing = [n for n in needed(p.name) if not (folder / n).is_file()]
    if missing:
        raise Refused(f"{folder} has no {', '.join(missing)}. Try --prepare.")
    wake = folder.parent / "hello_robin.onnx"
    if not wake.is_file() or sha256(wake) != p.wake_sha256:
        raise Refused(f"{wake} isn't there, or isn't the one that robin.toml names.")
    return p


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def certificate(folder: Path, name: str) -> None:
    """Dated from long ago, because the Pi's clock is wrong until it's online."""
    if (folder / f"{name}.pem").exists():
        return
    command = f"{sys.prefix}/bin/openssl req -x509 -newkey ec -noenc -subj /CN={name}"
    command += " -pkeyopt ec_paramgen_curve:prime256v1"
    command += " -not_before 20200101000000Z -not_after 20500101000000Z"
    files = ["-out", f"{folder / name}.pem", "-keyout", f"{folder / name}.key"]
    subprocess.run([*command.split(), *files], check=True, capture_output=True)


def ssh_key(path: Path, comment: str) -> None:
    if not path.exists():
        make = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment]
        subprocess.run([*make, "-f", str(path)], check=True)


def prepare(folder: Path, answers: dict[str, Any]) -> None:
    """Whatever is there already stays as it is."""
    private(outside(folder))
    name = answers["name"]
    for who in ("mac", name):
        certificate(folder, who)
    ssh_key(folder / "keeper", "robin-keeper")
    ssh_key(folder / "ssh_host_ed25519_key", name)
    settings = folder / "robin.toml"
    if not settings.exists():
        settings.touch(0o600)
        lines = [f"{k} = {toml(v)}\n" for k, v in answers.items()]
        settings.write_text("".join(lines))


def toml(value: str | int | float) -> str:
    if isinstance(value, int | float):
        return str(value)
    return (
        '"'
        + re.sub(r'[\\"\x00-\x1f\x7f]', lambda m: f"\\u{ord(m[0]):04x}", value)
        + '"'
    )


def ask(folder: Path) -> dict[str, Any]:
    if (folder / "robin.toml").exists():
        raise Refused(
            f"It's there already. To change the Wi-Fi or its password, edit {folder}"
            "/robin.toml. The next card that you build has the change."
        )
    wake = folder.parent / "hello_robin.onnx"
    if not wake.is_file():
        raise Refused(f"There's no wake word file, {wake}.")
    host = subprocess.run(
        ["scutil", "--get", "LocalHostName"], capture_output=True, text=True
    )
    return {
        "name": "robin-1",
        "mac": f"{host.stdout.strip()}.local",
        "port": 4747,
        "country": input("Country, as two letters: ").strip().upper(),
        "wifi": input("The Wi-Fi's name: "),
        "password": getpass.getpass("Its password (it isn't shown): "),
        "wake_sha256": sha256(wake),
    }


# ---- what goes on the card ----


def staged(folder: Path, p: Private, program: str, out: Path) -> None:
    """Three folders: his own, the Wi-Fi's file, and the Pi's identity for SSH."""
    for sub in ("etc", "wifi", "host"):
        (out / sub).mkdir(parents=True)
    settings = {
        "name": p.name,
        "program": program,
        "mac": p.mac,
        "port": p.port,
        "head": p.head,
        "safety": p.safety,
        "battery_out": p.battery_out,
        "lidar": p.lidar,
        "gyro": p.gyro,
        "lidar_front": p.lidar_front,
        "gyro_left": p.gyro_left,
    }
    text = "".join(f"{k} = {toml(v)}\n" for k, v in settings.items())
    (out / "etc/robin.toml").write_text(text)
    for name in (f"{p.name}.pem", f"{p.name}.key", "mac.pem"):
        (out / "etc" / name).write_bytes((folder / name).read_bytes())
    wake = folder.parent / "hello_robin.onnx"
    (out / "etc/hello_robin.onnx").write_bytes(wake.read_bytes())
    for line in (f"{step}.wav" for step in LINES):
        if (folder / line).is_file():
            (out / "etc" / line).write_bytes((folder / line).read_bytes())
    # iwd's own way of naming a network that may have any character in its name.
    profile = out / "wifi" / f"={p.wifi.encode().hex()}.psk"
    profile.write_text(f"[Security]\nPassphrase={iwd(p.password)}\n")
    for end in ("", ".pub"):
        name = f"ssh_host_ed25519_key{end}"
        (out / "host" / name).write_bytes((folder / name).read_bytes())
    (out / "keeper.pub").write_bytes((folder / "keeper.pub").read_bytes())


def iwd(text: str) -> str:
    """As iwd's settings files want it: a space at the start would be lost."""
    text = text.replace("\\", "\\\\")
    return "\\s" + text[1:] if text.startswith(" ") else text


def version() -> str:
    def git(*a: str) -> str:
        done = subprocess.run(["git", "-C", ROOT, *a], check=True, capture_output=True)
        return done.stdout.decode().strip()

    if git("status", "--porcelain", "--", *PROGRAM):
        raise Refused("The program has changes that aren't committed.")
    return git("rev-parse", "--short", "HEAD")


def source() -> bytes:
    archive = ["git", "-C", str(ROOT), "archive", "--format=tar", "HEAD", *PROGRAM]
    return subprocess.run(archive, check=True, capture_output=True).stdout


# ---- building ----


def images(folder: Path) -> Path:
    """Those made with other secrets are kept apart, or --last could write one."""
    kept = CACHE if folder.resolve() == FOLDER.resolve() else folder.parent
    return private(kept / "images")


def builder() -> Path:
    """A Debian with the maker's tool in it. Made once, and never holds a secret."""
    mark = hashlib.sha256((RIG_COMMIT + PIXI + debian().name).encode()).hexdigest()[:12]
    disk = CACHE / f"builder-{mark}.qcow2"
    if disk.exists():
        return disk
    print("Making the machine that builds cards. Once only, some minutes.", flush=True)
    part = layer(debian(), disk.with_suffix(".part"))
    with tempfile.TemporaryDirectory() as scratch:
        iso = seed(Path(scratch))
        drives = [f"if=virtio,file={part}"]
        drives += [f"if=virtio,format=raw,readonly=on,file={iso}"]
        with Machine(drives, memory=6144, processors=6) as m:
            m.wait()
            m.run("cloud-init status --wait || true", 200)
            m.run("useradd -m -s /bin/bash builder && loginctl enable-linger builder")
            m.run(f"curl -fsSLo /root/pixi.tgz {PIXI}", 600)
            m.run(f"echo '{PIXI_SHA256}  /root/pixi.tgz' | sha256sum -c")
            m.run("tar -C /usr/local/bin -xzf /root/pixi.tgz")
            m.run("apt-get update -q && apt-get install -qy git", 300)
            # By its commit, which is a checksum of everything in it.
            m.run(
                "git init -q ~builder/rig && cd ~builder/rig"
                f" && git fetch -q --depth 1 {RIG} {RIG_COMMIT}"
                " && git checkout -q FETCH_HEAD",
                300,
            )
            m.run("chown -R builder: ~builder")
            quiet = "DEBIAN_FRONTEND=noninteractive"
            m.run(
                f"cd ~builder/rig && {quiet} ./install_deps.sh"
                " > /root/deps.log 2>&1 || { tail -40 /root/deps.log; exit 1; }",
                1800,
            )
            m.run("cloud-init clean; sync")
            m.try_("poweroff")
            m.wait_off()
    part.rename(disk)
    return disk


def install(m: Machine, tar: str) -> None:
    """His program with everything it needs, as it's laid out in /opt/robin."""
    print("Installing his program.", flush=True)
    m.run("mkdir -p /opt/robin && tar -C /opt/robin -xf -", 60, source())
    how = "--zstd" if tar.endswith(".zst") else ""
    m.run(
        "cd /opt/robin && (cd src/robin/body && rm mac.py versions.py faults.py"
        " battery_log.py by_hand.py)"
        " && find body/system -mindepth 1 -maxdepth 1 ! -name updater.py"
        " ! -name check-card -exec rm -r {} +"
        " && pixi install --frozen -e body 2>&1"
        " && { .pixi/envs/body/bin/python -m compileall -q"
        " src .pixi/envs/body/lib"
        f" || true; }} && tar -C /opt {how} -cf {tar} robin",
        1200,
    )


def program(to: Path) -> None:
    """Only that, for body-deploy."""
    disk = builder()
    with tempfile.TemporaryDirectory(dir=private(CACHE)) as s:
        copy = layer(disk, Path(s) / "disk.qcow2")
        with Machine([f"if=virtio,file={copy}"], memory=6144, processors=6) as m:
            m.wait()
            install(m, "/root/program.tar.zst")
            m.fetch("/root/program.tar.zst", to)


def build(folder: Path, emulated: bool = False) -> Path:
    """Returns the image. Beside it are the list of its packages, and, for the
    emulator, the kernel and its starting image."""
    p, program = read(folder), version()
    made = datetime.now(UTC).strftime("%Y-%m-%d %H%M%S")
    name = f"{'emulated' if emulated else 'robin'}-{made.replace(' ', '-')}-{program}"
    disk = builder()
    with tempfile.TemporaryDirectory(dir=private(CACHE)) as s:
        scratch = Path(s)
        # This copy holds the secrets, and is deleted with the folder.
        copy = layer(disk, scratch / "disk.qcow2")
        stage = scratch / "private"
        staged(folder, p, f"{made[:10]} {program}", stage)
        drives = [f"if=virtio,file={copy}"]
        with Machine(drives, memory=6144, processors=6) as m:
            m.wait()
            install(m, "/home/builder/program.tar")
            m.give(stage, "/home/builder")
            m.give(ROOT / "body/system/image", "/home/builder")
            m.run("chown -R builder: ~builder")
            print("Building the system. Some minutes.", flush=True)
            h = "/home/builder"
            values = {
                "robin_program": f"{h}/program.tar",
                "robin_private": f"{h}/private/etc",
                "device_hostname": p.name,
                "ieee80211_regdom": p.country,
                "iwd_profile": f"{h}/private/wifi/={p.wifi.encode().hex()}.psk",
                "ssh_pubkey_user1": f"{h}/private/keeper.pub",
                "ssh_host_keydir": f"{h}/private/host",
            }
            config = "robin-emulated" if emulated else "robin"
            path = "PATH=$PATH:/usr/sbin:/sbin"
            command = (
                f"./rpi-image-gen build -S {h}/image -c {h}/image/config/{config}.yaml"
            )
            command += " --" + "".join(f" IGconf_{k}={v}" for k, v in values.items())
            m.run(
                f"su - builder -c 'cd rig && {path} {command} > ~/build.log 2>&1'"
                " || { grep -v IGconf_ ~builder/build.log | tail -40 | cut -c1-300;"
                " exit 1; }",
                3600,
            )
            where = m.run("ls -d ~builder/rig/work/image-*").strip()
            image = images(folder) / f"{name}.img"
            inspect(m, f"{where}/robin.img", image)
            part = image.with_suffix(".part")
            m.run(f"zstd -q -3 -T0 {where}/robin.img -o /root/robin.img.zst", 600)
            m.fetch("/root/robin.img.zst", part)
            unpack = ["zstd", "-dqf", "--sparse", "--rm", str(part), "-o", str(image)]
            subprocess.run(unpack, check=True)
            image.chmod(0o600)
    tidy(images(folder))
    return image


def inspect(m: Machine, there: str, image: Path) -> None:
    """Look at what was built, and keep a few things beside it."""
    m.run(f"losetup -Pf {there} && mkdir /mnt/card /mnt/boot")
    m.run("d=$(losetup -nO NAME) && mount ${d}p2 /mnt/card && mount ${d}p1 /mnt/boot")
    check = "/mnt/card/opt/robin/body/system/check-card"
    m.run(f"sh {check} /mnt/card /mnt/boot")
    packages = m.run("chroot /mnt/card dpkg-query -W")
    image.with_suffix(".packages").write_text(packages)
    image.with_suffix(".cmdline").write_text(m.run("cat /mnt/boot/cmdline.txt"))
    for kernel in m.run("ls /mnt/card/lib/modules").split():
        if kernel.endswith("arm64"):  # Debian's, for the emulator
            m.fetch(f"/mnt/card/boot/vmlinuz-{kernel}", image.with_suffix(".kernel"))
            m.fetch(f"/mnt/card/boot/initrd.img-{kernel}", image.with_suffix(".initrd"))
    m.run("umount /mnt/card /mnt/boot && losetup -D")


def tidy(kept: Path) -> None:
    for kind in ("robin", "emulated"):
        for old in sorted(kept.glob(f"{kind}-*.img"))[:-KEEP]:
            for f in kept.glob(f"{old.stem}.*"):
                f.unlink()


def last(folder: Path) -> Path:
    found = sorted(images(folder).glob("robin-*.img"))
    if not found:
        raise Refused("Nothing has been built yet.")
    return found[-1]


# ---- the card itself ----


def why_not(info: dict[str, Any]) -> str:
    """Why this disk isn't one to write to, from what `diskutil` says. "": it is."""
    size = info.get("Size", 0)
    if not info.get("WholeDisk"):
        return "it's part of a disk, not a whole one"
    if not info.get("RemovableMedia"):
        return "it isn't removable"
    if info.get("SystemImage") or info.get("MountPoint") == "/":
        return "this Mac runs from it"
    if not SMALLEST <= size <= BIGGEST:
        return f"it's {size / 1e9:.0f} GB, which isn't the size of a card"
    return ""


def about(disk: str) -> dict[str, Any]:
    if not re.fullmatch(r"disk\d+", disk):
        raise Refused(f"{disk}? Give it as in `diskutil list`, such as disk4.")
    done = subprocess.run(["diskutil", "info", "-plist", disk], capture_output=True)
    if done.returncode:
        raise Refused(f"There's no {disk}.")
    return plistlib.loads(done.stdout)


def write(image: Path, disk: str) -> None:
    info = about(disk)
    if why := why_not(info):
        raise Refused(f"Not {disk}: {why}.")
    subprocess.run(["diskutil", "list", disk], check=True)
    print(f"Everything on it will be erased, and replaced by {image.name}.")
    if input(f"To go ahead, type {disk}: ").strip() != disk:
        raise Refused("Nothing was written.")
    if about(disk) != info:
        raise Refused("That disk has changed since you were asked.")
    subprocess.run(["diskutil", "unmountDisk", disk], check=True)
    print("macOS asks for your password. It may take 10 minutes.", flush=True)
    program = [sys.executable, "-I", str(Path(write_card.__file__))]
    done = subprocess.run(["sudo", *program, str(image), f"{DEVICES}/r{disk}"])
    if done.returncode == write_card.DIFFERENT:
        raise Refused("The card doesn't hold what was written. Try another card.")
    if done.returncode:
        raise Refused("It couldn't be written. The card is no use as it is.")
    subprocess.run(["diskutil", "eject", disk], check=True)
    print("Done. It holds what was written, and can come out.")


def main() -> int:
    p = argparse.ArgumentParser(description="Makes the card that the Pi starts from.")
    p.add_argument("disk", nargs="?", help="the card, as in `diskutil list`: disk4")
    p.add_argument("--prepare", action="store_true", help="make the private folder")
    p.add_argument("--build", action="store_true", help="build, but write no card")
    p.add_argument("--last", action="store_true", help="write the last one again")
    p.add_argument("--folder", type=Path, default=FOLDER, help="the private folder")
    a = p.parse_args()
    if sum(map(bool, (a.prepare, a.build, a.disk))) != 1 or a.last and not a.disk:
        p.error("give a disk, --build or --prepare")
    try:
        if a.prepare:
            prepare(a.folder, ask(a.folder))
            print(f"Ready, in {a.folder}. Keep a copy of it somewhere safe.")
        elif a.build:
            print(build(a.folder))
        else:
            disk = a.disk.removeprefix("/dev/")
            if why := why_not(about(disk)):  # before the long wait, and again after
                raise Refused(f"Not {disk}: {why}.")
            write(last(a.folder) if a.last else build(a.folder), disk)
    except Refused as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
