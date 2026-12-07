import plistlib
from pathlib import Path

import pytest

from tools.tvosroot.nopanic import (
    PANIC_KEY,
    RENAMED_KEY,
    job_plists,
    main,
    patch_tree,
    rename_panic_key,
)


def _plist(path: Path, job: dict, fmt: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(job, fmt=fmt))


def test_rename_panic_key_moves_the_value_and_keeps_the_rest() -> None:
    job = {"Label": "com.apple.watchdogd", PANIC_KEY: {"PanicOnConsecutiveCrash": True}}

    assert rename_panic_key(job) is True
    assert job == {"Label": "com.apple.watchdogd", RENAMED_KEY: {"PanicOnConsecutiveCrash": True}}
    assert rename_panic_key(job) is False


def test_patch_tree_rewrites_only_what_carries_the_key(tmp_path: Path) -> None:
    daemons = tmp_path / "System/Library/LaunchDaemons"
    _plist(daemons / "watchdogd.plist", {"Label": "a", PANIC_KEY: {}}, plistlib.FMT_BINARY)
    quiet = daemons / "quiet.plist"
    _plist(quiet, {"Label": "b"}, plistlib.FMT_XML)
    before = quiet.read_bytes()
    agents = tmp_path / "System/Library/LaunchAgents"
    _plist(agents / "agent.plist", {"Label": "c", PANIC_KEY: {"Other": 1}}, plistlib.FMT_XML)
    (daemons / "broken.plist").write_bytes(b"not a plist")
    (daemons / "notes.txt").write_text("ignored")

    assert patch_tree(tmp_path) == (3, 2)

    watchdogd = (daemons / "watchdogd.plist").read_bytes()
    assert watchdogd.startswith(b"bplist")
    job = plistlib.loads(watchdogd)
    assert PANIC_KEY not in job
    assert job[RENAMED_KEY] == {}
    assert plistlib.loads((agents / "agent.plist").read_bytes()) == {
        "Label": "c",
        RENAMED_KEY: {"Other": 1},
    }
    assert quiet.read_bytes() == before
    assert (daemons / "broken.plist").read_bytes() == b"not a plist"


def test_job_plists_is_empty_without_the_directories(tmp_path: Path) -> None:
    assert list(job_plists(tmp_path)) == []


def test_main_reports_each_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _plist(
        tmp_path / "System/Library/LaunchDaemons/watchdogd.plist",
        {"Label": "a", PANIC_KEY: {}},
        plistlib.FMT_BINARY,
    )

    assert main([str(tmp_path)]) == 0
    assert f"{tmp_path}: {RENAMED_KEY} in 1 of 1 job plists" in capsys.readouterr().out
    assert main([]) == 2
