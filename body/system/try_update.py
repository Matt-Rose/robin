"""Tries his updates out without a Pi: a card in an emulator, with the simulated head on
its serial port, the Mac's real end of the connection, and made-up updates.

    pixi run try-update                 # builds a card, and tries everything
    pixi run try-update --image FILE    # one that try_card.py or this has built
    pixi run try-update --only kernel   # the parts with "kernel" in their names
    pixi run try-update --cuts 20       # fewer power cuts
"""

import argparse
import asyncio
import collections
import contextlib
import functools
import hashlib
import http.server
import io
import os
import random
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import card
import deploy
from machine import CACHE, Failed, Machine, free_port, layer, private
from try_card import MADE_UP, STARTS, Card, made_up, need

sys.path.insert(0, str(card.ROOT / "test"))
from head_sim import Head  # noqa: E402
from listener_sim import sweeping  # noqa: E402

from robin.body.mac import Mac  # noqa: E402
from robin.body.tls import Identity  # noqa: E402
from robin.body.versions import Versions  # noqa: E402
from robin.body.wire import Stage, Update  # noqa: E402

AT_ONCE = 4
OLD_KERNEL = "linux-image-0.0.1-trial"
UNLOCK = """
for d in /dev/vda /dev/vda1 /dev/vda2; do blockdev --setrw $d; done
mount -o remount,rw /media/root-ro
R=/media/root-ro
for k in proc sys dev; do mount --rbind /$k $R/$k; mount --make-rslave $R/$k; done
"""
LOCK = """
for k in proc sys dev; do umount -R $R/$k; done
sync; mount -o remount,ro $R || true; sync  # see Card.__exit__ in updater.py
"""


# ---- made-up packages ----


def deb(
    name: str,
    version: str,
    files: dict[str, bytes],
    after: str = "",
    more: str = "",
    removal: str = "",
) -> bytes:
    """A Debian package. `after` is run once it's unpacked, `removal` as it goes."""

    def tar(what: dict[str, bytes]) -> bytes:
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as t:
            folders = {str(p) for w in what for p in Path(w).parents} - {"."}
            for path in sorted(folders):
                x = tarfile.TarInfo("./" + path)
                x.type, x.mode = tarfile.DIRTYPE, 0o755
                t.addfile(x)
            for path, data in what.items():
                x = tarfile.TarInfo("./" + path)
                x.size, x.mode = len(data), 0o755
                t.addfile(x, io.BytesIO(data))
        return out.getvalue()

    about = f"Package: {name}\nVersion: {version}\nArchitecture: all\n"
    about += f"{more}Maintainer: nobody <nobody@example.invalid>\n"
    about += "Description: made up\n"
    control = {"control": about.encode()}
    if after:
        control["postinst"] = f"#!/bin/sh\nset -e\n{after}\n".encode()
    if removal:
        control["prerm"] = control["postrm"] = f"#!/bin/sh\n{removal}\n".encode()
    whole = b"!<arch>\n"
    for part, data in (
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", tar(control)),
        ("data.tar.gz", tar(files)),
    ):
        whole += f"{part:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n".encode()
        whole += data + b"\n" * (len(data) % 2)
    return whole


class Shop:
    """Serves made-up packages, as Debian's servers do real ones."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        quiet = type("Q", (http.server.SimpleHTTPRequestHandler,), {"log_message": _no})
        handler = functools.partial(quiet, directory=str(folder))
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self._server.server_port
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.sell()

    def sell(self, *debs: tuple[str, str, bytes]) -> None:
        text = ""
        for name, version, data in debs:
            file = f"{name}_{version}_all.deb"
            (self.folder / file).write_bytes(data)
            text += f"Package: {name}\nVersion: {version}\nArchitecture: all\n"
            text += f"Filename: ./{file}\nSize: {len(data)}\n"
            text += f"SHA256: {hashlib.sha256(data).hexdigest()}\n"
            text += "Maintainer: nobody\nDescription: made up\n\n"
        part = self.folder / "part"
        part.write_text(text)
        part.replace(self.folder / "Packages")


def _no(*_: object) -> None:
    pass


# ---- the head and the Mac ----


class RealHead:
    """The simulated head, in real time, on a serial port of the emulator's. It has
    power while the Pi restarts."""

    def __init__(self, folder: Path) -> None:
        self.path = Path(tempfile.mkdtemp(prefix="rh-")) / "s"  # a short name
        self.here = True
        self.swept: list[tuple[float, float]] = []  # from when to when it was updating
        self._head, self._going = Head(), True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @property
    def qemu(self) -> list[str]:
        port = f"socket,id=head,path={self.path},server=on,wait=off"
        return ["-chardev", port, "-device", "pci-serial,chardev=head"]

    @property
    def updating(self) -> bool:
        return sweeping(self._head.lights)

    def _run(self) -> None:
        start, ms = time.monotonic(), 0
        line: socket.socket | None = None
        while self._going:
            time.sleep(0.005)
            due = int((time.monotonic() - start) * 1000)
            self._head.step(due - ms)
            ms = due
            now = time.monotonic()
            if self.updating:
                if not self.swept or self.swept[-1][1] < now - 1:
                    self.swept.append((now, now))
                self.swept[-1] = self.swept[-1][0], now
            said = self._head.read(4096)
            try:
                if line is None:
                    line = socket.socket(socket.AF_UNIX)
                    line.connect(str(self.path))
                    line.setblocking(False)
                if said and self.here:
                    line.send(said)
                heard = line.recv(4096)
                if not heard:
                    raise OSError("it's off")
                if self.here:  # a pulled wire loses what's sent
                    self._head.write(heard)
            except BlockingIOError:
                pass
            except OSError:
                if line:
                    line.close()
                line = None

    def stop(self) -> None:
        self._going = False
        self._thread.join()


class RealMac:
    """The Mac's end, and what it remembers. A minute of its clock takes a second, so
    that ten minutes without him go by in ten seconds."""

    def __init__(self, folder: Path, port: int = 0) -> None:
        self.port = port or free_port()
        self.heard: list[Update] = []
        self.programs: list[str] = []
        self.told: list[str] = []
        self.hurry = 60.0
        self._zero = time.time()
        self.versions = Versions(folder / "versions.json", self._time)
        self.here = False
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._run, daemon=True).start()

    def _time(self) -> float:
        return self._zero + (time.time() - self._zero) * self.hurry

    def _run(self) -> None:
        self._task = self._loop.create_task(self._serve())
        with contextlib.suppress(asyncio.CancelledError):
            self._loop.run_until_complete(self._task)

    async def _serve(self) -> None:
        me = Identity(MADE_UP / "mac.pem", MADE_UP / "mac.key")
        bodies = {"robin-1": MADE_UP / "robin-1.pem"}
        async with Mac(me, bodies, self.port, "127.0.0.1") as mac:
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(self._look())
                await self._listen(mac)

    async def _listen(self, mac: Mac) -> None:
        while True:
            body = await mac.next()
            self.programs.append(body.program)
            self.here = True
            async for event in body:
                if isinstance(event, Update):
                    self.heard.append(event)
                    answer = self.versions.hear(body.name, event)
                    # `now`, or every trial would take ten minutes more
                    body.say(type(answer)(answer.held, True, answer.noted))
            self.here = False

    async def _look(self) -> None:
        while True:
            await asyncio.sleep(0.5)
            self.told += self.versions.look()

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._task.cancel)

    def said(self, stage: Stage, since: int = 0) -> bool:
        return any(u.stage is stage for u in self.heard[since:])

    @property
    def last(self) -> Update | None:
        return self.heard[-1] if self.heard else None


# ---- a robot, as far as this goes ----


class Robot:
    def __init__(self, image: Path, folder: Path, name: str = "card") -> None:
        """`image` is one that prepared() made."""
        self.folder = folder
        self.disk = layer(image, folder / f"{name}.qcow2")
        self.image = image
        base = Path(image.with_suffix(".base").read_text())
        self.boot = {x: base.with_suffix(x) for x in (".kernel", ".initrd", ".cmdline")}
        self.head, self.mac = RealHead(folder), RealMac(folder)

    def machine(self, more: str = "") -> Machine:
        own = self.boot[".cmdline"].read_text().split()
        own = [o for o in own if not o.startswith("console=")]
        start = " ".join([*own, "console=ttyAMA0", more])
        extra = ["-kernel", str(self.boot[".kernel"]), "-append", start]
        extra += ["-initrd", str(self.boot[".initrd"]), *self.head.qemu]
        there = "tcp:10.0.2.100:4747-cmd:/usr/bin/nc 127.0.0.1"
        return Machine(
            [f"if=virtio,file={self.disk}"],
            extra,
            "keeper",
            MADE_UP / "keeper",
            memory=2048,
            processors=2,
            network=f",guestfwd={there} {self.mac.port}",
        )

    def fresh(self) -> None:
        self.disk = layer(self.image, self.folder / f"fresh-{time.time()}.qcow2")

    def untouched(self) -> bool:
        compare = ["qemu-img", "compare", "-q", str(self.image), str(self.disk)]
        return subprocess.run(compare).returncode == 0

    def until(
        self,
        what: str,
        yes: Callable[[], object],
        m: Machine | None,
        seconds: float = 90,
    ) -> None:
        end = time.monotonic() + seconds
        while not yes():
            if time.monotonic() > end or m and not m.is_on():
                said = (
                    m.try_("sudo journalctl -b -u robin-update | tail -60")
                    if m
                    else None
                )
                log = said.stdout.decode(errors="replace") if said else ""
                raise Failed(f"not {what}. The Mac last heard {self.mac.last}\n{log}")
            time.sleep(0.05)

    def back(self, m: Machine, last: str) -> None:
        """After the restart: he's there, it went in, the card is locked, and only then
        did the light go."""
        self.until("back", lambda: self.mac.last and self.mac.last.last == last, m)
        self.until("dark", lambda: not self.head.updating, m, 20)
        m.wait(STARTS)
        need(locked(m), "the card isn't locked")
        need(m.run("systemctl is-active robin").strip() == "active", "he doesn't run")

    def stop(self) -> None:
        self.head.stop()
        self.mac.stop()

    def __enter__(self) -> Robot:
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()


def refuses(m: Machine) -> bool:
    write = "sudo dd if=/dev/zero of=/dev/vda bs=512 seek=100000 count=1 oflag=direct"
    return m.try_(write).returncode != 0


def locked(m: Machine) -> bool:
    mounted = m.run("grep -c ' /media/root-ro ext4 ro' /proc/mounts || true").strip()
    return refuses(m) and mounted == "1"


def prepared(
    image: Path, shop: Shop, folder: Path, more: str = "", mend: bool = True
) -> Path:
    """The card with the head's port and the Mac's address as they are in here, and an
    old version of a made-up package. That one needs an old kernel, also made up, and
    the newer versions don't. Only the made-up packages are on sale."""
    c = Card(image, folder, f"prepared-{hashlib.sha256(more.encode()).hexdigest()[:6]}")
    needs = f"Depends: {OLD_KERNEL}\n"
    old = deb("robin-trial", "1", {"usr/share/robin-trial/a": b"1"}, more=needs)
    files = {f"usr/share/robin-kernel/{i}": b"x" * 5000 for i in range(1000)}
    kernel = deb(OLD_KERNEL, "1", files, removal="sleep 1")
    with c.machine() as m:
        m.wait(STARTS)
        m.run("cat > /tmp/old.deb", 60, old)
        m.run("cat > /tmp/kernel.deb", 60, kernel)
        m.run(
            "sudo sh -es",
            900,
            f"""{UNLOCK}
sed -i 's|^head = .*|head = "/dev/ttyS0"|; s|^mac = .*|mac = "10.0.2.100"|' \\
  $R/etc/robin/robin.toml
mkdir -p $R/etc/systemd/system/robin-update.service.d
printf '[Service]\\nEnvironment=ROBIN_UPDATE_FIRST=1 ROBIN_UPDATE_EVERY=8\\n' \
  > $R/etc/systemd/system/robin-update.service.d/trial.conf
rm $R/etc/apt/sources.list.d/*
echo 'deb [trusted=yes] http://10.0.2.2:{shop.port} ./' \\
  > $R/etc/apt/sources.list.d/trial.list
cp /tmp/*.deb $R/tmp/; chroot $R dpkg -i /tmp/kernel.deb /tmp/old.deb; rm $R/tmp/*.deb
chroot $R apt-mark auto {OLD_KERNEL}
cp /etc/resolv.conf /tmp/resolv.conf
{more}
{LOCK}""".encode(),
        )
        m.try_("sudo systemctl poweroff")
        with contextlib.suppress(subprocess.TimeoutExpired):
            m.wait_off(20)
    if mend:
        with c.machine() as m:
            m.wait(STARTS)  # the starting image has mended what was left open
    c.disk.with_suffix(".base").write_text(str(image))
    return c.disk


def newest_boot(disk: Path, folder: Path) -> dict[str, Path]:
    """The kernel that a Pi would now start, or rather Debian's of the same age."""
    copy = layer(disk, folder / "look.qcow2")
    with Machine(
        [
            f"if=virtio,file={layer(card.builder(), folder / 'b.qcow2')}",
            f"if=virtio,file={copy}",
        ]
    ) as m:
        m.wait()
        m.try_("e2fsck -fy /dev/vdb2")  # only a copy: it may not have been closed
        m.run("mount -o ro /dev/vdb2 /mnt")
        kernel = m.run(
            "ls /mnt/boot | grep '^vmlinuz.*arm64' | sort -V | tail -1"
        ).strip()
        out = {".cmdline": folder / "n.cmdline"}
        m.run("mkdir /b && mount -o ro /dev/vdb1 /b")
        out[".cmdline"].write_text(m.run("cat /b/cmdline.txt"))
        for end, name in ((".kernel", kernel), (".initrd", f"initrd.img-{kernel[8:]}")):
            out[end] = folder / f"n{end}"
            m.fetch(f"/mnt/boot/{name}", out[end])
    copy.unlink()
    return out


# ---- what is tried ----


def trial(version: str, after: str = "", files: int = 1) -> tuple[str, str, bytes]:
    r = random.Random(version)
    what = {f"usr/share/robin-trial/{i}": r.randbytes(9000) for i in range(files)}
    return "robin-trial", version, deb("robin-trial", version, what, after)


def an_old_package_is_replaced(image: Path, shop: Shop, folder: Path) -> None:
    ready = prepared(image, shop, folder)
    shop.sell(trial("2"))
    with Robot(ready, folder) as r:
        # First without a head, so without the light.
        r.head.here = False
        with r.machine() as m:
            r.until("ready", lambda: r.mac.last and r.mac.last.why == "no light", m)
            time.sleep(5)
        need(r.untouched(), "the card was written to without the light")
        r.head.here = True
        with r.machine() as m:
            r.until("light", lambda: r.head.updating, m)
            r.until("restarting", lambda: not m.is_on(), None, 200)
        stages = [u.stage for u in r.mac.heard]
        need(Stage.APPLYING in stages, f"it only said {stages}")
        lit = len(r.head.swept)
        with r.machine() as m:
            r.back(m, r.mac.heard[-1].id)
            need(version(m) == "2", "the old one is still there")
            need(not has_old_kernel(m), "the old kernel is still there")
            need(len(r.head.swept) == lit, "the light went out in between")
            need(not r.mac.versions.held, f"it's held: {r.mac.told}")
            r.until("fine", lambda: r.mac.last and r.mac.last.stage is Stage.FINE, m)


def has_old_kernel(m: Machine) -> bool:
    return m.try_(f"dpkg-query -W {OLD_KERNEL}").returncode == 0


def version(m: Machine) -> str:
    return m.run("dpkg-query -W -f '${Version}' robin-trial").strip()


def a_new_kernel_goes_in(image: Path, shop: Shop, folder: Path) -> None:
    """Debian's own, the older of the two that it offers, and then what's newest."""
    older = """
debian=http://deb.debian.org/debian
echo "deb $debian trixie main" > $R/etc/apt/sources.list.d/trial.list
echo "deb $debian-security trixie-security main" >> $R/etc/apt/sources.list.d/trial.list
mkdir -p $R/run/systemd/resolve
cp /tmp/resolv.conf $R/run/systemd/resolve/stub-resolv.conf
mount -o remount,rw /boot/firmware
mount --bind /boot/firmware $R/boot/firmware
export DEBIAN_FRONTEND=noninteractive
chroot $R apt-get update -q
now=$(chroot $R sh -c 'ls /boot/vmlinuz-*arm64' | sed 's/.*vmlinuz-//')
old=$(chroot $R apt-cache madison linux-image-arm64 | awk '{print $3}' \
  | sort -V | head -1)
chroot $R apt-get install -qy --allow-downgrades --no-install-recommends \
  linux-image-arm64=$old
chroot $R apt-get purge -qy linux-image-$now
chroot $R apt-get clean
rm -r $R/run/systemd
mount -o remount,ro /boot/firmware; umount $R/boot/firmware
"""
    # The kernel that it would be mended with has just been removed.
    ready = prepared(image, shop, folder, older, mend=False)
    with Robot(ready, folder) as r:
        r.boot |= newest_boot(ready, folder)
        with r.machine() as m:
            m.wait(STARTS)
            old = m.run("uname -r").strip()
            r.until("light", lambda: r.head.updating, m, 200)
            r.until("restarting", lambda: not m.is_on(), None, 400)
        r.boot |= newest_boot(r.disk, folder)
        with r.machine() as m:
            r.back(m, r.mac.heard[-1].id)
            new = m.run("uname -r").strip()
            print(f"    from {old} to {new}")
            need(old != new, "it's the same kernel")


def without_its_module_it_doesnt_restart(image: Path, shop: Shop, folder: Path) -> None:
    """Broken on purpose: an update that leaves the read-only layer's module out of the
    starting image."""
    drop = "rm /lib/modules/*/kernel/fs/overlayfs/overlay.ko*\n"
    drop += "for k in /lib/modules/*; do depmod ${k##*/}; done\n"
    drop += "update-initramfs -u -k all"
    ready = prepared(image, shop, folder)
    shop.sell(trial("2", drop))
    with Robot(ready, folder) as r, r.machine() as m:
        r.until(
            "told", lambda: r.mac.last and r.mac.last.stage is Stage.TROUBLE, m, 200
        )
        assert r.mac.last
        need("fresh card" in r.mac.last.why, f"it said {r.mac.last.why}")
        time.sleep(5)
        need(m.is_on(), "it restarted")
        need([h.version for h in r.mac.versions.held] == ["2"], "it isn't held")
        need(refuses(m), "the card was left unlocked")


def one_that_stops_him_is_held(image: Path, shop: Shop, folder: Path) -> None:
    """He never comes back from it. A fresh card leaves it out, and takes the next."""
    stop = "rm /etc/systemd/system/multi-user.target.wants/robin.service"
    ready = prepared(image, shop, folder)
    shop.sell(trial("2", stop))
    with Robot(ready, folder) as r:
        with r.machine() as m:
            r.until("restarting", lambda: not m.is_on(), None, 200)
        with r.machine() as m:
            m.wait(STARTS)
            r.until("held", lambda: r.mac.versions.held, m, 60)
        print("    the Mac says:", *r.mac.told)
        r.fresh()
        heard = len(r.mac.heard)
        with r.machine() as m:
            r.until("fine", lambda: r.mac.said(Stage.FINE, heard), m)
            time.sleep(12)  # it looks again meanwhile
            need(version(m) == "1", "it was installed again")
            shop.sell(trial("2", stop), trial("3"))
            r.until("restarting", lambda: not m.is_on(), None, 200)
        with r.machine() as m:
            r.back(m, r.mac.heard[-1].id)
            need(version(m) == "3", "the next one didn't go in")


def nothing_goes_in_without_a_network_or_a_clock(
    image: Path, shop: Shop, folder: Path
) -> None:
    shop.sell(trial("2"))
    stopped = "ln -s /dev/null $R/etc/systemd/system/systemd-timesyncd.service"
    closed = "sed -i s/:[0-9][0-9]*/:1/ $R/etc/apt/sources.list.d/trial.list"
    for what, change in (("clock", stopped), ("fetch", closed)):
        ready = prepared(image, shop, folder, change)
        with Robot(ready, folder, what) as r:

            def told(r: Robot = r, what: str = what) -> bool:
                return r.mac.last is not None and what in r.mac.last.why

            with r.machine() as m:
                r.until(f"told about the {what}", told, m)
                time.sleep(10)
                need(not r.head.swept, "the light came on")
            need(r.untouched(), "the card was written to")


def a_new_program_goes_in(image: Path, shop: Shop, folder: Path) -> None:
    ready = prepared(image, shop, folder)
    shop.sell()
    with Robot(ready, folder) as r, tempfile.TemporaryDirectory() as scratch:
        tar = Path(scratch) / "p.tar.zst"
        card.program(tar)
        print(f"    {tar.stat().st_size / 1e6:.0f} MB")
        with r.machine() as m:
            r.until("here", lambda: r.mac.programs, m)
            m.wait(STARTS)
            ssh = deploy.keeper(MADE_UP, "127.0.0.1", m.port)
            deploy.send(ssh, tar, "2026-01-01 made-up")
            r.until("light", lambda: r.head.updating, m)
            r.until("restarting", lambda: not m.is_on(), None, 200)
        with r.machine() as m:
            r.back(m, r.mac.heard[-1].id)
            need(r.mac.programs[-1] == "2026-01-01 made-up", f"{r.mac.programs}")


def one_that_cant_start_is_refused(image: Path, shop: Shop, folder: Path) -> None:
    """A program that wants a setting which isn't on this card. Then the Mac isn't
    there to hear of it at first."""
    ready = prepared(image, shop, folder)
    shop.sell()
    tar, start = folder / "p.tar.zst", "/src/robin/body/start.py"
    card.program(folder / "good.tar.zst")
    with (
        tarfile.open(folder / "good.tar.zst") as good,
        tarfile.open(tar, "w:zst") as bad,
    ):
        for x in good:
            data = good.extractfile(x) if x.isreg() else None
            if x.name.endswith(start) and data:
                a = b"    port: int\n"
                text = data.read()
                need(text.count(a) == 1, "start.py has changed")
                data = io.BytesIO(text.replace(a, a + b"    another: str\n"))
                x.size = len(data.getvalue())
            bad.addfile(x, data)
    with Robot(ready, folder) as r:
        with r.machine() as m:
            r.until("here", lambda: r.mac.programs, m)
            m.wait(STARTS)
            before = r.mac.programs[-1]
            ssh = deploy.keeper(MADE_UP, "127.0.0.1", m.port)
            deploy.send(ssh, tar, "2026-01-01 broken")
            r.until("light", lambda: r.head.updating, m)
            r.until("restarting", lambda: not m.is_on(), None, 200)
        r.mac.stop()
        with r.machine() as m:
            m.wait(STARTS)
            time.sleep(15)
            r.mac = RealMac(folder, r.mac.port)
            r.until("told", lambda: r.mac.said(Stage.TROUBLE), m)
            r.until("fine", lambda: r.mac.said(Stage.FINE), m)
            need(r.mac.programs[-1] == before, "the broken one went in")
            need(any("another" in t for t in r.mac.told), f"it said {r.mac.told}")
            need(locked(m), "it isn't locked")


def power_cuts(image: Path, shop: Shop, folder: Path, cuts: int) -> None:
    """At any moment of an update that also makes new starting images. What a Pi itself
    starts from can't be tried here, so it's checked instead."""
    ready = prepared(image, shop, folder)
    shop.sell(trial("2", "update-initramfs -u -k all", 1500))
    with Robot(ready, folder, "whole") as r:
        began = time.monotonic()
        with r.machine() as m:
            r.until("restarting", lambda: not m.is_on(), None, 200)
        whole = time.monotonic() - began
        lit = began + whole - r.head.swept[0][0]
    print(f"    it takes {whole:.0f} s from switching on, {lit:.0f} of them installing")

    def one(i: int) -> tuple[str, str]:
        rnd = random.Random(i)
        with (
            tempfile.TemporaryDirectory(dir=folder) as scratch,
            Robot(ready, Path(scratch)) as r,
        ):
            with r.machine() as m:
                if i % 5:  # most of them while it installs
                    r.until("light", lambda: r.head.swept, m)
                    time.sleep(rnd.uniform(0, lit + 2))
                else:
                    time.sleep(rnd.uniform(0.2, whole - lit))
            stage = str(r.mac.last.stage) if r.mac.last else "starting"
            try:
                return stage, after(r)
            except Exception as e:
                return stage, f"needs a fresh card: {str(e)[:1500]}"

    def after(r: Robot) -> str:
        heard, how = len(r.mac.heard), "starts normally"
        for _ in range(4):  # a repair, or the update itself, each ends in a restart
            with r.machine() as m:
                m.wait(STARTS)
                broken = m.try_(
                    "lsinitramfs /boot/firmware/initramfs_2712 > /dev/null"
                    " && cat /boot/vmlinuz-*2712 | cmp - /boot/firmware/kernel_2712.img"
                )
                if broken.returncode:
                    raise Failed("a Pi couldn't start from it")

                def over(m: Machine = m, heard: int = heard) -> bool:
                    done = r.mac.said(Stage.FINE, heard) or r.mac.said(Stage.TROUBLE)
                    return done or not m.is_on()

                r.until("over", over, None, 200)
                new = r.mac.heard[heard:]
                if any(u.id.startswith("repair-") for u in new):
                    how = "starts and repairs itself"
                if m.is_on():
                    if r.mac.last and r.mac.last.stage is Stage.TROUBLE:
                        raise Failed(r.mac.last.why)
                    need(version(m) == "2", "it stopped without the update")
                    need(
                        not m.run("sudo chroot /media/root-ro dpkg --audit").strip(),
                        "something is half installed",
                    )
                    r.until("dark", lambda: not r.head.updating, m, 20)
                    need(locked(m), "it isn't locked")
                    need(m.run("systemctl is-active robin").strip() == "active", "dead")
                    return how
            heard = len(r.mac.heard)
        raise Failed("it goes round and round")

    count: collections.Counter[tuple[str, str]] = collections.Counter()
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for i, (stage, how) in enumerate(pool.map(one, range(cuts))):
            if how.startswith("needs"):
                print(f"    cut {i}, while {stage}: {how}")
            count[stage, how.split(":")[0]] += 1
    for (stage, how), n in sorted(count.items()):
        print(f"    {n:3} cut while {stage:9} {how}")
    outside = [k for k in count if k[1].startswith("needs") and k[0] != "applying"]
    need(not outside, "one that hadn't begun needs a fresh card")


def main() -> int:
    p = argparse.ArgumentParser(description="Tries his updates out in an emulator.")
    p.add_argument("--image", type=Path)
    p.add_argument("--cuts", type=int, default=50)
    p.add_argument("--only", default="")
    a = p.parse_args()

    def cuts(image: Path, shop: Shop, folder: Path) -> None:
        power_cuts(image, shop, folder, a.cuts)

    tries: dict[str, Callable[[Path, Shop, Path], None]] = {
        t.__name__.replace("_", " "): t
        for t in (
            an_old_package_is_replaced,
            a_new_kernel_goes_in,
            without_its_module_it_doesnt_restart,
            one_that_stops_him_is_held,
            nothing_goes_in_without_a_network_or_a_clock,
            a_new_program_goes_in,
            one_that_cant_start_is_refused,
            cuts,
        )
    }
    chosen = [x for x in tries.items() if a.only in x[0]]
    if not chosen:  # it would say PASS, and have tried nothing
        p.error(f"no trial has {a.only!r} in its name: {', '.join(tries)}")
    image = a.image or card.build(made_up(), emulated=True)
    bad = 0
    for name, attempt in chosen:
        with (
            tempfile.TemporaryDirectory(dir=private(CACHE)) as scratch,
            tempfile.TemporaryDirectory() as sold,
        ):
            try:
                attempt(image, Shop(Path(sold)), Path(scratch))
                print(f"good  {name}", flush=True)
            except Exception:
                bad += 1
                print(f"BAD   {name}\n{traceback.format_exc()[-6000:]}", flush=True)
    print("FAIL" if bad else "PASS")
    sys.stdout.flush()
    os._exit(1 if bad else 0)  # the Mac's and the shop's threads never end


if __name__ == "__main__":
    main()
