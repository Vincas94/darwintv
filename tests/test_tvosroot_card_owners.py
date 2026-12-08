"""Give the root on the SD card of the bench its real owners (scripts/tvosroot-card-owners.sh).

Only the refusal paths are exercised: the tests are never run as root, never with the card in
the reader, and never against a disk device.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "tvosroot-card-owners.sh"


def run(*options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *options], capture_output=True, text=True, check=False
    )


def make_reference(path: Path) -> Path:
    """A reference directory that passes its own check of the script."""
    services = path / "System" / "Library" / "CoreServices"
    services.mkdir(parents=True)
    (services / "SystemVersion.plist").write_text("")
    return path


needs_plain_user = pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="the tests are never run as root"
)


def test_help_prints_the_usage_and_exits_0() -> None:
    result = run("--help")

    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert "--reference" in result.stdout
    assert "--apply" in result.stdout


def test_an_unknown_option_is_a_usage_error() -> None:
    result = run("--frobnicate")

    assert result.returncode == 2
    assert "usage:" in result.stderr


@needs_plain_user
def test_a_plain_user_is_refused_because_the_script_needs_root(tmp_path: Path) -> None:
    # A reference that passes its own check, so that only the root check can refuse.
    reference = make_reference(tmp_path / "reference")

    result = run("--reference", str(reference))

    assert result.returncode == 2
    assert "needs root" in result.stderr
