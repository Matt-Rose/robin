"""Installs updates on the Pi: the system's own packages, and new versions of Robin's
program. It's the only thing that ever unlocks the card, and it runs as the system's
administrator, apart from Robin's own program and with more power than that has.

It says what it found in state.json. Robin's program answers in update.json: which
versions to leave out, and when it may begin, which is only while the head says that
the updating light shows. Design: body/README.md, "Updates".

What could spoil the card is kept short. Everything is fetched first, into memory. The
files that the Pi starts from are made in a copy and swapped in last, once checked. An
update that's cut off is finished after the next start, from what was put on the card.
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

FIRST = float(os.environ.get("ROBIN_UPDATE_FIRST", 120))  # s after the start
EVERY = float(
    os.environ.get("ROBIN_UPDATE_EVERY", 86400)
)  # s from one look to the next
RETRY = min(60.0, EVERY)  # s until the next, when it couldn't look
FRESH = 2.0  # s for which "begin" counts
LONGEST = 1200.0  # s for all of it. The head's light lasts for 30 minutes
TRIES = 3  # at finishing one

RUN = Path("/run/robin-update")
ANSWER = Path("/run/robin/update.json")
CLOCK_SET = Path("/run/systemd/timesync/synchronized")
CARD = Path("/media/root-ro")
BOOT = Path("/boot/firmware")
KEPT = CARD / "var/lib/robin-update"  # on the card, and so only written while unlocked
PINS = Path("/etc/apt/preferences.d/robin-held")
DEBS = Path("/var/cache/apt/archives")
OLD = (
    CARD / "opt/robin.new"
)  # after the swap, the old program. It runs until the restart,
# so the next update removes it
PROGRAM = RUN / "program.tar.zst"  # body-deploy puts it there, after its version
VERSION = RUN / "program.version"
# Read now, because this program may itself be replaced while it runs.
CHECK = Path(__file__).with_name("check-card").read_text()

type Packages = list[tuple[str, str, str]]  # name, old, new

UPGRADE = "upgrade --with-new-pkgs -y -o Dpkg::Options::=--force-confold".split()


class NotYet(Exception):
    """It couldn't look, and will try again."""


class Failed(Exception):
    """It couldn't be installed. The card may be the worse for it."""


# ---- what others say, checked before it's believed ----


def planned(said: str) -> Packages:
    """From `apt-get -s`: what it would install."""
    line = r"^Inst (\S+) (?:\[(\S+)\] )?\((\S+) "
    return [(n, old, new) for n, old, new in re.findall(line, said, re.M)]


def answered(text: str, now: float) -> tuple[list[tuple[str, str]] | None, str]:
    """From Robin's program, which has less power than this one: the versions to leave
    out, or None if the Mac hasn't said, and the id of what may begin."""
    try:
        x = json.loads(text)
        fresh = 0 <= now - float(x["at"]) < FRESH
        held = x["held"]
        if held is not None:
            held = [(str(h["name"]), str(h["version"])) for h in held]
        go = str(x["go"])
    except ValueError, TypeError, KeyError:
        return None, ""
    if not fresh:
        return None, ""
    for name, version in held or []:
        # These end up in one of apt's own files.
        if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", name):
            return None, ""
        if not re.fullmatch(r"[A-Za-z0-9.+:~ -]+", version):
            return None, ""
    return held, go


def pins(held: list[tuple[str, str]]) -> str:
    """Exactly those versions are never installed. Any later one is."""
    one = "Package: {}\nPin: version {}\nPin-Priority: -1\n"
    return "\n".join(one.format(n, v) for n, v in held)


def name_of(packages: Packages) -> str:
    return hashlib.sha256(json.dumps(sorted(packages)).encode()).hexdigest()[:12]


# ---- the machine ----


def run(*command: str | Path, seconds: float = 300) -> str:
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C.UTF-8"}
    done = subprocess.run(
        [str(c) for c in command],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        timeout=seconds,
    )
    out = done.stdout.decode(errors="replace")
    if done.returncode:
        print(out, flush=True)
        raise subprocess.CalledProcessError(done.returncode, command[0], out)
    return out


def why(e: Exception) -> str:
    """The last thing that a program said is usually the reason."""
    said = str(getattr(e, "output", "") or e).strip().splitlines()
    return f"{type(e).__name__}: {said[-1][:200] if said else ''}"


def save(path: Path, text: str) -> None:
    """Whole, or not at all, whenever the power goes."""
    part = path.with_name(path.name + ".part")
    with part.open("w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    part.replace(path)
    folder = os.open(path.parent, os.O_RDONLY)
    os.fsync(folder)
    os.close(folder)


def load(path: Path) -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        return json.loads(path.read_text())
    return {}


class Card:
    """Unlocked from `with` until its end. Inside, `chroot` runs things as if the card
    were the whole system, with a copy of what the Pi starts from."""

    def __init__(self) -> None:
        self.boot = RUN / "boot"
        part = run("findmnt", "-no", "SOURCE", CARD).strip()
        disk = "/dev/" + run("lsblk", "-dno", "PKNAME", part).strip()
        self._devices = [disk, *run("lsblk", "-nrpo", "NAME", disk).split()[1:]]
        self._mounted: list[Path] = []
        self._end = 0.0

    @property
    def left(self) -> float:
        return max(1.0, self._end - time.monotonic())

    def __enter__(self) -> Card:
        self._end = time.monotonic() + LONGEST
        for d in self._devices:
            run("blockdev", "--setrw", d)
        run("mount", "-o", "remount,rw", CARD)
        shutil.rmtree(self.boot, ignore_errors=True)
        shutil.copytree(BOOT, self.boot)
        for kind in ("proc", "sys"):
            self._mount(CARD / kind, "-t", {"sys": "sysfs"}.get(kind, kind), kind)
        self._mount(CARD / "dev", "--rbind", "/dev")
        run("mount", "--make-rslave", CARD / "dev")
        self._mount(CARD / "boot/firmware", "--bind", self.boot)
        for shared in ("/etc/apt/preferences.d", "/var/lib/apt/lists", str(DEBS)):
            self._mount(CARD / shared[1:], "--bind", shared)
        return self

    def _mount(self, where: Path, *what: str | Path) -> None:
        run("mount", *what, where)
        self._mounted.append(where)

    def __exit__(self, *_: object) -> None:
        for where in reversed(self._mounted):
            with contextlib.suppress(subprocess.CalledProcessError):
                run("umount", "-R", where)
        os.sync()
        for where in (BOOT, CARD):
            # Refused while a program runs from a file that was replaced, as many do by
            # now. The restart is next, and the starting image mends what's left open.
            with contextlib.suppress(subprocess.CalledProcessError):
                run("mount", "-o", "remount,ro", where)
        for d in self._devices:
            run("blockdev", "--setro", d)

    def chroot(self, *command: str) -> str:
        return run("chroot", CARD, *command, seconds=self.left)

    def check(self) -> None:
        run("sh", "-c", CHECK, "check-card", CARD, self.boot, seconds=self.left)

    def swap_boot(self) -> None:
        """What the Pi starts from, from the copy to the card. The old files stay until
        each new one is whole."""
        new = {p.relative_to(self.boot) for p in self.boot.rglob("*") if p.is_file()}
        old = {p.relative_to(BOOT) for p in BOOT.rglob("*") if p.is_file()}
        changed = [
            p
            for p in new
            if p not in old or (self.boot / p).read_bytes() != (BOOT / p).read_bytes()
        ]
        if not changed and not old - new:
            return
        run("mount", "-o", "remount,rw", BOOT)
        for p in changed:
            (BOOT / p).parent.mkdir(parents=True, exist_ok=True)
            with (BOOT / f"{p}.new").open("wb") as f:
                f.write((self.boot / p).read_bytes())
                f.flush()
                os.fsync(f.fileno())
        os.sync()
        for p in changed:
            (BOOT / f"{p}.new").replace(BOOT / p)
        os.sync()
        for p in old - new:
            (BOOT / p).unlink()
        os.sync()


# ---- the work ----


class Updater:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        where = run("findmnt", "-no", "SOURCE", CARD).strip()
        self._card = run("lsblk", "-dno", "PARTUUID", where).strip()
        self._last = str(load(KEPT / "last.json").get("id", ""))

    def say(self, stage: str, packages: Packages, why: str = "", id: str = "") -> str:
        id = id or (name_of(packages) if packages else "")
        x = {"stage": stage, "id": id, "packages": packages, "why": why}
        x |= {"last": self._last, "card": self._card}
        save(RUN / "state.json", json.dumps(x))
        print(stage, id, why, *(f"{n} {new}" for n, _, new in packages), flush=True)
        return id

    def answer(self) -> tuple[list[tuple[str, str]] | None, str]:
        try:
            f = os.open(ANSWER, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            return None, ""
        with os.fdopen(f, "rb") as file:
            text = file.read(1 << 20).decode(errors="replace")
        return answered(text, self._clock())

    def forever(self) -> None:
        begun = load(KEPT / "begun.json")
        if begun:
            packages = [(str(n), str(a), str(b)) for n, a, b in begun["packages"]]
            if begun["tries"] >= TRIES:
                self.say("trouble", packages, "needs a fresh card", begun["id"])
                return
            id = self.say("ready", packages, id="repair-" + begun["id"])
            while self.answer()[1] != id:
                time.sleep(0.2)
            self.finish(begun, packages)
        if failed := load(KEPT / "failed.json"):
            packages = [(str(n), str(a), str(b)) for n, a, b in failed["packages"]]
            self.say("trouble", packages, str(failed["why"]), str(failed["id"]))
        else:
            self.say("waiting", [])
        self._sleep(FIRST)
        while True:
            self._sleep(self.once())

    def _sleep(self, seconds: float) -> None:
        end = self._clock() + seconds
        while self._clock() < end and not VERSION.exists():
            time.sleep(0.5)

    def once(self) -> float:
        """Look, and install what's found when that's allowed. How long to the next."""
        packages: Packages = []
        held: list[tuple[str, str]] | None = None
        reason = ""
        try:
            held = self.answer()[0]
            packages = self.look(held)
        except NotYet as e:
            reason = str(e)
        if new := self._program():
            packages = [*packages, new]
        if not packages:
            self.say("waiting" if reason else "fine", [], reason)
            return RETRY if reason else EVERY
        id = self.say("ready", packages, reason)
        end = self._clock() + EVERY
        while self._clock() < end:
            now_held, go = self.answer()
            if go == id:
                self.install(id, packages)
            if now_held is not None and held is not None and now_held != held:
                break  # it may be one of these
            if VERSION.exists() and (new := self._program()) and new not in packages:
                break
            time.sleep(0.2)
        return 0

    def _program(self) -> tuple[str, str, str] | None:
        if not VERSION.exists():
            return None
        return "robin", program_in(Path("/etc/robin")), VERSION.read_text().strip()

    def look(self, held: list[tuple[str, str]] | None) -> Packages:
        """What the system would install by itself, fetched and ready."""
        if held is None:
            raise NotYet("the Mac hasn't said which versions to leave out")
        if not CLOCK_SET.exists():
            raise NotYet("the clock hasn't been set")
        PINS.write_text(pins(held))
        try:
            run("apt-get", "update", "-o", "APT::Update::Error-Mode=any")
            found = planned(run("apt-get", "-s", *UPGRADE))
            if found:
                run("apt-get", "clean")
                run("apt-get", "-d", *UPGRADE, seconds=1800)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            raise NotYet(f"couldn't fetch updates. {why(e)}") from e
        return found

    # ---- from here on, the card is written to ----

    def install(self, id: str, packages: Packages) -> None:
        self.say("applying", packages, id=id)
        begun = {"id": id, "packages": packages, "tries": 0}
        with self._trying(id, packages) as card:
            shutil.rmtree(KEPT, ignore_errors=True)
            shutil.rmtree(OLD, ignore_errors=True)
            KEPT.mkdir(parents=True)
            system = [p for p in packages if p[0] != "robin"]
            if system:
                # So that it can be finished without a network, if it's cut off.
                shutil.copytree(
                    DEBS, KEPT / "debs", ignore=shutil.ignore_patterns("partial")
                )
            os.sync()
            save(KEPT / "begun.json", json.dumps(begun))
            if system:
                same = planned(card.chroot("apt-get", "-s", *UPGRADE))
                if sorted(same) != sorted(system):
                    raise Failed("the card would get something else than was agreed")
                card.chroot("apt-get", "--no-download", *UPGRADE)
                self._old_kernels(card)
            if len(system) < len(packages):
                self._new_program(card)
            self._done(card, id)

    def finish(self, begun: dict[str, Any], packages: Packages) -> None:
        """One that was cut off."""
        id = begun["id"]
        self.say("applying", packages, id=f"repair-{id}")
        with self._trying(id, packages) as card:
            begun["tries"] += 1
            save(KEPT / "begun.json", json.dumps(begun))
            debs = [f"/{p.relative_to(CARD)}" for p in (KEPT / "debs").glob("*.deb")]
            # It may fail over what isn't unpacked yet. What counts is the check.
            for command in (
                ["dpkg", "--force-confold", "--configure", "-a"],
                ["dpkg", "--force-confold", "-i", *debs] if debs else ["true"],
                ["dpkg", "--force-confold", "--configure", "-a"],
            ):
                with contextlib.suppress(subprocess.CalledProcessError):
                    card.chroot(*command)
            self._boot_again(card)
            wrong = [n for n, _, new in packages if self._version(card, n) != new]
            if wrong:
                card.check()
                raise Failed(f"it was cut off before {', '.join(wrong)}")
            self._done(card, id)

    @contextlib.contextmanager
    def _trying(self, id: str, packages: Packages):  # noqa: ANN202
        """Whatever goes wrong, the card is locked again, and the Mac is told."""
        try:
            with Card() as card:
                try:
                    yield card
                except (Failed, subprocess.SubprocessError, OSError) as e:
                    self._save_what_we_can(card, id, packages, e)
        except Failed as e:
            self.say("trouble", packages, str(e), id)
            while True:  # don't restart: that may be the last thing it ever does
                time.sleep(3600)
        self.restart()

    def _save_what_we_can(
        self, card: Card, id: str, packages: Packages, e: Exception
    ) -> None:
        print(f"it failed: {why(e)}", flush=True)
        with contextlib.suppress(subprocess.SubprocessError):
            card.chroot("dpkg", "--force-confold", "--configure", "-a")
        try:
            card.check()
            card.swap_boot()
        except (subprocess.SubprocessError, OSError) as worse:
            raise Failed(f"needs a fresh card. {why(worse)}") from e
        x = {"id": id, "packages": packages, "why": why(e)}
        save(KEPT / "failed.json", json.dumps(x))
        self._clear()

    def _done(self, card: Card, id: str) -> None:
        try:
            card.check()
        except subprocess.CalledProcessError:
            print("not right yet: making the starting images again", flush=True)
            self._boot_again(card)
            card.check()
        card.swap_boot()
        save(KEPT / "last.json", json.dumps({"id": id}))
        self._clear()

    def _clear(self) -> None:
        (KEPT / "begun.json").unlink(missing_ok=True)
        shutil.rmtree(KEPT / "debs", ignore_errors=True)
        os.sync()

    def _boot_again(self, card: Card) -> None:
        card.chroot("update-initramfs", "-u", "-k", "all")
        # That copies the starting images to where the Pi looks. This, the kernels.
        hook = "/etc/kernel/postinst.d/z50-raspi-firmware"
        each = f"for k in /boot/vmlinuz-*; do {hook} ${{k#*vmlinuz-}} $k; done"
        card.chroot("env", "DEB_MAINT_PARAMS=configure", "sh", "-ec", each)

    def _version(self, card: Card, name: str) -> str:
        if name == "robin":
            return program_in(CARD / "etc/robin")
        with contextlib.suppress(subprocess.CalledProcessError):
            show = "${db:Status-Status} ${Version}"
            said = card.chroot("dpkg-query", "-W", "-f", show, name).split()
            return said[1] if said[0] == "installed" else ""
        return ""

    def _old_kernels(self, card: Card) -> None:
        """Only those. Left to itself, the system would also remove things that the
        maker's tool put there."""
        said = card.chroot("apt-get", "-s", "autoremove")
        if old := re.findall(r"^Remv (linux-image-\d\S*)", said, re.M):
            card.chroot("apt-get", "-y", "purge", *old)

    def _new_program(self, card: Card) -> None:
        new, now = OLD, CARD / "opt/robin"
        new.mkdir()
        run("tar", "-C", new, "--strip-components=1", "-xf", PROGRAM, seconds=card.left)
        python = "/opt/robin.new/.pixi/envs/body/bin/python"
        card.chroot("env", "PYTHONPATH=/opt/robin.new/src", python, "-c", TRY)
        os.sync()
        run("mv", "--exchange", "-T", new, now)
        settings = CARD / "etc/robin/robin.toml"
        version = json.dumps(VERSION.read_text().strip())
        text = re.sub(
            r"(?m)^program = .*$", f"program = {version}", settings.read_text()
        )
        owner = settings.stat()
        save(settings, text)
        os.chown(settings, owner.st_uid, owner.st_gid)
        settings.chmod(owner.st_mode & 0o777)

    def restart(self) -> None:
        print("restarting", flush=True)
        run("systemctl", "reboot")
        while True:
            time.sleep(60)


# A new program must be able to start, and to install the one after it.
TRY = """
import runpy, robin.body.start, sounddevice, usb.core
runpy.run_path("/opt/robin.new/body/system/updater.py", run_name="tried")
"""


def program_in(folder: Path) -> str:
    text = (folder / "robin.toml").read_text()
    m = re.search(r'(?m)^program = "(.*)"$', text)
    return m[1] if m else ""


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)  # pyright: ignore
    Updater().forever()
