"""The system keybag of ours on a root of tvOS (scripts/tvosroot-keybag.sh)."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "tvosroot-keybag.sh"

# "DarwinTV", the bytes of the data of the keybag, in base64 as `plutil -extract ... raw` prints it.
KEYBAG_KEYS = base64.b64encode(b"DarwinTV").decode()

PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
	<key>ProductName</key>
	<string>{product}</string>
</dict>
</plist>
"""

OTHER_KEYBAG = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
	<key>KeyBagKeys</key>
	<data>U1dFRVQ=</data>
</dict>
</plist>
"""


def make_root(path: Path, product: str = "Apple TVOS") -> Path:
    """A root that passes for tvOS: a launchd, a private/var, a version file."""
    (path / "sbin").mkdir(parents=True)
    (path / "sbin" / "launchd").write_bytes(b"\xcf\xfa\xed\xfelaunchd")
    (path / "private" / "var").mkdir(parents=True)
    (path / "private" / "var" / "tmp").mkdir()
    services = path / "System" / "Library" / "CoreServices"
    services.mkdir(parents=True)
    (services / "SystemVersion.plist").write_text(PLIST.format(product=product))
    return path


def run(root: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *options, str(root)], capture_output=True, text=True, check=False
    )


def keybag(root: Path) -> Path:
    return root / "private" / "var" / "keybags" / "systembag.kb"


def raw_value(path: Path) -> str:
    """The data of `KeyBagKeys` as `plutil` prints it in base64."""
    result = subprocess.run(
        ["plutil", "-extract", "KeyBagKeys", "raw", "-o", "-", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


needs_mac = pytest.mark.skipif(
    shutil.which("plutil") is None, reason="the installer reads the version file with plutil"
)


@needs_mac
def test_check_says_absent_on_a_root_of_tvos_and_writes_nothing(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")

    result = run(root, "--check")

    assert result.returncode == 1
    assert "systembag.kb: absent" in result.stdout
    assert not (root / "private" / "var" / "keybags").exists()


@needs_mac
def test_install_writes_the_directory_0700_and_the_file_0600(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")

    result = run(root)

    assert result.returncode == 0, result.stderr
    assert raw_value(keybag(root)) == KEYBAG_KEYS
    assert (keybag(root).parent.stat().st_mode & 0o777) == 0o700
    assert (keybag(root).stat().st_mode & 0o777) == 0o600
    assert keybag(root).read_text().startswith('<?xml version="1.0" encoding="UTF-8"?>\n')
    assert run(root, "--check").returncode == 0


@needs_mac
def test_a_second_install_changes_nothing(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    assert run(root).returncode == 0
    before = keybag(root).stat().st_mtime_ns

    result = run(root)

    assert result.returncode == 0, result.stderr
    assert "written" not in result.stdout
    assert keybag(root).stat().st_mtime_ns == before


@needs_mac
def test_a_file_of_ours_with_other_whitespace_is_in_place(tmp_path: Path) -> None:
    """The same plist written by another tool, on one line."""
    root = make_root(tmp_path / "root")
    keybags = root / "private" / "var" / "keybags"
    keybags.mkdir()
    keybag(root).write_text(
        f'<plist version="1.0"><dict><key>KeyBagKeys</key><data>{KEYBAG_KEYS}</data></dict></plist>'
    )

    result = run(root)

    assert result.returncode == 0, result.stderr
    assert "written" not in result.stdout
    assert run(root, "--check").returncode == 0


@needs_mac
def test_a_file_with_other_keys_is_a_conflict_and_stays(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    keybags = root / "private" / "var" / "keybags"
    keybags.mkdir()
    keybag(root).write_text(OTHER_KEYBAG)

    result = run(root, "--check")

    assert result.returncode == 2
    assert "systembag.kb: conflict" in result.stdout
    assert run(root).returncode == 2
    assert run(root, "--remove").returncode == 2
    assert keybag(root).read_text() == OTHER_KEYBAG


@needs_mac
def test_a_directory_that_stands_keeps_its_mode(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    keybags = root / "private" / "var" / "keybags"
    keybags.mkdir(mode=0o755)

    result = run(root)

    assert result.returncode == 0, result.stderr
    assert (keybags.stat().st_mode & 0o777) == 0o755
    assert (keybag(root).stat().st_mode & 0o777) == 0o600


@needs_mac
def test_remove_deletes_the_file_of_ours_and_the_empty_directory(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    assert run(root).returncode == 0

    result = run(root, "--remove")

    assert result.returncode == 0, result.stderr
    assert not keybag(root).exists()
    assert not keybag(root).parent.exists()
    assert run(root, "--check").returncode == 1
    assert run(root, "--remove").returncode == 0


@needs_mac
def test_the_root_of_a_mac_is_refused_and_untouched() -> None:
    result = run(Path("/"), "--check")

    assert result.returncode == 2
    assert "not a root of tvOS" in result.stderr


@needs_mac
def test_a_root_whose_version_is_not_tvos_is_refused(tmp_path: Path) -> None:
    """A root that is not tvOS, by its version file."""
    root = make_root(tmp_path / "root", product="macOS")

    result = run(root)

    assert result.returncode == 2
    assert "not a root of tvOS" in result.stderr
    assert not (root / "private" / "var" / "keybags").exists()
    assert os.listdir(root / "private" / "var") == ["tmp"]
