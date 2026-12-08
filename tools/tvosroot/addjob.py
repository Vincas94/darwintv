"""Add, replace, or remove one launchd job in the job cache of a tvOS root.

When tvOS boots with ``launchd_unsecure_cache=1``, ``launchd`` reads its jobs from the job cache
``System/Library/xpc/launchd.plist`` rather than from the individual plists in
``System/Library/LaunchDaemons``.  This tool edits the ``LaunchDaemons`` dictionary of that cache
so a DarwinTV daemon can run at boot without touching Apple's job plists.

    python -m tools.tvosroot.addjob ROOT --label LABEL --program PATH [--arg A ...]
                                    [--remove] [--dry-run]

The cache is rewritten in place (keeping its inode, HFS+ catalog record and owner) and in the
format found (binary or XML).  Before the first change, a byte-for-byte copy of the original cache
is saved beside it as ``launchd.plist.dtv-orig`` (only if that backup does not already exist).
"""

from __future__ import annotations

import plistlib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.tvosroot.nopanic import JOB_CACHE

DAEMONS_SECTION = "LaunchDaemons"
DEFAULT_KEY_PREFIX = "/System/Library/LaunchDaemons/"
DEFAULT_KEY_SUFFIX = ".plist"
BACKUP_SUFFIX = ".dtv-orig"
LABEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class RefusalError(Exception):
    """Input or target cache failed a safety precondition (exit 2)."""


@dataclass(frozen=True)
class CacheEdit:
    """Result of inspecting or editing a launchd job cache."""

    changed: bool
    action: str
    key: str
    cache_path: Path
    backup_path: Path | None
    fmt: plistlib.PlistFormat
    dry_run: bool


def validate_label(label: str) -> None:
    """Validate that ``label`` only uses ``[A-Za-z0-9._-]``."""
    if not label or not LABEL_RE.fullmatch(label):
        raise RefusalError(f"invalid label {label!r}: must match [A-Za-z0-9._-]+")


def validate_program(program: str) -> None:
    """Validate that ``program`` is an absolute POSIX path."""
    if not program or not program.startswith("/"):
        raise RefusalError(f"invalid program path {program!r}: must be absolute")


def _daemons_section(cache: dict[str, Any]) -> dict[str, Any]:
    """Return the ``LaunchDaemons`` dictionary from ``cache`` or refuse."""
    if not isinstance(cache, dict):
        raise RefusalError("job cache root is not a dictionary")
    daemons = cache.get(DAEMONS_SECTION)
    if not isinstance(daemons, dict):
        raise RefusalError(f"job cache is missing dictionary section {DAEMONS_SECTION!r}")
    return daemons


def job_key(daemons: dict[str, Any], label: str) -> str:
    """Determine the dictionary key for ``label`` matching existing keys in ``daemons``.

    If a job with ``Label == label`` already exists, return its key.  Otherwise match the prefix
    and ``.plist`` suffix form used by existing job entries, defaulting to
    ``/System/Library/LaunchDaemons/<label>.plist``.
    """
    dict_keys: list[str] = []
    for key, value in daemons.items():
        if not isinstance(key, str) or not isinstance(value, dict):
            continue
        if value.get("Label") == label:
            return key
        dict_keys.append(key)

    plist_keys = [key for key in dict_keys if key.endswith(DEFAULT_KEY_SUFFIX)]
    if plist_keys:
        if any(key.startswith(DEFAULT_KEY_PREFIX) for key in plist_keys):
            return f"{DEFAULT_KEY_PREFIX}{label}{DEFAULT_KEY_SUFFIX}"
        for key in plist_keys:
            if "/" in key:
                prefix = key.rsplit("/", 1)[0] + "/"
                return f"{prefix}{label}{DEFAULT_KEY_SUFFIX}"
        return f"{label}{DEFAULT_KEY_SUFFIX}"

    if dict_keys:
        for key in dict_keys:
            if "/" in key:
                prefix = key.rsplit("/", 1)[0] + "/"
                return f"{prefix}{label}"
        return label

    return f"{DEFAULT_KEY_PREFIX}{label}{DEFAULT_KEY_SUFFIX}"


def build_job(label: str, program: str, args: Sequence[str] = ()) -> dict[str, Any]:
    """Construct the launchd job dictionary for a one-shot boot daemon."""
    validate_label(label)
    validate_program(program)
    return {
        "Label": label,
        "ProgramArguments": [program, *args],
        "RunAtLoad": True,
        "KeepAlive": False,
        "UserName": "root",
        "POSIXSpawnType": "Interactive",
        # A daemon's output goes nowhere by default: the console of the kernel
        # is the serial line of the bench, where the run is read.
        "StandardOutPath": "/dev/console",
        "StandardErrorPath": "/dev/console",
    }


def add_job(
    cache: dict[str, Any],
    label: str,
    program: str,
    args: Sequence[str] = (),
) -> bool:
    """Add or replace a daemon job in ``cache``; return True if ``cache`` changed."""
    job = build_job(label, program, args)
    daemons = _daemons_section(cache)
    key = job_key(daemons, label)
    if daemons.get(key) == job:
        return False
    daemons[key] = job
    return True


def remove_job(cache: dict[str, Any], label: str) -> bool:
    """Remove the daemon job ``label`` from ``cache``; return True if it was present."""
    validate_label(label)
    daemons = _daemons_section(cache)
    key = job_key(daemons, label)
    if key not in daemons:
        return False
    del daemons[key]
    return True


def edit_job_cache(
    root: Path,
    label: str,
    program: str | None = None,
    args: Sequence[str] = (),
    *,
    remove: bool = False,
    dry_run: bool = False,
) -> CacheEdit:
    """Edit ``ROOT/System/Library/xpc/launchd.plist`` in place, keeping a one-time backup."""
    validate_label(label)
    if not remove:
        if program is None:
            raise RefusalError("--program is required unless --remove is given")
        validate_program(program)
    elif program is not None:
        validate_program(program)

    cache_path = root / JOB_CACHE
    if not cache_path.is_file():
        raise RefusalError(f"{cache_path}: job cache not found")

    raw = cache_path.read_bytes()
    cache = plistlib.loads(raw)
    daemons = _daemons_section(cache)
    fmt = plistlib.FMT_BINARY if raw.startswith(b"bplist") else plistlib.FMT_XML
    key = job_key(daemons, label)
    existed = key in daemons

    if remove:
        changed = remove_job(cache, label)
        action = "removed" if changed else "absent"
    else:
        assert program is not None
        changed = add_job(cache, label, program, args)
        if not changed:
            action = "unchanged"
        elif existed:
            action = "replaced"
        else:
            action = "added"

    backup_created_path: Path | None = None
    if changed and not dry_run:
        backup_path = cache_path.with_name(f"{cache_path.name}{BACKUP_SUFFIX}")
        if not backup_path.exists():
            backup_path.write_bytes(raw)
            backup_created_path = backup_path
        encoded = plistlib.dumps(cache, fmt=fmt)
        with cache_path.open("r+b") as handle:
            handle.write(encoded)
            handle.truncate()
            handle.flush()

    return CacheEdit(
        changed=changed,
        action=action,
        key=key,
        cache_path=cache_path,
        backup_path=backup_created_path,
        fmt=fmt,
        dry_run=dry_run,
    )


def _usage() -> str:
    return (
        "usage: python -m tools.tvosroot.addjob ROOT --label LABEL "
        "[--program PATH] [--arg A ...] [--remove] [--dry-run]"
    )


def _parse_args(
    argv: Sequence[str],
) -> tuple[Path, str, str | None, list[str], bool, bool] | int:
    """Parse CLI arguments; return parsed tuple, 0 for ``--help``, or 2 on usage error."""
    args = list(argv)
    positional: list[str] = []
    label: str | None = None
    program: str | None = None
    program_args: list[str] = []
    remove = False
    dry_run = False

    while args:
        token = args.pop(0)
        if token in ("-h", "--help"):
            print(_usage())
            return 0
        if token == "--label":
            if not args:
                print(_usage(), file=sys.stderr)
                return 2
            label = args.pop(0)
        elif token.startswith("--label="):
            label = token.split("=", 1)[1]
        elif token == "--program":
            if not args:
                print(_usage(), file=sys.stderr)
                return 2
            program = args.pop(0)
        elif token.startswith("--program="):
            program = token.split("=", 1)[1]
        elif token == "--arg":
            if not args:
                print(_usage(), file=sys.stderr)
                return 2
            program_args.append(args.pop(0))
        elif token.startswith("--arg="):
            program_args.append(token.split("=", 1)[1])
        elif token == "--remove":
            remove = True
        elif token == "--dry-run":
            dry_run = True
        elif token.startswith("-"):
            print(f"addjob: unknown option {token}", file=sys.stderr)
            print(_usage(), file=sys.stderr)
            return 2
        else:
            positional.append(token)

    if len(positional) != 1 or label is None or (not remove and program is None):
        print(_usage(), file=sys.stderr)
        return 2

    return Path(positional[0]), label, program, program_args, remove, dry_run


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for editing a tvOS launchd job cache."""
    parsed = _parse_args(sys.argv[1:] if argv is None else argv)
    if isinstance(parsed, int):
        return parsed
    root, label, program, program_args, remove, dry_run = parsed

    try:
        result = edit_job_cache(
            root,
            label,
            program=program,
            args=program_args,
            remove=remove,
            dry_run=dry_run,
        )
    except RefusalError as error:
        print(f"addjob: {error}", file=sys.stderr)
        return 2
    except (OSError, plistlib.InvalidFileException) as error:
        print(f"addjob: {error}", file=sys.stderr)
        return 1

    fmt_name = "binary" if result.fmt == plistlib.FMT_BINARY else "xml"
    prefix = "[dry-run] " if result.dry_run else ""
    if result.action == "absent":
        print(f"{prefix}{result.cache_path}: {result.key} not present (no change)")
    elif result.action == "unchanged":
        print(f"{prefix}{result.cache_path}: {result.key} already up to date (no change)")
    elif result.dry_run:
        verb = {"added": "add", "replaced": "replace", "removed": "remove"}[result.action]
        print(f"{prefix}{result.cache_path}: would {verb} {result.key} ({fmt_name})")
    else:
        backup_note = f"; backup saved at {result.backup_path}" if result.backup_path else ""
        print(f"{result.cache_path}: {result.action} {result.key} ({fmt_name}){backup_note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
