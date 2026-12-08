import plistlib
from pathlib import Path

import pytest

from tools.tvosroot.nopanic import (
    JOB_CACHE,
    PANIC_KEY,
    RENAMED_KEY,
    job_plists,
    main,
    patch_job_cache,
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


def test_patch_job_cache_renames_daemons_and_agents_in_binary_cache(tmp_path: Path) -> None:
    cache_path = tmp_path / JOB_CACHE
    watchdogd_job = {
        "Label": "com.apple.watchdogd",
        "ProgramArguments": ["/usr/libexec/watchdogd"],
        "KeepAlive": {"SuccessfulExit": False},
        PANIC_KEY: {"PanicOnConsecutiveCrash": True},
    }
    quiet_job = {"Label": "com.apple.quiet"}
    agent_job = {"Label": "com.apple.agent", PANIC_KEY: {"Other": 1}}
    _plist(
        cache_path,
        {
            "LaunchDaemons": {
                "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": watchdogd_job,
                "/System/Library/LaunchDaemons/com.apple.quiet.plist": quiet_job,
            },
            "LaunchAgents": {
                "/System/Library/LaunchAgents/com.apple.agent.plist": agent_job,
            },
            "VersionNumber": 1,
        },
        plistlib.FMT_BINARY,
    )

    assert patch_job_cache(tmp_path) == (3, 2)

    raw = cache_path.read_bytes()
    assert raw.startswith(b"bplist")
    loaded = plistlib.loads(raw)
    watchdogd = loaded["LaunchDaemons"]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"]
    assert PANIC_KEY not in watchdogd
    assert watchdogd[RENAMED_KEY] == {"PanicOnConsecutiveCrash": True}
    assert watchdogd["Label"] == "com.apple.watchdogd"
    assert watchdogd["ProgramArguments"] == ["/usr/libexec/watchdogd"]
    assert watchdogd["KeepAlive"] == {"SuccessfulExit": False}
    assert loaded["LaunchDaemons"]["/System/Library/LaunchDaemons/com.apple.quiet.plist"] == (
        quiet_job
    )
    assert loaded["LaunchAgents"]["/System/Library/LaunchAgents/com.apple.agent.plist"] == {
        "Label": "com.apple.agent",
        RENAMED_KEY: {"Other": 1},
    }


def test_patch_job_cache_keeps_xml_format(tmp_path: Path) -> None:
    cache_path = tmp_path / JOB_CACHE
    _plist(
        cache_path,
        {
            "LaunchDaemons": {
                "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": {
                    "Label": "com.apple.watchdogd",
                    PANIC_KEY: {"PanicOnConsecutiveCrash": True},
                }
            }
        },
        plistlib.FMT_XML,
    )

    assert patch_job_cache(tmp_path) == (1, 1)

    raw = cache_path.read_bytes()
    assert not raw.startswith(b"bplist")
    assert raw.startswith(b"<?xml")
    loaded = plistlib.loads(raw)
    job = loaded["LaunchDaemons"]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"]
    assert PANIC_KEY not in job
    assert job[RENAMED_KEY] == {"PanicOnConsecutiveCrash": True}


def test_patch_job_cache_leaves_other_sections_and_non_dict_entries_untouched(
    tmp_path: Path,
) -> None:
    cache_path = tmp_path / JOB_CACHE
    _plist(
        cache_path,
        {
            "LaunchDaemons": {
                "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": {
                    "Label": "com.apple.watchdogd",
                    PANIC_KEY: {},
                },
                "non_dict": "not-a-job",
            },
            "SystemLibraryTreeState": {
                "entry": {PANIC_KEY: True},
            },
        },
        plistlib.FMT_BINARY,
    )

    assert patch_job_cache(tmp_path) == (1, 1)

    loaded = plistlib.loads(cache_path.read_bytes())
    assert loaded["LaunchDaemons"]["non_dict"] == "not-a-job"
    assert loaded["SystemLibraryTreeState"] == {"entry": {PANIC_KEY: True}}
    assert loaded["LaunchDaemons"]["/System/Library/LaunchDaemons/com.apple.watchdogd.plist"] == {
        "Label": "com.apple.watchdogd",
        RENAMED_KEY: {},
    }


def test_patch_job_cache_handles_missing_broken_and_non_dict_cache(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    missing.mkdir()
    assert patch_job_cache(missing) == (0, 0)
    assert not (missing / JOB_CACHE).exists()

    broken = tmp_path / "broken"
    broken_cache = broken / JOB_CACHE
    broken_cache.parent.mkdir(parents=True, exist_ok=True)
    broken_cache.write_bytes(b"not a plist")
    assert patch_job_cache(broken) == (0, 0)
    assert broken_cache.read_bytes() == b"not a plist"

    list_top = tmp_path / "list_top"
    list_cache = list_top / JOB_CACHE
    list_cache.parent.mkdir(parents=True, exist_ok=True)
    list_bytes = plistlib.dumps([{"Label": "a", PANIC_KEY: {}}], fmt=plistlib.FMT_BINARY)
    list_cache.write_bytes(list_bytes)
    assert patch_job_cache(list_top) == (0, 0)
    assert list_cache.read_bytes() == list_bytes


def test_patch_job_cache_is_idempotent(tmp_path: Path) -> None:
    cache_path = tmp_path / JOB_CACHE
    _plist(
        cache_path,
        {
            "LaunchDaemons": {
                "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": {
                    "Label": "com.apple.watchdogd",
                    PANIC_KEY: {"PanicOnConsecutiveCrash": True},
                },
                "/System/Library/LaunchDaemons/com.apple.quiet.plist": {
                    "Label": "com.apple.quiet",
                },
            }
        },
        plistlib.FMT_BINARY,
    )

    assert patch_job_cache(tmp_path) == (2, 1)
    after_first = cache_path.read_bytes()
    assert patch_job_cache(tmp_path) == (2, 0)
    assert cache_path.read_bytes() == after_first


def test_main_reports_each_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _plist(
        tmp_path / "System/Library/LaunchDaemons/watchdogd.plist",
        {"Label": "a", PANIC_KEY: {}},
        plistlib.FMT_BINARY,
    )
    _plist(
        tmp_path / JOB_CACHE,
        {
            "LaunchDaemons": {
                "/System/Library/LaunchDaemons/com.apple.watchdogd.plist": {
                    "Label": "com.apple.watchdogd",
                    PANIC_KEY: {"PanicOnConsecutiveCrash": True},
                },
                "/System/Library/LaunchDaemons/com.apple.quiet.plist": {
                    "Label": "com.apple.quiet",
                },
            }
        },
        plistlib.FMT_BINARY,
    )

    assert main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert f"{tmp_path}: {RENAMED_KEY} in 1 of 1 job plists" in out
    assert f"{tmp_path}: {RENAMED_KEY} in 1 of 2 jobs of the job cache" in out
    assert main([]) == 2
