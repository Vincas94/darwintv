"""The installer of the boot task of launchd on a root of tvOS (scripts/tvosroot-mount-shim.sh)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "tvosroot-mount-shim.sh"

# The magic number of a Mach-O executable of 64 bits, as its bytes stand on the disk.
MACHO = b"\xcf\xfa\xed\xfe"

APPLE_MOUNT = MACHO + b"mount of Apple"
OUR_MOUNT = MACHO + b"mount of DarwinTV"

PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>ProductName</key>
	<string>{product}</string>
</dict>
</plist>
"""


def make_root(path: Path, product: str = "Apple TVOS") -> Path:
    """A root that passes for tvOS: a launchd, Apple's mount, a version file."""
    sbin = path / "sbin"
    sbin.mkdir(parents=True)
    (sbin / "launchd").write_bytes(MACHO + b"launchd")
    (sbin / "mount").write_bytes(APPLE_MOUNT)
    os.chmod(sbin / "mount", 0o555)
    services = path / "System" / "Library" / "CoreServices"
    services.mkdir(parents=True)
    (services / "SystemVersion.plist").write_text(PLIST.format(product=product))
    return path


def make_program(path: Path, content: bytes = OUR_MOUNT) -> Path:
    """The program of ours, as `make -C tools/init shim` leaves it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def run(root: Path, program: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), "--program", str(program), *options, str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


needs_mac = pytest.mark.skipif(
    shutil.which("plutil") is None, reason="the installer reads the version file with plutil"
)


@needs_mac
def test_check_says_absent_on_a_root_of_tvos(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")

    result = run(root, program, "--check")

    assert result.returncode == 1
    assert "sbin/mount: absent" in result.stdout
    assert (root / "sbin" / "mount").read_bytes() == APPLE_MOUNT


@needs_mac
def test_install_puts_ours_in_place_and_keeps_apple_s_beside(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")

    result = run(root, program)

    assert result.returncode == 0, result.stderr
    assert (root / "sbin" / "mount").read_bytes() == OUR_MOUNT
    assert (root / "sbin" / "mount.real").read_bytes() == APPLE_MOUNT
    assert ((root / "sbin" / "mount").stat().st_mode & 0o777) == 0o755
    assert run(root, program, "--check").returncode == 0


@needs_mac
def test_a_second_install_changes_nothing(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")
    assert run(root, program).returncode == 0

    result = run(root, program)

    assert result.returncode == 0, result.stderr
    assert "a program of DarwinTV answers" not in result.stdout
    assert (root / "sbin" / "mount.real").read_bytes() == APPLE_MOUNT


@needs_mac
def test_remove_puts_the_file_of_apple_back(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")
    assert run(root, program).returncode == 0

    result = run(root, program, "--remove")

    assert result.returncode == 0, result.stderr
    assert (root / "sbin" / "mount").read_bytes() == APPLE_MOUNT
    assert ((root / "sbin" / "mount").stat().st_mode & 0o777) == 0o555
    assert not (root / "sbin" / "mount.real").exists()
    assert run(root, program, "--check").returncode == 1
    assert run(root, program, "--remove").returncode == 0


@needs_mac
def test_a_program_of_another_build_beside_the_real_one_is_a_conflict(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")
    assert run(root, program).returncode == 0
    other = make_program(tmp_path / "other", MACHO + b"built again")

    result = run(root, other, "--check")

    assert result.returncode == 2
    assert "sbin/mount: conflict" in result.stdout
    assert run(root, other).returncode == 2
    assert (root / "sbin" / "mount").read_bytes() == OUR_MOUNT


@needs_mac
def test_the_root_of_a_mac_is_refused_and_untouched(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root", product="macOS")
    program = make_program(tmp_path / "program")

    result = run(root, program)

    assert result.returncode == 2
    assert "not a root of tvOS" in result.stderr
    assert (root / "sbin" / "mount").read_bytes() == APPLE_MOUNT
    assert not (root / "sbin" / "mount.real").exists()
    assert run(Path("/"), program, "--check").returncode == 2


@needs_mac
def test_a_mount_that_is_not_a_program_of_apple_s_is_a_conflict(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    program = make_program(tmp_path / "program")
    (root / "sbin" / "mount").unlink()
    (root / "sbin" / "mount").write_bytes(b"#!/bin/sh\nexit 0\n")

    result = run(root, program)

    assert result.returncode == 2
    assert "sbin/mount: conflict" in run(root, program, "--check").stdout
