"""Tests for adding, replacing, and removing jobs in a tvOS launchd job cache."""

from __future__ import annotations

import plistlib
from pathlib import Path
from typing import Any

import pytest

from tools.tvosroot.addjob import (
    BACKUP_SUFFIX,
    DAEMONS_SECTION,
    RefusalError,
    add_job,
    edit_job_cache,
    main,
    remove_job,
)
from tools.tvosroot.nopanic import JOB_CACHE

LABEL = "com.darwintv.v3d-clear"
EXPECTED_KEY = f"/System/Library/LaunchDaemons/{LABEL}.plist"
PROGRAM = "/usr/local/bin/dtv-v3d-clear"


def _sample_cache() -> dict[str, Any]:
    return {
        "LaunchDaemons": {
            "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": {
                "Label": "com.apple.watchdogd",
                "ProgramArguments": ["/usr/libexec/watchdogd"],
            },
            "/System/Library/LaunchDaemons/com.apple.quiet.plist": {
                "Label": "com.apple.quiet",
            },
        },
        "LaunchAgents": {
            "/System/Library/LaunchAgents/com.apple.agent.plist": {
                "Label": "com.apple.agent",
            },
        },
        "VersionNumber": 1,
    }


def _write_cache(root: Path, cache: Any, fmt: plistlib.PlistFormat) -> Path:
    cache_path = root / JOB_CACHE
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(plistlib.dumps(cache, fmt=fmt))
    return cache_path


def test_add_and_remove_job_in_memory() -> None:
    cache = _sample_cache()
    original_watchdogd = dict(
        cache[DAEMONS_SECTION]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"]
    )

    assert add_job(cache, LABEL, PROGRAM, ["3080ff"]) is True
    assert cache[DAEMONS_SECTION][EXPECTED_KEY] == {
        "Label": LABEL,
        "ProgramArguments": [PROGRAM, "3080ff"],
        "RunAtLoad": True,
        "KeepAlive": False,
        "UserName": "root",
        "POSIXSpawnType": "Interactive",
        "StandardOutPath": "/dev/console",
        "StandardErrorPath": "/dev/console",
    }
    assert (
        cache[DAEMONS_SECTION]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"]
        == original_watchdogd
    )

    # Identical job makes no change.
    assert add_job(cache, LABEL, PROGRAM, ["3080ff"]) is False

    # Different args replaces the job.
    assert add_job(cache, LABEL, PROGRAM, ["ff0000", "--once"]) is True
    assert cache[DAEMONS_SECTION][EXPECTED_KEY]["ProgramArguments"] == [
        PROGRAM,
        "ff0000",
        "--once",
    ]

    # Removing returns True once, then False.
    assert remove_job(cache, LABEL) is True
    assert EXPECTED_KEY not in cache[DAEMONS_SECTION]
    assert remove_job(cache, LABEL) is False


@pytest.mark.parametrize(
    ("existing_key", "expected_new_key"),
    [
        (
            "/System/Library/LaunchDaemons/com.apple.foo.plist",
            f"/System/Library/LaunchDaemons/{LABEL}.plist",
        ),
        (
            "System/Library/LaunchDaemons/com.apple.foo.plist",
            f"System/Library/LaunchDaemons/{LABEL}.plist",
        ),
        ("com.apple.foo.plist", f"{LABEL}.plist"),
        ("com.apple.foo", LABEL),
    ],
)
def test_add_job_preserves_existing_key_form(existing_key: str, expected_new_key: str) -> None:
    cache: dict[str, Any] = {
        "LaunchDaemons": {
            existing_key: {"Label": "com.apple.foo"},
        }
    }

    assert add_job(cache, LABEL, PROGRAM, []) is True
    assert expected_new_key in cache["LaunchDaemons"]
    assert cache["LaunchDaemons"][expected_new_key]["Label"] == LABEL
    assert remove_job(cache, LABEL) is True
    assert expected_new_key not in cache["LaunchDaemons"]


@pytest.mark.parametrize("fmt", [plistlib.FMT_BINARY, plistlib.FMT_XML])
def test_add_replace_and_remove_preserves_format_inode_and_original_backup(
    tmp_path: Path,
    fmt: plistlib.PlistFormat,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cache_path = _write_cache(tmp_path, _sample_cache(), fmt)
    original_bytes = cache_path.read_bytes()
    original_inode = cache_path.stat().st_ino
    backup_path = cache_path.with_name(f"{cache_path.name}{BACKUP_SUFFIX}")

    # 1. Add the job.
    rc = main([str(tmp_path), "--label", LABEL, "--program", PROGRAM, "--arg", "3080ff"])
    assert rc == 0
    assert "added" in capsys.readouterr().out

    after_add = cache_path.read_bytes()
    assert cache_path.stat().st_ino == original_inode
    assert backup_path.is_file()
    assert backup_path.read_bytes() == original_bytes
    if fmt == plistlib.FMT_BINARY:
        assert after_add.startswith(b"bplist")
    else:
        assert after_add.startswith(b"<?xml")

    loaded = plistlib.loads(after_add)
    assert loaded[DAEMONS_SECTION][EXPECTED_KEY] == {
        "Label": LABEL,
        "ProgramArguments": [PROGRAM, "3080ff"],
        "RunAtLoad": True,
        "KeepAlive": False,
        "UserName": "root",
        "POSIXSpawnType": "Interactive",
        "StandardOutPath": "/dev/console",
        "StandardErrorPath": "/dev/console",
    }
    assert loaded[DAEMONS_SECTION]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"] == {
        "Label": "com.apple.watchdogd",
        "ProgramArguments": ["/usr/libexec/watchdogd"],
    }
    assert loaded[DAEMONS_SECTION]["/System/Library/LaunchDaemons/com.apple.quiet.plist"] == {
        "Label": "com.apple.quiet",
    }
    assert loaded["LaunchAgents"] == _sample_cache()["LaunchAgents"]
    assert loaded["VersionNumber"] == 1

    # 2. Replace the job on a second run: backup must NOT be overwritten, inode kept.
    rc = main([str(tmp_path), "--label", LABEL, "--program", PROGRAM, "--arg", "112233"])
    assert rc == 0
    assert "replaced" in capsys.readouterr().out

    after_replace = cache_path.read_bytes()
    assert cache_path.stat().st_ino == original_inode
    assert backup_path.read_bytes() == original_bytes
    if fmt == plistlib.FMT_BINARY:
        assert after_replace.startswith(b"bplist")
    else:
        assert after_replace.startswith(b"<?xml")
    assert plistlib.loads(after_replace)[DAEMONS_SECTION][EXPECTED_KEY]["ProgramArguments"] == [
        PROGRAM,
        "112233",
    ]

    # 3. Remove the job: backup still untouched, inode kept, other jobs intact.
    rc = main([str(tmp_path), "--label", LABEL, "--remove"])
    assert rc == 0
    assert "removed" in capsys.readouterr().out

    after_remove = cache_path.read_bytes()
    assert cache_path.stat().st_ino == original_inode
    assert backup_path.read_bytes() == original_bytes
    loaded_after_remove = plistlib.loads(after_remove)
    assert EXPECTED_KEY not in loaded_after_remove[DAEMONS_SECTION]
    assert loaded_after_remove[DAEMONS_SECTION] == _sample_cache()[DAEMONS_SECTION]

    # 4. Removing again does nothing and says so.
    rc = main([str(tmp_path), "--label", LABEL, "--remove"])
    assert rc == 0
    assert "not present" in capsys.readouterr().out
    assert cache_path.read_bytes() == after_remove
    assert cache_path.stat().st_ino == original_inode


@pytest.mark.parametrize("fmt", [plistlib.FMT_BINARY, plistlib.FMT_XML])
def test_dry_run_writes_nothing_and_makes_no_backup(
    tmp_path: Path,
    fmt: plistlib.PlistFormat,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cache_path = _write_cache(tmp_path, _sample_cache(), fmt)
    original_bytes = cache_path.read_bytes()
    backup_path = cache_path.with_name(f"{cache_path.name}{BACKUP_SUFFIX}")

    rc = main(
        [str(tmp_path), "--label", LABEL, "--program", PROGRAM, "--arg", "3080ff", "--dry-run"]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "dry-run" in out
    assert "would add" in out
    assert cache_path.read_bytes() == original_bytes
    assert not backup_path.exists()

    # Also check dry-run for --remove when present.
    edit_job_cache(tmp_path, LABEL, PROGRAM, ["3080ff"])
    with_job_bytes = cache_path.read_bytes()
    rc = main([str(tmp_path), "--label", LABEL, "--remove", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "dry-run" in out
    assert "would remove" in out
    assert cache_path.read_bytes() == with_job_bytes


@pytest.mark.parametrize("bad_label", ["", "bad/label", "bad label", "com.foo$bar", "../escape"])
def test_refuses_bad_label_with_exit_2(
    tmp_path: Path,
    bad_label: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cache_path = _write_cache(tmp_path, _sample_cache(), plistlib.FMT_BINARY)
    before = cache_path.read_bytes()

    assert main([str(tmp_path), "--label", bad_label, "--program", PROGRAM]) == 2
    assert "invalid label" in capsys.readouterr().err
    assert cache_path.read_bytes() == before


@pytest.mark.parametrize("bad_program", ["", "usr/local/bin/dtv-v3d-clear", "./dtv-v3d-clear"])
def test_refuses_relative_program_path_with_exit_2(
    tmp_path: Path,
    bad_program: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cache_path = _write_cache(tmp_path, _sample_cache(), plistlib.FMT_BINARY)
    before = cache_path.read_bytes()

    assert main([str(tmp_path), "--label", LABEL, "--program", bad_program]) == 2
    assert "must be absolute" in capsys.readouterr().err
    assert cache_path.read_bytes() == before


def test_refuses_missing_cache_and_missing_section_with_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([str(tmp_path), "--label", LABEL, "--program", PROGRAM]) == 2
    assert "job cache not found" in capsys.readouterr().err

    _write_cache(tmp_path, {"VersionNumber": 1}, plistlib.FMT_BINARY)
    assert main([str(tmp_path), "--label", LABEL, "--program", PROGRAM]) == 2
    assert DAEMONS_SECTION in capsys.readouterr().err

    _write_cache(tmp_path, {"LaunchDaemons": ["not-a-dict"]}, plistlib.FMT_BINARY)
    with pytest.raises(RefusalError):
        edit_job_cache(tmp_path, LABEL, PROGRAM)


def test_usage_errors_help_and_corrupt_cache(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--help"]) == 0
    assert "usage:" in capsys.readouterr().out

    assert main([]) == 2
    assert main([str(tmp_path), "--label", LABEL]) == 2  # missing --program without --remove
    assert main([str(tmp_path), "--label", LABEL, "--program", PROGRAM, "--unknown"]) == 2
    capsys.readouterr()

    corrupt = tmp_path / JOB_CACHE
    corrupt.parent.mkdir(parents=True, exist_ok=True)
    corrupt.write_bytes(b"not a plist at all")
    assert main([str(tmp_path), "--label", LABEL, "--program", PROGRAM]) == 1
    assert capsys.readouterr().err
