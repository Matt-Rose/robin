"""The card's command: what it refuses, and what it puts on the card. Building one
takes minutes, so that's in body/system/try_card.py."""

import os
import plistlib
import tomllib
from pathlib import Path
from typing import Any

import pytest

from robin.body.start import settings

ROOT = Path(__file__).resolve().parents[2]
# The other components' sabotage runs copy only their own folders.
card = pytest.importorskip("card")

ANSWERS: dict[str, Any] = {
    "name": "robin-1",
    "mac": "made-up.local",
    "port": 4747,
    "country": "XX",
    "wifi": 'quo"te\\ é',
    "password": " made up ",
}
CARD: dict[str, Any] = {
    "WholeDisk": True,
    "RemovableMedia": True,
    "Internal": False,
    "Size": 32 * 10**9,
}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    wake = tmp_path / "hello_robin.onnx"
    wake.write_bytes(b"a wake word")
    f = tmp_path / "card"
    card.prepare(f, ANSWERS | {"wake_sha256": card.sha256(wake)})
    return f


@pytest.mark.parametrize(
    "but, why",
    [
        ({"WholeDisk": False}, "part of a disk"),
        ({"RemovableMedia": False}, "removable"),
        ({"SystemImage": True}, "runs from it"),
        ({"MountPoint": "/"}, "runs from it"),
        ({"Size": 2 * 10**12}, "2000 GB"),
        ({"Size": 1 * 10**9}, "1 GB"),
    ],
)
def test_only_a_card_is_ever_written_to(but: dict[str, Any], why: str) -> None:
    assert card.why_not(CARD) == ""
    assert why in card.why_not(CARD | but)


def test_what_diskutil_doesnt_say_counts_against_a_disk() -> None:
    for k in ("WholeDisk", "RemovableMedia", "Size"):
        assert card.why_not({x: v for x, v in CARD.items() if x != k})


@pytest.mark.parametrize("disk", ["disk4s1", "/dev/disk4s1", "rdisk4", "disk4;ls", ""])
def test_a_disk_is_named_in_one_way_only(disk: str) -> None:
    with pytest.raises(card.Refused):
        card.about(disk)


@pytest.mark.parametrize("answer", ["", "y", "yes", "disk5"])
def test_nothing_is_written_without_a_plain_yes(
    answer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[list[str]] = []
    monkeypatch.setattr(card, "about", lambda disk: CARD)  # pyright: ignore
    monkeypatch.setattr(card.subprocess, "run", lambda c, **k: ran.append(c))  # pyright: ignore
    monkeypatch.setattr("builtins.input", lambda question: answer)  # pyright: ignore
    with pytest.raises(card.Refused, match="Nothing was written"):
        card.write(tmp_path / "x.img", "disk4")
    assert ran == [["diskutil", "list", "disk4"]]


PRETEND_DISKUTIL = """#!/bin/sh
echo "diskutil $*" >> {log}
[ "$1" != info ] || cat {info}
"""
PRETEND_SUDO = """#!/bin/sh
echo "sudo $*" >> {log}
{lie}
exec "$@"
"""


@pytest.mark.parametrize("lies", [False, True])
@pytest.mark.parametrize("size", [512, (4 << 20) + 512, 8 << 20])
def test_a_card_is_written_read_back_and_compared(
    size: int, lies: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log, info = tmp_path / "log", tmp_path / "info"
    info.write_bytes(plistlib.dumps(CARD))
    device = tmp_path / "rdisk4"
    device.write_bytes(b"what was there" * (1 << 20))
    lie = f"case $2 in if={device}) printf x | dd of={device} conv=notrunc;; esac"
    programs = tmp_path / "bin"
    programs.mkdir()
    for name, text in (("diskutil", PRETEND_DISKUTIL), ("sudo", PRETEND_SUDO)):
        text = text.format(log=log, info=info, lie=lie if lies else "")
        (programs / name).write_text(text)
        (programs / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")
    monkeypatch.setattr(card, "DEVICES", str(tmp_path))
    monkeypatch.setattr("builtins.input", lambda question: "disk4")  # pyright: ignore
    image = tmp_path / "x.img"
    image.write_bytes(os.urandom(size))
    if lies:
        with pytest.raises(card.Refused, match="another card"):
            card.write(image, "disk4")
    else:
        card.write(image, "disk4")
        assert device.read_bytes()[:size] == image.read_bytes()
    did = log.read_text().splitlines()
    assert did[:4] == [
        "diskutil info -plist disk4",
        "diskutil list disk4",
        "diskutil info -plist disk4",
        "diskutil unmountDisk disk4",
    ]
    assert ("diskutil eject disk4" in did) != lies


def test_a_card_that_was_swapped_while_you_were_asked_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[str] = []
    seen = iter([CARD, CARD | {"Size": 64 * 10**9}])
    monkeypatch.setattr(card, "about", lambda disk: next(seen))  # pyright: ignore
    monkeypatch.setattr(card.subprocess, "run", lambda c, **k: ran.append(c[1]))  # pyright: ignore
    monkeypatch.setattr("builtins.input", lambda question: "disk4")  # pyright: ignore
    with pytest.raises(card.Refused, match="has changed"):
        card.write(tmp_path / "x.img", "disk4")
    assert ran == ["list"]


def test_the_last_one_built_for_a_robot_is_the_one_written_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(card, "IMAGES", tmp_path)
    with pytest.raises(card.Refused, match="Nothing has been built"):
        card.last()
    days = [f"2026-01-0{d}-000000-abc" for d in (1, 2, 3)]
    for name in [f"robin-{d}" for d in days] + ["emulated-2026-01-09-000000-abc"]:
        for end in ("img", "packages"):
            (tmp_path / f"{name}.{end}").touch()
    card.tidy()
    assert card.last().name == f"robin-{days[2]}.img"
    assert len(list(tmp_path.glob("robin-*"))) == 4  # two of them, with their lists


def test_a_misspelt_setting_stops_it_with_a_reason(tmp_path: Path) -> None:
    (tmp_path / "robin.toml").write_text('nmae = "robin-1"')
    with pytest.raises(TypeError, match="nmae"):
        settings(tmp_path)


def test_secrets_never_go_inside_this_repository() -> None:
    for inside in (ROOT / "card", ROOT / "body/../card"):
        with pytest.raises(card.Refused, match="public"):
            card.prepare(inside, ANSWERS)
        with pytest.raises(card.Refused, match="public"):
            card.read(inside)
        assert not inside.exists()


def test_the_private_folder_is_private_and_nothing_in_it_is_replaced(
    folder: Path,
) -> None:
    assert os.stat(folder).st_mode & 0o77 == 0
    for name in ("robin.toml", "keeper", "robin-1.key", "ssh_host_ed25519_key"):
        assert os.stat(folder / name).st_mode & 0o77 == 0, name
    before = {f.name: f.read_bytes() for f in folder.iterdir()}
    card.prepare(folder, ANSWERS | {"wifi": "another", "wake_sha256": ""})
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == before


def test_what_was_asked_is_read_back_whatever_is_in_it(folder: Path) -> None:
    p = card.read(folder)
    assert (p.wifi, p.password) == (ANSWERS["wifi"], ANSWERS["password"])


@pytest.mark.parametrize("gone", ["robin-1.key", "mac.pem", "keeper.pub", "robin.toml"])
def test_it_wont_build_with_something_missing(folder: Path, gone: str) -> None:
    (folder / gone).unlink()
    with pytest.raises(card.Refused, match=gone):
        card.read(folder)


def test_it_wont_build_with_another_wake_word_file(folder: Path) -> None:
    (folder.parent / "hello_robin.onnx").write_bytes(b"another")
    with pytest.raises(card.Refused, match="hello_robin"):
        card.read(folder)


def test_only_what_the_pi_needs_goes_on_the_card(folder: Path, tmp_path: Path) -> None:
    out = tmp_path / "staged"
    card.staged(folder, card.read(folder), "2026-01-01 abc", out)
    assert sorted(str(f.relative_to(out)) for f in out.rglob("*") if f.is_file()) == [
        "etc/hello_robin.onnx",
        "etc/mac.pem",
        "etc/robin-1.key",
        "etc/robin-1.pem",
        "etc/robin.toml",
        "host/ssh_host_ed25519_key",
        "host/ssh_host_ed25519_key.pub",
        "keeper.pub",
        "wifi/=71756f2274655c20c3a9.psk",
    ]
    told = tomllib.loads((out / "etc/robin.toml").read_text())
    assert told["program"] == "2026-01-01 abc" and "password" not in told
    # The Mac's own key, and the key that lets the Mac in, stay on the Mac.
    kept = [(folder / k).read_bytes() for k in ("mac.key", "keeper")]
    for f in out.rglob("*"):
        assert not f.is_file() or f.read_bytes() not in kept
    [wifi] = out.glob("wifi/*")
    assert wifi.read_text() == "[Security]\nPassphrase=\\smade up \n"


def test_the_pi_starts_with_the_settings_that_the_card_gives_it(
    folder: Path, tmp_path: Path
) -> None:
    out = tmp_path / "staged"
    card.staged(folder, card.read(folder), "2026-01-01 abc", out)
    s = settings(out / "etc")
    assert (s.name, s.mac, s.port) == ("robin-1", "made-up.local", 4747)
