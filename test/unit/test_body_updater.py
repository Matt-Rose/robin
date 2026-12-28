"""What installs his updates: the decisions that need no Pi. The rest is tried in an
emulator, by `pixi run try-update`."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

# The other components' sabotage runs copy only their own folders.
updater = pytest.importorskip("updater")
deploy = pytest.importorskip("deploy")
FRESH, planned, answered = updater.FRESH, updater.planned, updater.answered
name_of, pins = updater.name_of, updater.pins
save, load = updater.save, updater.load

# As apt says it: a new version, one that wasn't there before, and one being set up.
SAID = """\
Reading package lists...
Inst libc6 [2.41-12] (2.41-13 Debian:13.2/stable [arm64]) [libc-bin:arm64 ]
Inst linux-image-6.12.70+rpt-rpi-2712 (1:6.12.70-1+rpt1 Raspberry Pi [arm64])
Conf libc6 (2.41-13 Debian:13.2/stable [arm64])
"""


def test_it_reads_what_the_system_would_install() -> None:
    assert planned(SAID) == [
        ("libc6", "2.41-12", "2.41-13"),
        ("linux-image-6.12.70+rpt-rpi-2712", "", "1:6.12.70-1+rpt1"),
    ]
    assert planned("0 upgraded, 0 newly installed.") == []


def test_an_update_has_one_name_whatever_order_its_in() -> None:
    a, b = ("a", "1", "2"), ("b", "1", "2")
    assert name_of([a, b]) == name_of([b, a]) != name_of([a, ("b", "1", "3")])


def answer(go: object = "x", at: object = 100.0, held: object = ()) -> str:
    return json.dumps({"held": held, "go": go, "at": at})


def test_he_may_begin_only_while_the_answer_is_fresh() -> None:
    assert answered(answer(), 100.1) == ([], "x")
    assert answered(answer(), 100 + FRESH) == (None, "")
    assert answered(answer(), 99) == (None, "")  # from the future


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        answer(at="soon"),
        answer(at=None),
        answer(held=3),
        answer(held=[{"name": "libc6"}]),
        answer(held=["libc6"]),
    ],
)
def test_an_answer_that_makes_no_sense_permits_nothing(text: str) -> None:
    assert answered(text, 100) == (None, "")


@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("libc6\nPin-Priority: 1001", "1"),
        ("*", "1"),
        ("libc6", "1\nPin-Priority: 1001"),
        ("libc6", "*"),
        ("", "1"),
    ],
)
def test_nothing_else_can_be_slipped_into_apts_settings(
    name: str, version: str
) -> None:
    text = answer(held=[{"name": name, "version": version}])
    assert answered(text, 100) == (None, "")


def test_only_the_versions_that_failed_are_left_out() -> None:
    held, _ = answered(answer(held=[{"name": "libc6", "version": "2.41-13"}]), 100)
    assert held
    assert pins(held) == "Package: libc6\nPin: version 2.41-13\nPin-Priority: -1\n"


def test_a_file_is_replaced_whole_and_a_spoilt_one_counts_as_none(
    tmp_path: Path,
) -> None:
    f = tmp_path / "x.json"
    assert load(f) == {}
    save(f, '{"a": 1}')
    assert load(f) == {"a": 1} and os.listdir(tmp_path) == ["x.json"]
    f.write_text('{"a"')
    assert load(f) == {}


# ---- the check before every restart, on a pretend card ----

NO_GYRO = "usb_max_current_enable=1\ndtoverlay=uart2-pi5\ndtoverlay=uart4-pi5\n"
LAYER = Path(updater.__file__).parent / "image/layer/robin.d"
WIFI = LAYER / "customize.overlay/etc/iwd/main.conf"
KERNEL, OTHER = "6.12.70+rpt-rpi-2712", "6.12.70+rpt-rpi-v8"
IMAGE = """usr/lib/modules/x/kernel/fs/overlayfs/overlay.ko.xz
usr/bin/busybox
scripts/local-premount/robin-lock
usr/sbin/blockdev-robin
usr/sbin/dumpe2fs
usr/sbin/e2fsck
"""


@pytest.fixture
def pi(tmp_path: Path) -> Path:
    """The starting images are plain lists here, and `dpkg` says what a file says."""
    root, boot, tools = (tmp_path / x for x in ("root", "boot", "tools"))
    for folder in (root / "boot", boot, tools):
        folder.mkdir(parents=True)
    for k in (KERNEL, OTHER):
        (root / "lib/modules" / k).mkdir(parents=True)
        (root / f"boot/vmlinuz-{k}").write_text(k)
        (root / f"boot/initrd.img-{k}").write_text(IMAGE)
        (root / f"boot/config-{k}").write_text("CONFIG_CGROUP_BPF=y\n")
    (boot / "kernel_2712.img").write_text(KERNEL)
    (boot / "initramfs_2712").write_text(IMAGE)
    (boot / "cmdline.txt").write_text("root=PARTUUID=1-02 rootwait fsck.mode=skip")
    ports = "".join(f"dtoverlay=uart{n}-pi5\n" for n in (2, 3, 4))
    (boot / "config.txt").write_text("usb_max_current_enable=1\n" + ports)
    (root / "etc/iwd").mkdir(parents=True)
    (root / "etc/iwd/main.conf").write_bytes(WIFI.read_bytes())
    (root / "packages").write_text("libc6\nraspi-firmware\n")
    (root / "audit").write_text("")
    chroot = '#!/bin/sh\ncase $2 in dpkg) cat "$1/audit";; *) cat "$1/packages";; esac'
    for name, text in (("chroot", chroot), ("lsinitramfs", '#!/bin/sh\ncat "$1"')):
        (tools / name).write_text(text + "\n")
        (tools / name).chmod(0o755)
    return tmp_path


def check(pi: Path) -> tuple[bool, str]:
    done = subprocess.run(
        ["sh", "-c", updater.CHECK, "check-card", pi / "root", pi / "boot"],
        env={"PATH": f"{pi / 'tools'}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    return done.returncode == 0, done.stdout


def test_a_good_card_passes(pi: Path) -> None:
    assert check(pi) == (True, "")


@pytest.mark.parametrize("kernel", [KERNEL, OTHER])
@pytest.mark.parametrize("line", IMAGE.splitlines())
def test_every_starting_image_needs_all_that_locks_him(
    pi: Path, kernel: str, line: str
) -> None:
    less = IMAGE.replace(line + "\n", "")
    (pi / f"root/boot/initrd.img-{kernel}").write_text(less)
    if kernel == KERNEL:
        (pi / "boot/initramfs_2712").write_text(less)
    good, said = check(pi)
    assert not good and f"{kernel} has no " in said


@pytest.mark.parametrize(
    ("file", "text", "said"),
    [
        ("root/packages", "libc6\nrpi-eeprom\n", "rpi-eeprom is on the card"),
        ("root/packages", "pulseaudio\n", "pulseaudio is on the card"),
        ("root/audit", "libc6 is only unpacked\n", "half installed"),
        ("boot/kernel_2712.img", "an old one", "old kernel"),
        ("boot/initramfs_2712", "an old one", "old starting image"),
        ("boot/cmdline.txt", "root=/dev/mmcblk0p2", "cmdline.txt"),
        ("boot/config.txt", "#usb_max_current_enable=1", "config.txt"),
        ("boot/config.txt", NO_GYRO, "serial port 3"),
        (f"root/boot/config-{KERNEL}", "# nothing", "can't keep him in"),
        ("root/etc/iwd/main.conf", "[General]", "would save power"),
    ],
)
def test_whatever_would_only_show_on_the_robot_is_found_here(
    pi: Path, file: str, text: str, said: str
) -> None:
    (pi / file).write_text(text)
    good, out = check(pi)
    assert not good and said in out


def test_the_newest_kernel_is_the_one_that_must_start(pi: Path) -> None:
    new = "6.12.100+rpt-rpi-2712"  # later than .70, though not by the alphabet
    root = pi / "root"
    (root / "lib/modules" / new).mkdir()
    (root / f"boot/vmlinuz-{new}").write_text(new)
    (root / f"boot/initrd.img-{new}").write_text(IMAGE)
    (root / f"boot/config-{new}").write_text("CONFIG_CGROUP_BPF=y\n")
    assert not check(pi)[0]
    (pi / "boot/kernel_2712.img").write_text(new)
    assert check(pi)[0]


def test_a_removed_kernels_empty_folder_doesnt_count(pi: Path) -> None:
    (pi / "root/lib/modules/6.12.1+rpt-rpi-2712").mkdir()
    assert check(pi)[0]


# ---- sending a new program ----


def shell(folder: Path) -> list[str]:
    """Runs what's sent to `ssh` right here, in `folder` instead of the Pi's."""
    fake = folder.parent / "ssh"
    here = f"s|{deploy.THERE}|{folder}|; s|^sudo ||"
    fake.write_text(f"""#!/bin/sh
command=$(echo "$1" | sed '{here}')
PATH={folder.parent}:$PATH eval "$command"
""")
    tool = folder.parent / "sha256sum"
    tool.write_text(
        "#!/bin/sh\nshift; read sum name\n"
        "[ \"$(shasum -a 256 $name | cut -d' ' -f1)\" = $sum ]\n"
    )
    for x in (fake, tool):
        x.chmod(0o755)
    return [str(fake)]


def test_a_new_program_arrives_whole_with_its_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, tar = tmp_path / "run", tmp_path / "p.tar.zst"
    run.mkdir()
    monkeypatch.setattr(updater, "RUN", run)
    monkeypatch.setattr(updater, "VERSION", run / "program.version")
    tar.write_text("the program")
    deploy.send(shell(run), tar, "2026-01-01 it's v2")
    file, version = updater.sent()
    assert (file.read_text(), version) == ("the program", "2026-01-01 it's v2")


def test_one_that_breaks_off_leaves_the_one_before_it_alone(tmp_path: Path) -> None:
    run, tar = tmp_path / "run", tmp_path / "p.tar.zst"
    run.mkdir()
    ssh = shell(run)
    tar.write_text("the first")
    deploy.send(ssh, tar, "v1")
    before = {f.name: f.read_text() for f in run.iterdir()}
    fake = Path(ssh[0])
    fake.write_text(fake.read_text().replace("eval", "head -c 4 | eval"))
    tar.write_text("the second")
    with pytest.raises(subprocess.CalledProcessError):
        deploy.send(ssh, tar, "v2")
    assert before.items() <= {f.name: f.read_text() for f in run.iterdir()}.items()


# ---- running things ----


def test_what_takes_too_long_is_stopped_with_all_that_it_started(
    tmp_path: Path,
) -> None:
    script = f"(sleep 1; echo > {tmp_path}/late) & sleep 5"
    with pytest.raises(subprocess.TimeoutExpired):
        updater.run("sh", "-c", script, seconds=0.2)
    time.sleep(1.2)
    assert not (tmp_path / "late").exists()


def test_the_reason_is_the_last_thing_that_was_said() -> None:
    with pytest.raises(subprocess.CalledProcessError) as e:
        updater.run("sh", "-c", "echo first; echo no space left >&2; exit 3")
    assert updater.why(e.value) == "CalledProcessError: no space left"


@pytest.mark.parametrize("word", ["Remv", "Purg"])
def test_only_old_kernels_are_ever_cleared_away(word: str) -> None:
    said = (
        f"{word} libftdi1-2 [1.5-10]\n{word} linux-image-6.12.70+rpt-rpi-2712 [1:6]\n"
    )
    said += f"{word} linux-image-rpi-2712 [1:6]\n"  # the one that brings new ones
    assert updater.old_kernels(said) == ["linux-image-6.12.70+rpt-rpi-2712"]


def test_only_what_was_being_removed_is_removed() -> None:
    said = "ii \tlibc6\npH \tlinux-image-1\nrc \told\niU \tnew\n"
    said += "pi \tlinux-image-2\nun \tx\n"
    assert updater.half_removed(said) == ["linux-image-1", "linux-image-2"]


@pytest.mark.parametrize("fails", ["--setrw", "remount,rw", "--bind", ""])
def test_the_card_is_locked_again_however_far_the_unlocking_got(
    fails: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done: list[str] = []

    def run(*command: object, seconds: float = 0) -> str:
        line = " ".join(map(str, command))
        done.append(line)
        if fails and fails in line:
            raise subprocess.CalledProcessError(1, "x", "no")
        return {"findmnt": "/dev/vda2\n", "lsblk": "vda\n"}.get(str(command[0]), "")

    boot = tmp_path / "firmware"
    boot.mkdir()
    monkeypatch.setattr(updater, "run", run)
    monkeypatch.setattr(updater, "BOOT", boot)
    monkeypatch.setattr(updater, "RUN", tmp_path)
    if fails:
        with pytest.raises(subprocess.CalledProcessError), updater.Card():
            pytest.fail("it was never unlocked")
    else:
        with updater.Card():
            assert not any("--setro" in d for d in done)
    assert "--setro" in done[-1]


@pytest.mark.parametrize("when", ["prepare", "__enter__"])
def test_a_card_that_cant_be_unlocked_is_no_versions_fault(
    when: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[tuple[object, ...]] = []

    def run(*_: object, **__: object) -> str:
        return "vda"

    def fails(*_: object) -> None:
        raise OSError("no space left")

    def nothing(*_: object) -> None:
        pass

    def say(*x: object) -> None:
        said.append(x)

    monkeypatch.setattr(updater, "run", run)
    monkeypatch.setattr(updater.Card, "prepare", nothing)
    monkeypatch.setattr(updater.Card, when, fails)
    u, packages = updater.Updater(), [("libc6", "1", "2")]
    monkeypatch.setattr(u, "say", say)
    with pytest.raises(updater.DidntBegin):
        with u._trying("a", packages, u._prepared("a", packages)):
            pytest.fail("it was never unlocked")
    why = "couldn't unlock the card. OSError: no space left"
    assert said == [("waiting", packages, why, "a")]


@pytest.fixture
def card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where the installer finds the card and its files, without a card."""

    def run(*_: object, **__: object) -> str:
        return "vda"

    root, memory = tmp_path / "card", tmp_path / "run"
    kept = root / "kept"
    for folder in (kept / "debs", root / "old", memory):
        folder.mkdir(parents=True)
    for name, value in (
        ("run", run),
        ("CARD", root),
        ("KEPT", kept),
        ("OLD", root / "old"),
        ("RUN", memory),
        ("VERSION", memory / "program.version"),
    ):
        monkeypatch.setattr(updater, name, value)
    return root


HIS, LIBC = ("robin", "v1", "v2"), ("libc6", "1", "2")


class Good:
    """A card on which nothing goes wrong."""

    def __enter__(self) -> None: ...
    def __exit__(self, *_: object) -> None: ...
    def check(self) -> None: ...
    def swap_boot(self) -> None: ...


def test_the_note_comes_before_anything_slow_and_old_packages_go(
    card: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the power went during that, the Mac would think that this is another card."""
    (card / "kept/debs/left.deb").write_text("from one that was cut off")
    noted: list[bool] = []

    def rmtree(path: Path, **_: object) -> None:
        noted.append((card / "kept/begun.json").exists())
        for x in path.iterdir():
            x.unlink()

    def new_program(*_: object) -> None:
        assert not list((card / "kept/debs").iterdir())
        raise KeyboardInterrupt  # far enough

    monkeypatch.setattr(updater.shutil, "rmtree", rmtree)
    u = updater.Updater()
    monkeypatch.setattr(u, "_new_program", new_program)
    with pytest.raises(KeyboardInterrupt):
        u.install("a", [HIS], Good(), Path())
    assert noted == [True, True]
    assert load(card / "kept/begun.json")["installing"]


@pytest.mark.parametrize(
    ("went_in", "failed", "left"),
    [(HIS, HIS, False), (HIS, LIBC, True), (LIBC, LIBC, True)],
)
def test_a_program_that_went_in_after_all_isnt_reported_as_failed(
    went_in: tuple[str, ...], failed: tuple[str, ...], left: bool, card: Path
) -> None:
    """The system's own are cleared when the next ones begin. Until then, the Mac may
    not have heard."""
    note = card / "kept/failed.json"
    save(note, json.dumps({"id": "a", "packages": [failed], "why": ""}))
    updater.Updater()._done(Good(), "a", [went_in])
    assert note.exists() == left


def test_a_program_that_arrives_meanwhile_isnt_taken_for_an_old_one(
    card: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, sent = tmp_path / "run", updater.sent

    def arrives(sha: str, ns: int) -> None:
        for name, text in ((f"program.{sha}", sha), ("program.version", f"{sha} v")):
            (memory / name).write_text(text)
            os.utime(memory / name, ns=(ns, ns))
            ns += 5

    def sent_and_replaced() -> object:
        x = sent()
        arrives("3", 300)
        return x

    def program_in(_: Path) -> str:
        return "v0"

    arrives("1", 100)
    arrives("2", 200)
    monkeypatch.setattr(updater, "program_in", program_in)
    monkeypatch.setattr(updater, "sent", sent_and_replaced)
    file, _ = updater.Updater()._program()
    assert file == memory / "program.2"
    left = {p.name for p in memory.iterdir()}
    assert left == {"program.2", "program.3", "program.version"}
