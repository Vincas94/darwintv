"""Check that an image of a root of tvOS holds what its builder says it holds.

``scripts/mktvosroot-display.sh`` calls this on the volume of an image before it is handed over,
with the rules it built by, and its ``-V`` calls it on an image already mounted, read-only if
possible.  The source and the image are walked entry by entry, by path from their roots:

- an entry in both: its kind (directory, file, symlink...), the target of a symlink, its mode and
  its BSD flags less ``UF_COMPRESSED``, which says how a volume stores a file and not what the
  file is;
- an entry of the image that the source has not: said ``extra``, unless it lies under a path the
  builder declares it adds itself (``--added``);
- an entry of the source that the image has not: counted by the rule that leaves it out, and said
  ``missing`` when no rule does.

The expected mode of an entry is that of the first tree that holds it with the same kind among
``--reference`` (the system volume of the IPSW, which keeps the modes a copy may have lost), then
the source.  The exit code is 0 only when nothing differs.

    python3 -m tools.tvosroot.tvosroot_verify [RULES...] SOURCE IMAGE

Each RULE is as the builder applies it; a path is read without its slashes, and covers what lies
under it:

  --exclude /a/b/       a directory left out whole
  --cache /a/b/         a directory copied apart: of what it holds, only ``*.symbols`` is left out
  --prune /a/b/         a directory in which the patterns of --omit apply
  --omit GLOB           a pattern (``fnmatch``) of what is left out under the --prune directories
  --over BYTES          a file over BYTES is left out when it is none of the three below
  --applications /a/b/  a tree where --over does not apply
  --keep /a/b           a path that --over spares
  --added /a/b          a path the builder adds itself

Nothing of Apple's enters the repository: the tool reads two mounts and writes nothing.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import stat
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from tools.tvosroot.tvosroot_display import COMPRESSED, Entry, Tree, expected, is_macho

EXCLUDED = "in an excluded directory"
SYMBOLS = "the symbols of the cache"
OMITTED = "matched by a pattern"
OVER = "over the threshold"

KINDS = {stat.S_IFDIR: "directory", stat.S_IFREG: "file", stat.S_IFLNK: "symlink"}


def kind_name(kind: int) -> str:
    """The name of a kind of entry, for the report."""
    return KINDS.get(kind, "another kind")


def under(rel: str, path: str) -> bool:
    """True when ``rel`` is ``path`` or lies under it; both are read without their slashes."""
    base = path.strip("/")
    if not base:
        return True
    return rel == base or rel.startswith(f"{base}/")


@dataclass(frozen=True)
class Rules:
    """What a builder leaves out, and what it adds, as its options say it."""

    excludes: tuple[str, ...] = ()
    cache: str = ""
    prunes: tuple[str, ...] = ()
    omits: tuple[str, ...] = ()
    over: int = 0
    applications: str = ""
    keep: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    ignored_flags: int = COMPRESSED

    def omitted(self, rel: str) -> bool:
        """True when ``rel``, or a directory above it, matches a pattern under a pruned tree.

        A builder removes a matched directory whole: what it held is left out with it.
        """
        if self.omits and any(under(rel, path) for path in self.prunes):
            parts = rel.split("/")
            for end in range(1, len(parts) + 1):
                prefix = "/".join(parts[:end])
                pruned = any(under(prefix, path) for path in self.prunes)
                matched = any(fnmatch.fnmatchcase(prefix, pattern) for pattern in self.omits)
                if pruned and matched:
                    return True
        return False

    def reason(self, rel: str, entry: Entry, source: Path) -> str | None:
        """Why the builder leaves ``rel`` out of the image, or None when it should be in it.

        ``source`` is the root the builder read: the magic of a file is read there.
        """
        if any(under(rel, path) for path in self.excludes):
            return EXCLUDED
        if self.cache and under(rel, self.cache):
            return SYMBOLS if rel.endswith(".symbols") else None
        if self.omitted(rel):
            return OMITTED
        if self.over and entry.kind == stat.S_IFREG and entry.size > self.over:
            if self.applications and under(rel, self.applications):
                return None
            if any(under(rel, path) for path in self.keep):
                return None
            if is_macho(source / rel):
                return None
            return OVER
        return None


@dataclass
class Report:
    """One line per difference, and what was counted."""

    lines: list[str] = field(default_factory=list)
    in_both: int = 0
    added: int = 0
    left_out: Counter[str] = field(default_factory=Counter)

    @property
    def ok(self) -> bool:
        """True when nothing differs."""
        return not self.lines


def verify(source: Tree, image: Tree, rules: Rules, references: Sequence[Tree] = ()) -> Report:
    """Compare ``image`` with ``source``, entry by entry, under ``rules``."""
    report = Report()
    expected_from = (*references, source)
    for rel, entry in image.entries.items():
        found = source.entries.get(rel)
        if found is None:
            if any(under(rel, path) for path in rules.added):
                report.added += 1
            else:
                report.lines.append(
                    f"extra   /{rel}: in the image, in neither the source nor the added paths"
                )
            continue
        report.in_both += 1
        if found.kind != entry.kind:
            report.lines.append(
                f"kind    /{rel}: {kind_name(entry.kind)} in the image, "
                f"{kind_name(found.kind)} in the source"
            )
            continue
        if entry.kind == stat.S_IFLNK:
            target = os.readlink(image.root / rel)
            wanted = os.readlink(source.root / rel)
            if target != wanted:
                report.lines.append(
                    f"link    /{rel}: {target} in the image, {wanted} in the source"
                )
            continue
        want = expected(expected_from, rel, entry.kind) or found
        if entry.mode != want.mode:
            line = f"mode    /{rel}: {entry.mode:04o} in the image, {want.mode:04o} expected"
            if found.mode != want.mode:
                line += f" (the source has {found.mode:04o})"
            report.lines.append(line)
        if entry.flags & ~rules.ignored_flags != want.flags & ~rules.ignored_flags:
            report.lines.append(
                f"flags   /{rel}: {entry.flags:#06x} in the image, {want.flags:#06x} expected"
            )
    for rel, entry in source.entries.items():
        if rel in image.entries:
            continue
        reason = rules.reason(rel, entry, source.root)
        if reason is None:
            report.lines.append(
                f"missing /{rel}: in the source, not in the image, and no rule leaves it out"
            )
        else:
            report.left_out[reason] += 1
    return report


def make_parser() -> argparse.ArgumentParser:
    """The command line of the tool."""
    parser = argparse.ArgumentParser(
        prog="tools.tvosroot.tvosroot_verify",
        description="Check an image of a root of tvOS against the root, entry by entry.",
    )
    parser.add_argument(
        "-r",
        "--reference",
        action="append",
        default=[],
        type=Path,
        metavar="TREE",
        help="a tree read first for the expected modes, as the system volume of the IPSW",
    )
    parser.add_argument(
        "--exclude", action="append", default=[], metavar="/a/b/", help="a directory left out whole"
    )
    parser.add_argument(
        "--cache",
        default="",
        metavar="/a/b/",
        help="a directory copied apart: only its *.symbols is left out",
    )
    parser.add_argument(
        "--prune", action="append", default=[], metavar="/a/b/", help="a directory of the patterns"
    )
    parser.add_argument(
        "--omit", action="append", default=[], metavar="GLOB", help="a pattern of what is left out"
    )
    parser.add_argument(
        "--over",
        type=int,
        default=0,
        metavar="BYTES",
        help="the size over which a file is left out",
    )
    parser.add_argument(
        "--applications", default="", metavar="/a/b/", help="a tree where --over does not apply"
    )
    parser.add_argument(
        "--keep", action="append", default=[], metavar="/a/b", help="a path that --over spares"
    )
    parser.add_argument(
        "--added", action="append", default=[], metavar="/a/b", help="a path the builder adds"
    )
    parser.add_argument("source", type=Path, help="the mount the builder read")
    parser.add_argument("image", type=Path, help="the mount of the image")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    rules = Rules(
        excludes=tuple(args.exclude),
        cache=args.cache,
        prunes=tuple(args.prune),
        omits=tuple(args.omit),
        over=args.over,
        applications=args.applications,
        keep=tuple(args.keep),
        added=tuple(args.added),
    )
    try:
        source = Tree(args.source)
        image = Tree(args.image)
        references = [Tree(path) for path in args.reference]
    except OSError as exc:
        print(f"tools.tvosroot.tvosroot_verify: {exc}", file=sys.stderr)
        return 2
    report = verify(source, image, rules, references)
    for line in report.lines:
        print(line)
    print(
        f"{len(image.entries)} entries in the image, {len(source.entries)} in the source: "
        f"{report.in_both} in both, {report.added} under the added paths of the image"
    )
    left_out = sum(report.left_out.values())
    by_rule = ", ".join(f"{count} {reason}" for reason, count in sorted(report.left_out.items()))
    print(f"{left_out} entries of the source are not in the image: {by_rule or 'none by rule'}")
    print(f"{len(report.lines)} difference(s)")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
