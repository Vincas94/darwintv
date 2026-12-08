"""Install or remove DarwinTV's Metal device on the bench SD card (scripts/tvosroot-card-metal.sh).

Only the refusal paths and static checks are exercised: the tests never touch an SD card.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "tvosroot-card-metal.sh"
TVOS_VOLUME = Path("/Volumes/TVOS")


def run(*options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *options], capture_output=True, text=True, check=False
    )


def _find_shellcheck() -> str | None:
    venv_sc = REPO / ".venv" / "bin" / "shellcheck"
    if venv_sc.is_file():
        return str(venv_sc)
    return shutil.which("shellcheck")


def test_help_prints_the_usage_and_exits_0() -> None:
    result = run("--help")

    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert "--bundle" in result.stdout
    assert "--library" in result.stdout
    assert "--remove" in result.stdout
    assert "--dry-run" in result.stdout


def test_an_unknown_option_is_a_usage_error() -> None:
    result = run("--frobnicate")

    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_bash_syntax_check_passes() -> None:
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr


def test_shellcheck_passes() -> None:
    shellcheck = _find_shellcheck()
    if shellcheck is None:
        pytest.skip("shellcheck is not installed")

    result = subprocess.run([shellcheck, str(SCRIPT)], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(
    TVOS_VOLUME.exists(),
    reason="/Volumes/TVOS exists (a bench card may be mounted)",
)
@pytest.mark.parametrize("options", [(), ("--dry-run",), ("--remove",)])
def test_refuses_without_the_bench_card_in_the_reader(options: tuple[str, ...]) -> None:
    result = run(*options)

    assert result.returncode == 2
    assert str(TVOS_VOLUME) in result.stderr


def test_missing_bundle_is_refused(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.bundle"
    result = run("--bundle", str(missing))

    assert result.returncode == 2
    assert str(missing) in result.stderr
