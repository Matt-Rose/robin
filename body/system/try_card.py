"""Tries the card out without a Pi: the system that `pixi run card` builds, in an
emulator, with Debian's kernel because a Pi 5 can't be emulated.

    pixi run try-card                  # builds one, and tries everything
    pixi run try-card --cuts 20        # fewer power cuts
    pixi run try-card --image FILE     # one that's already built
    pixi run try-card --only cuts      # only the parts with "cuts" in their names

It uses made-up secrets, and a folder of its own.
"""

import argparse
import asyncio
import os
import random
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import card
from machine import CACHE, Failed, Machine, layer, our_key, private

from robin.body.mac import Mac
from robin.body.tls import Identity
from robin.body.wire import Trouble

MADE_UP = CACHE / "made-up/card"
PORT = 4747
STARTS = 90.0  # s to take commands, at most
AT_ONCE = 4  # cards, for the power cuts


def made_up() -> Path:
    wake = private(MADE_UP.parent) / "hello_robin.onnx"
    if not wake.exists():
        wake.write_bytes((card.FOLDER.parent / "hello_robin.onnx").read_bytes())
    answers = {
        "name": "robin-1",
        "mac": "10.0.2.2",  # how the emulator's guest reaches this Mac
        "port": PORT,
        "country": "JP",  # any will do
        "wifi": "made up",
        "password": "made up password",
        "wake_sha256": card.sha256(wake),
    }
    card.prepare(MADE_UP, answers)
    return MADE_UP


@dataclass
class Card:
    """One image, and whatever has been written over it since."""

    image: Path
    folder: Path  # for what's written
    name: str = "card"

    def __post_init__(self) -> None:
        self.disk = self.folder / f"{self.name}.qcow2"
        make = ["qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw"]
        subprocess.run([*make, "-b", str(self.image), str(self.disk)], check=True)

    def machine(self, more: str = "", *devices: str) -> Machine:
        # The card's own options, but for where the Pi's console is.
        own = self.image.with_suffix(".cmdline").read_text().split()
        own = [o for o in own if not o.startswith("console=")]
        start = " ".join([*own, "console=ttyAMA0", more])
        kernel = ["-kernel", str(self.image.with_suffix(".kernel"))]
        kernel += [
            "-initrd",
            str(self.image.with_suffix(".initrd")),
            "-append",
            start,
            *devices,
        ]
        drives = [f"if=virtio,file={self.disk}"]
        key = MADE_UP / "keeper"
        return Machine(drives, kernel, "keeper", key, memory=2048, processors=2)

    def unchanged(self) -> bool:
        compare = ["qemu-img", "compare", "-q", str(self.image), str(self.disk)]
        done = subprocess.run(compare)
        if done.returncode > 1:
            raise Failed("the two can't be compared")
        return done.returncode == 0


def need(yes: object, otherwise: str) -> None:
    if not yes:
        raise Failed(otherwise)


# ---- what is tried ----


def starts_and_calls_the_mac(c: Card) -> None:
    async def call() -> tuple[str, set[str]]:
        me = Identity(MADE_UP / "mac.pem", MADE_UP / "mac.key")
        bodies = {"robin-1": MADE_UP / "robin-1.pem"}
        async with asyncio.timeout(STARTS), Mac(me, bodies, PORT, "127.0.0.1") as mac:
            body = await mac.next()
            gone: set[str] = set()
            async for event in body:
                if isinstance(event, Trouble):
                    gone = {f"{s.side} {s.part}".strip() for s in event.seen if s.there}
                parts = {"head", "microphones", "right eye", "left eye"}
                if {*parts, "safety controller"} <= gone:
                    break
            return body.name, gone

    began = time.monotonic()
    with c.machine() as m:
        name, gone = asyncio.run(call())
        print(f"    {name} called after {time.monotonic() - began:.0f} s,", end=" ")
        print(f"without {', '.join(sorted(gone))}")
        m.wait(STARTS)
        need(m.run("systemctl is-active robin").strip() == "active", "it isn't running")
        m.run("sudo pkill -KILL -u robin")
        time.sleep(2.5)
        need(m.run("systemctl is-active robin").strip() == "active", "it stayed dead")
        need("failed" not in m.run("systemctl --failed --plain -q"), "something failed")


def his_libraries_find_what_they_need(c: Card) -> None:
    """There's nothing plugged in, so this is as far as it goes."""
    ask = "import usb.core, sounddevice; print(list(usb.core.find(find_all=True)))"
    ask += "; print([h['name'] for h in sounddevice.query_hostapis()])"
    python = "/opt/robin/.pixi/envs/body/bin/python"
    with c.machine() as m:
        m.wait(STARTS)
        said = m.run(f'sudo -u robin {python} -c "{ask}"')
        need("ALSA" in said, f"no sound system: {said}")


def only_the_microphone_board_may_have_sound(c: Card) -> None:
    """The emulator has a USB sound device, which isn't the board. Then the rule is told
    that this one is the board, because silencing everything is no use either."""
    rule = "/etc/udev/rules.d/60-robin.rules"
    plugged = ("-device", "qemu-xhci", "-audiodev", "none,id=a")
    with c.machine("", *plugged, "-device", "usb-audio,audiodev=a") as m:
        m.wait(STARTS)
        [device] = m.run("grep -l 46f4 /sys/bus/usb/devices/*/idVendor").split()
        device = device.removesuffix("/idVendor")
        product = m.run(f"cat {device}/idProduct").strip().lstrip("0")
        heard = "sleep 2; ls -d /proc/asound/card[0-9]*"
        need(m.try_(heard).returncode, "another device's sound is on")
        m.run(f"sudo sed -i 's|2886/1a/|46f4/{product}/|' {rule}")
        m.run("sudo udevadm control --reload")
        for on in (0, 1):  # as if unplugged and plugged in again
            m.run(f"echo {on} | sudo tee {device}/authorized")
        need(m.try_(heard).returncode == 0, "the board itself would be silenced")


def only_the_macs_key_gets_in(c: Card) -> None:
    with c.machine() as m:
        m.wait(STARTS)
        said = m.run("sudo sshd -T")
        for line in ("passwordauthentication no", "permitrootlogin no"):
            need(line in said, f"sshd doesn't say: {line}")
        where = ["-p", str(m.port), "keeper@127.0.0.1", "true"]
        options = ["StrictHostKeyChecking=no", "UserKnownHostsFile=/dev/null"]
        options += ["IdentitiesOnly=yes", "BatchMode=yes", "LogLevel=ERROR"]
        ssh = ["ssh", "-F", "/dev/null", *(x for o in options for x in ("-o", o))]
        for what, how in (
            ("another key", ["-i", str(our_key())]),
            ("a password", ["-o", "PubkeyAuthentication=no"]),
        ):
            done = subprocess.run([*ssh, *how, *where], capture_output=True, text=True)
            need("Permission denied (publickey)" in done.stderr, f"{what}: {done}")
        # Names of ports, and whoever listens on them, beyond this machine itself.
        open_ = m.run("sudo ss -Hlntu | awk '{print $1, $5}'").splitlines()
        far = {x for x in open_ if "127.0.0." not in x and "[::1]" not in x}
        ports = {(x.split()[0], x.rsplit(":", 1)[1]) for x in far}
        allowed = {("tcp", "22"), ("udp", "68"), ("udp", "546"), ("udp", "5353")}
        need(ports <= allowed, f"something else listens: {ports - allowed}")


def he_cannot_reach_beyond_the_home(c: Card) -> None:
    """The same question, asked in his slice and outside it."""
    ask = "timeout 5 bash -c '</dev/tcp/{}'"
    his = "sudo systemd-run -q --wait --pipe --slice=robin.slice --uid=robin "
    with c.machine() as m:
        m.wait(STARTS)
        for far in ("1.1.1.1/443", "8.8.8.8/53"):
            need(m.try_(ask.format(far)).returncode == 0, "is this Mac online?")
            need(m.try_(his + ask.format(far)).returncode != 0, f"he reached {far}")
        need(
            m.run("systemctl show -P Slice robin").strip() == "robin.slice", "his slice"
        )
        m.run(his + ask.format("127.0.0.1/22"))
        need(m.run(f"{his} id -Gn").split().count("video") == 1, "no cameras for him")


# As the safety controller's port: it notes when each order comes, until it's stopped.
PORT_OF_THE_PICO = """
import os, pty, select, time, tty
master, slave = pty.openpty()
tty.setraw(slave)
print(os.ttyname(slave), flush=True)
at = []
while not os.path.exists("/tmp/stop"):
    if select.select([master], [], [], 0.5)[0]:
        at += [time.monotonic()] * os.read(master, 4096).count(0)
at = [t for t in at if t > at[-1] - 20]
print(len(at), round(1000 * max(b - a for a, b in zip(at, at[1:]))))
"""


def the_driving_program_keeps_its_pace(c: Card) -> None:
    """The safety controller stops him after 200 ms without an order. Both processors
    have more than enough to do, as greedy as his main program may be."""
    python = "/opt/robin/.pixi/envs/body/bin/python"
    greedy = "sudo systemd-run -q --slice=robin.slice --uid=robin -p Nice=-10"
    with c.machine() as m:
        m.wait(STARTS)
        need(m.run("systemctl is-active robin-drive").strip() == "active", "not there")
        m.run("cat > /tmp/port.py", 10, PORT_OF_THE_PICO.encode())
        m.run(f"nohup {python} /tmp/port.py > /tmp/said 2>&1 < /dev/null &")
        m.run("until [ -s /tmp/said ]; do sleep 0.1; done")
        port = m.run("head -1 /tmp/said").strip()
        m.run(f"sudo chown robin {port}")
        line = f's|^safety = .*|safety = "{port}"|'
        m.run(f"sudo sed -i '{line}' /etc/robin/robin.toml")
        for _ in range(3):
            m.run(f"{greedy} {python} -c 'while True: pass'")
        m.run("sudo systemctl restart robin-drive robin && sleep 30")
        m.run("touch /tmp/stop; sleep 1")
        orders, longest = map(int, m.run("tail -1 /tmp/said").split())
    print(
        f"    {orders / 20:.0f} orders a second, and at most {longest} ms between two"
    )
    need(orders >= 20 * 20 and longest < 150, "too slow for the safety controller")


AROUND = """
import os, pty, struct, sys, time, tty
from robin.body import lidar
from robin.body.reins import NEWS, ORDERS, Reins, Socket
from robin.body.wire import Arm, Gyro, Health, Permit, Slice

def port():
    mine, its = pty.openpty()
    tty.setraw(its)
    os.set_blocking(mine, False)
    return mine, os.ttyname(its)

def put(file, data):
    try:
        return os.write(file, data) == len(data)
    except BlockingIOError:
        return False  # as a real port loses it, when nobody reads

def answer(kind, data):
    return lidar.descriptor(kind, len(data)) + data

(l, l_path), (g, g_path) = port(), port()
print(l_path, g_path, flush=True)
main = Reins(Socket(NEWS, ORDERS), time.monotonic)
heard, scans, n, turned = b"", None, 0, 0
true, got, late, off, refused = {}, 0, 0.0, 0.0, 0
index, last_gyro, gyros, gaps = 0, None, 0, 0
gyro_at = time.monotonic()
said_at = 0
end = time.monotonic() + float(sys.argv[1])
while time.monotonic() < end:
    now = time.monotonic()
    if now >= said_at + 0.05:
        said_at = now
        main.say(Permit(now + 0.28, Health.OK, Health.OK, None))
        main.say(Arm(now))
    try:
        heard += os.read(l, 4096)
    except BlockingIOError:
        pass
    if lidar.STOP in heard:
        scans, heard = None, heard.split(lidar.STOP)[-1]
    elif lidar.HEALTH in heard:
        heard = b""
        put(l, answer(lidar.IS_HEALTH, bytes(3)))
    elif heard == lidar.scan(1):
        heard, scans = b"", now
        n = 0
        put(l, lidar.SCANS)
    else:
        for what, mode, data in (
            (lidar.MODES, None, bytes([2, 0])),
            (lidar.SENDS, 0, bytes([0x81])),
            (lidar.SENDS, 1, bytes([lidar.DENSE])),
            (lidar.EACH_TAKES, 1, struct.pack("<I", 200 * 256)),
        ):
            if heard == lidar.asks(what, mode):
                heard = b""
                put(l, answer(lidar.IS_CONF, struct.pack("<I", what) + data))
    while scans is not None and now >= scans + 0.008 * (n + 1):
        n += 1
        mark = n % 60000 + 1
        body = struct.pack("<41H", round(n * 28.8 * 64) % 23040 | (n == 1) << 15,
                           *[mark if mark < 12000 else mark % 12000 + 1] * 40)
        check = 0
        for x in body:
            check ^= x
        true[n] = scans + 0.008 * n - 0.0078
        refused += not put(l, bytes([0xA0 | check & 15, 0x50 | check >> 4]) + body)
    while now >= gyro_at + 0.01:
        gyro_at += 0.01
        index = (index + 1) % 256
        words = struct.pack("<6h", *[index] * 6)
        body = bytes([index]) + words + bytes(3)
        refused += not put(g, bytes([170, 170]) + body + bytes([sum(body) & 255]))
    main.poll()
    for m in main.around:
        if isinstance(m, Slice):
            got += 1
            nearest = min(true, key=lambda k: abs(true[k] - m.at))
            off = max(off, abs(true[nearest] - m.at))
            late = max(late, now - m.at)
        else:
            i = round(m.yaw * 100)
            if last_gyro is not None:
                gaps += (i - last_gyro) % 256 - 1
            last_gyro, gyros = i, gyros + 1
    for k in [k for k in true if k < n - 200]:
        del true[k]
    time.sleep(0.001)
print(n, got, round(off * 1e3, 1), round(late * 1e3), gyros, gaps, refused, flush=True)
heard = b""
while not os.path.exists("/tmp/stop"):
    try:
        heard += os.read(l, 4096)
    except (BlockingIOError, OSError):
        pass
    time.sleep(0.01)
print("stopped" if heard.count(lidar.STOP) >= 2 else heard.hex(), flush=True)
"""


def the_driving_program_loses_nothing_that_he_senses(c: Card) -> None:
    """From two serial ports, with more to do for both processors than they can. Order
    62 wants to know whether plain Python is enough. Then the lidar has to be told to
    stop, even when that program was killed."""
    python = "/opt/robin/.pixi/envs/body/bin/python"
    greedy = "sudo systemd-run -q --slice=robin.slice --uid=robin -p Nice=-10"
    with c.machine() as m:
        m.wait(STARTS)
        m.run("sudo systemctl stop robin && sudo install -d -o robin /run/robin")
        m.run("cat > /tmp/around.py", 10, AROUND.encode())
        m.run(
            f"sudo nohup nice -n -18 {python} /tmp/around.py 40"
            " > /tmp/said 2>&1 < /dev/null &"
        )
        m.run("until [ -s /tmp/said ]; do sleep 0.1; done")
        first = m.run("head -1 /tmp/said")
        need(first.startswith("/dev/pts/"), first)
        m.run("sudo chown robin /run/robin/news")
        for name, port in zip(("lidar", "gyro"), first.split(), strict=True):
            m.run(f"sudo chown robin {port}")
            line = f's|^{name} = .*|{name} = "{port}"|'
            m.run(f"sudo sed -i '{line}' /etc/robin/robin.toml")
        for _ in range(3):
            m.run(f"{greedy} {python} -c 'while True: pass'")
        m.run("sudo systemctl restart robin-drive && sleep 42", 120)
        said = m.run("tail -n +2 /tmp/said")
        need(said.count(" ") == 6, m.run("cat /tmp/said"))
        sent, got, off, late, gyros, gaps, refused = map(float, said.split())
        # Its own start and the unit's stop would look alike, so it may not come back.
        m.run("sudo systemctl mask --runtime robin-drive")
        m.run("sudo systemctl kill -s KILL robin-drive; sleep 3; touch /tmp/stop")
        ended = m.run("sleep 1; tail -1 /tmp/said").strip()
    print(
        f"    {got:.0f} of {sent:.0f} parts of the lidar's turns, timed to {off} ms,"
        f" and at most {late:.0f} ms old. {gyros:.0f} of the gyro's, and {gaps:.0f}"
        f" missing. {refused:.0f} found their port full"
    )
    need(sent > 3000 and got >= sent - 5 and off < 5, "it lost some of the lidar's")
    need(gyros > 3000 and gaps == 0 and refused == 0, "it lost some of the gyro's")
    need(ended == "stopped", f"the lidar went on turning: {ended}")


def what_a_person_starts_stops_when_they_go(c: Card) -> None:
    """pixi run braking counts on it: through sudo, too. And pixi run wired begins."""
    python = "sudo -u robin /opt/robin/.pixi/envs/body/bin/python"
    waits = (
        "import sys, time; from robin.body.braking import attended;"
        " s = attended(time.sleep, sys.stdin); t = time.time();"
        " sys.excepthook = lambda *e: print(round(time.time() - t), e[1]);"
        " [s(0.02) for _ in range(1000)]"
    )
    with c.machine() as m:
        m.wait(STARTS)
        asks = m.run("sudo sshd -T | grep -i clientalive")
        m.run("udevadm verify /etc/udev/rules.d/60-robin.rules")
        there = "cd /opt/robin && "
        said = m.try_(f"{there}sleep 6 | {python} -c '{waits}'").stdout.decode()
        m.run("sudo systemctl stop robin robin-drive")
        begun = m.try_(
            f"{there}{python} -m robin.body.wired /etc/robin"
        ).stdout.decode()
    need("interval 5" in asks and "countmax 3" in asks, asks)
    seconds, _, why = said.partition(" ")
    need("nobody is there" in why and 3 <= int(seconds) <= 7, said)
    need("safety controller can't be reached" in begun, begun)


def he_may_use_the_gyros_two_pins(c: Card) -> None:
    """On the pretend board's own chip of pins, which Linux handles alike."""
    use = (
        "from robin.body.pins import Pins, chip; import sys;"
        ' p = Pins(chip("9030000.pl061"), 1, 2); p.set(True); input(); p.set(False);'
        " input()"
    )
    python = "/opt/robin/.pixi/envs/body/bin/python"
    show = "sudo grep '|robin' /sys/kernel/debug/gpio | tr -s ' '"
    with c.machine() as m:
        m.wait(STARTS)
        m.run("mkfifo /tmp/in && chmod 666 /tmp/in")
        m.run(
            f"sudo -u robin {python} -c '{use}' < /tmp/in > /tmp/said 2>&1 &"
            " (exec 3> /tmp/in; sleep 6; echo >&3; sleep 6) > /dev/null 2>&1 &"
        )
        m.run("sleep 4")
        low, said = m.run(f"{show}; true"), m.run("cat /tmp/said")
        m.run("sleep 5")
        high = m.run(f"{show}; true")
    need(low.count(" out hi") == 1 and low.count(" out lo") == 1, f"{low} {said}")
    need(high.count(" out hi") == 2, f"{high} {said}")


def whatever_is_written_is_gone(c: Card) -> None:
    with c.machine() as m:
        m.wait(STARTS)
        for d in (
            "/",
            "/etc",
            "/var/log",
            "/opt/robin",
            "/boot/firmware",
            "/home/keeper",
        ):
            m.try_(f"echo a secret | sudo tee {d}/left-behind")  # some refuse
        # Straight to the disk, past every layer, and to one mounted for writing.
        for past in (
            "dd if=/dev/urandom of=/dev/vda bs=512 seek=100000 count=8 oflag=direct",
            "dd if=/dev/urandom of=/dev/vda1 bs=1M seek=300 count=1 conv=fsync",
            "mount -o remount,rw /media/root-ro",
            "mount -o remount,rw /boot/firmware",
        ):
            need(m.try_("sudo " + past).returncode, f"this was allowed: {past}")
        m.run("sudo sync")
        need(m.run("tail -n +2 /proc/swaps") == "", "there's swap")
        m.run("sudo dd if=/dev/zero of=/var/big bs=1M count=200 && sudo sync")
    need(c.unchanged(), "something was written to the card")
    with c.machine() as m:
        m.wait(STARTS)
        need(
            m.try_("sudo find / -xdev -name left-behind | grep .").returncode,
            "it stayed",
        )


def he_can_switch_the_pi_off_and_nothing_else(c: Card) -> None:
    """When his battery is nearly flat. The next start must not find the wish again."""
    with c.machine() as m:
        m.wait(STARTS)
        asked = m.try_("sudo -u robin systemctl poweroff")
        need(asked.returncode, "he may give orders to the system")
        need(m.is_on(), "he switched it off himself")
        m.try_("sudo -u robin touch /run/robin/off")
        m.wait_off()
    need(c.unchanged(), "something was written to the card")
    with c.machine() as m:
        m.wait(STARTS)
        time.sleep(5)
        need(m.is_on(), "it switched itself off again")


def power_cuts(c: Card, cuts: int) -> None:
    """At any moment, from the first to well after it has started."""
    lots = [cuts // AT_ONCE + (i < cuts % AT_ONCE) for i in range(AT_ONCE)]

    def one(i: int) -> None:
        r = random.Random(i)
        mine = Card(c.image, c.folder, f"cuts-{i}")
        for _ in range(lots[i]):
            with mine.machine() as m:
                time.sleep(r.uniform(0.2, 15))
                need(m.is_on(), "it stopped by itself:\n" + m.said()[-2000:])
        need(mine.unchanged(), "something was written to the card")
        with mine.machine() as m:
            m.wait(STARTS)
            m.run("systemctl is-active robin")

    with ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(one, range(AT_ONCE)))


def cuts_without_the_read_only_layer(c: Card) -> None:
    """Broken on purpose. If this one doesn't change, the others prove nothing."""
    mine = Card(c.image, c.folder, "broken")
    with mine.machine("overlayroot=disabled rw") as m:
        m.wait(STARTS)
        need(
            m.try_("systemctl is-active robin").returncode, "he runs without the layer"
        )
    need(not mine.unchanged(), "nobody noticed that the card could be written to")


def his_tests_pass_on_linux(_: Card) -> None:
    """So far they'd only run on a Mac. In the machine that builds, not on the card."""
    with tempfile.TemporaryDirectory(dir=private(CACHE)) as scratch:
        disk = layer(card.builder(), Path(scratch) / "disk.qcow2")
        with Machine([f"if=virtio,file={disk}"], memory=6144, processors=6) as m:
            m.wait()
            m.run("mkdir /opt/robin && tar -C /opt/robin -xf -", 60, everything())
            m.run("cd /opt/robin && pixi install --frozen 2>&1", 1200)
            m.run("modprobe vivid")
            tests = "test/unit/test_body_*.py test/integration/test_body_v4l2.py"
            said = m.run(f"cd /opt/robin && pixi run --frozen pytest -rs {tests}", 900)
            print("   ", said.strip().splitlines()[-1])


def everything() -> bytes:
    """The repository as it is now, with what isn't committed yet."""
    listed = ["git", "-C", str(card.ROOT), "ls-files", "-zco", "--exclude-standard"]
    names = subprocess.run(listed, check=True, capture_output=True).stdout
    tar = ["tar", "-C", str(card.ROOT), "--no-xattrs", "--null", "-T", "-", "-cf", "-"]
    env = {**os.environ, "COPYFILE_DISABLE": "1"}
    done = subprocess.run(tar, input=names, check=True, capture_output=True, env=env)
    return done.stdout


def main() -> int:
    p = argparse.ArgumentParser(description="Tries the card out in an emulator.")
    p.add_argument("--image", type=Path)
    p.add_argument("--cuts", type=int, default=100)
    p.add_argument("--only", default="")
    a = p.parse_args()
    tries: list[Callable[[Card], None]] = [
        his_tests_pass_on_linux,
        starts_and_calls_the_mac,
        his_libraries_find_what_they_need,
        only_the_microphone_board_may_have_sound,
        only_the_macs_key_gets_in,
        he_cannot_reach_beyond_the_home,
        the_driving_program_keeps_its_pace,
        the_driving_program_loses_nothing_that_he_senses,
        what_a_person_starts_stops_when_they_go,
        he_may_use_the_gyros_two_pins,
        whatever_is_written_is_gone,
        he_can_switch_the_pi_off_and_nothing_else,
        cuts_without_the_read_only_layer,
        lambda c: power_cuts(c, a.cuts),
    ]
    names = [t.__name__.replace("_", " ") for t in tries[:-1]] + [
        f"{a.cuts} power cuts"
    ]
    chosen = [x for x in zip(names, tries, strict=True) if a.only in x[0]]
    if not chosen:  # it would say PASS, and have tried nothing
        p.error(f"no trial has {a.only!r} in its name: {', '.join(names)}")
    image = a.image or card.build(made_up(), emulated=True)
    bad = 0
    for name, attempt in chosen:
        with tempfile.TemporaryDirectory(dir=private(CACHE)) as scratch:
            try:
                attempt(Card(image, Path(scratch)))
                print(f"good  {name}", flush=True)
            except Exception:
                bad += 1
                print(f"BAD   {name}\n{traceback.format_exc()[-3000:]}", flush=True)
    print("FAIL" if bad else "PASS")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
