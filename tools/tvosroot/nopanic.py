"""Rename the ``_PanicOnCrash`` key of the launchd jobs of a root of tvOS.

Apple's launchd gives the jobs that carry ``_PanicOnCrash`` a crash behaviour that the kernel
honours: when such a job has crashed several times in a row, the kernel panics
(``proc_handle_critical_exit()``, ``bsd/kern/kern_exit.c``).  On our root the first is
``watchdogd``, which finds no ``IOWatchdog`` and leaves:

    panic(cpu 0 caller ...):  watchdogd[68] exited -- exit reason namespace 2 subcode 0x5

Ported from dipa-studio/ios-sweet (MIT licence, Copyright (c) 2026 dipa-studio):
``tools/patch-launchd-plist.py`` renames the key in the job cache of launchd,
``System/Library/xpc/launchd.plist``.  When booted with ``launchd_unsecure_cache=1``, launchd
reads that job cache rather than the job plists, so the key is renamed there too (on 2026-12-07,
under QEMU, ``watchdogd`` panicked the kernel on its third crash with the job plists renamed and
the cache not).  Without the unsecure cache, launchd reads the plists of the jobs themselves
("Unable to load cache"), so the key is also renamed in each of them.  A file that does not carry
the key is not touched, and each file keeps its format.

    python -m tools.tvosroot.nopanic ROOT [ROOT ...]

``ROOT`` is the directory of a mounted volume: its ``System/Library/LaunchDaemons``,
``System/Library/LaunchAgents`` and ``System/Library/xpc/launchd.plist`` are read.  Nothing of
Apple's enters the repository: the tool reads and writes the mount only.
"""

from __future__ import annotations

import plistlib
import sys
from collections.abc import Iterator
from pathlib import Path

PANIC_KEY = "_PanicOnCrash"
RENAMED_KEY = "_PanicOnCrasX"
JOB_DIRECTORIES = ("System/Library/LaunchDaemons", "System/Library/LaunchAgents")
JOB_CACHE = "System/Library/xpc/launchd.plist"
JOB_CACHE_SECTIONS = ("LaunchDaemons", "LaunchAgents")


def rename_panic_key(job: dict) -> bool:
    """Rename the key of one job; True when the job carried it."""
    if PANIC_KEY in job:
        job[RENAMED_KEY] = job.pop(PANIC_KEY)
        return True
    return False


def job_plists(root: Path) -> Iterator[Path]:
    """The job plists under ``root``, in order."""
    for directory in JOB_DIRECTORIES:
        base = root / directory
        if base.is_dir():
            yield from sorted(base.glob("*.plist"))


def patch_tree(root: Path) -> tuple[int, int]:
    """Rename the key in every job plist under ``root``: (plists read, plists changed)."""
    read = changed = 0
    for path in job_plists(root):
        data = path.read_bytes()
        try:
            job = plistlib.loads(data)
        except plistlib.InvalidFileException:
            continue
        read += 1
        if not isinstance(job, dict) or not rename_panic_key(job):
            continue
        fmt = plistlib.FMT_BINARY if data.startswith(b"bplist") else plistlib.FMT_XML
        path.write_bytes(plistlib.dumps(job, fmt=fmt))
        changed += 1
    return read, changed


def patch_job_cache(root: Path) -> tuple[int, int]:
    """Rename the key in the launchd job cache under ``root``: (jobs read, jobs changed)."""
    path = root / JOB_CACHE
    if not path.is_file():
        return 0, 0
    data = path.read_bytes()
    try:
        cache = plistlib.loads(data)
    except plistlib.InvalidFileException:
        return 0, 0
    if not isinstance(cache, dict):
        return 0, 0
    read = changed = 0
    for section in JOB_CACHE_SECTIONS:
        jobs = cache.get(section)
        if not isinstance(jobs, dict):
            continue
        for job in jobs.values():
            if not isinstance(job, dict):
                continue
            read += 1
            if rename_panic_key(job):
                changed += 1
    if changed:
        fmt = plistlib.FMT_BINARY if data.startswith(b"bplist") else plistlib.FMT_XML
        path.write_bytes(plistlib.dumps(cache, fmt=fmt))
    return read, changed


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("usage: python -m tools.tvosroot.nopanic ROOT [ROOT ...]", file=sys.stderr)
        return 2
    for name in args:
        root = Path(name)
        read, changed = patch_tree(root)
        print(f"{root}: {RENAMED_KEY} in {changed} of {read} job plists")
        cache_read, cache_changed = patch_job_cache(root)
        print(f"{root}: {RENAMED_KEY} in {cache_changed} of {cache_read} jobs of the job cache")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
