"""Give back to an image of tvOS the modes that its copy lost.

``scripts/mktvosroot-display.sh`` copies a root in two steps: ``rsync -a`` into a staging
directory, then ``ditto --hfsCompression`` onto the volume of the image.  The first carries the
permission bits whole.  The second, run by a plain user, drops the set-user-ID, the set-group-ID
and the sticky bit of every entry it creates: ``/private/var/tmp`` comes out ``0755`` where the
root had it ``1755``, and ``tccd``, which runs as ``mobile``, dies on it (docs/facts.md, "Why
``tccd`` dies").

A root copied without the modes has lost more before that: the write bits of the group and of
the others, taken by the umask of the Mac at the creation (``/private/var/tmp`` is ``1777`` on the
system volume of the IPSW and ``1755`` on such a root; ``/private/var/run``, ``0775`` and
``0755``).

So, once the volume holds everything, the builder gives every entry the mode of the first of the
trees named that holds the same path with the same kind of entry: the system volume of the IPSW
where it has the entry, then the root the builder read.  A symlink is left alone: it has no mode
of its own to keep.  So is an entry that no tree holds, or that a tree holds with another kind.
The BSD flags are not touched: the system volume carries none but the mark of its own compression
(``UF_COMPRESSED``), and the flags of the image are those the builder sets.

    python3 -m tools.tvosroot.tvosroot_display VOLUME TREE [TREE ...]

VOLUME is the mount of the image and each TREE a mount, both read-only for the trees.  Nothing of
Apple's enters the repository: the tool reads the trees and writes the mount only.
"""

from __future__ import annotations

import os
import stat
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

PERMISSIONS = 0o7777
"""The bits of ``st_mode`` that are a mode: rwx of user, group and other, and the three special."""

COMPRESSED = 0x000020
"""``UF_COMPRESSED`` of ``<sys/stat.h>``: the file is stored compressed on its volume."""

MACHO_MAGICS = frozenset(
    bytes.fromhex(magic)
    for magic in ("cffaedfe", "feedfacf", "cefaedfe", "feedface", "cafebabe", "bebafeca")
)
"""The first four bytes of a Mach-O, thin or fat, of either byte order (``mach-o/loader.h``)."""


def is_macho(path: Path) -> bool:
    """True when ``path`` begins with the magic of a Mach-O."""
    with open(path, "rb") as filed:
        return filed.read(4) in MACHO_MAGICS


@dataclass(frozen=True)
class Entry:
    """What is compared of one entry: its kind, its permission bits, its flags and its size."""

    kind: int
    mode: int
    flags: int
    size: int


def entry_of(st: os.stat_result) -> Entry:
    """The entry read of one ``lstat``; a system without BSD flags has none."""
    return Entry(
        kind=stat.S_IFMT(st.st_mode),
        mode=st.st_mode & PERMISSIONS,
        flags=getattr(st, "st_flags", 0),
        size=st.st_size,
    )


def walk(root: Path) -> Iterator[tuple[str, os.stat_result]]:
    """The entries of a tree by their path from its root, the root first (``""``) and a directory
    before what it holds; a symlink is an entry, never followed."""
    yield "", os.lstat(root)
    stack = [("", os.scandir(root))]
    while stack:
        prefix, entries = stack[-1]
        for item in entries:
            st = item.stat(follow_symlinks=False)
            rel = f"{prefix}/{item.name}" if prefix else item.name
            yield rel, st
            if stat.S_ISDIR(st.st_mode):
                stack.append((rel, os.scandir(item.path)))
                break
        else:
            stack.pop()[1].close()


class Tree:
    """The entries under a root, read once, by their path from it; the root is ``""``."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.entries = {rel: entry_of(st) for rel, st in walk(root)}

    def holds(self, rel: str, kind: int) -> Entry | None:
        """The entry at ``rel`` when its kind is ``kind``, else None."""
        found = self.entries.get(rel)
        if found is not None and found.kind == kind:
            return found
        return None


def expected(references: Sequence[Tree], rel: str, kind: int) -> Entry | None:
    """The entry of the first tree that holds ``rel`` with the kind ``kind``, else None."""
    for tree in references:
        found = tree.holds(rel, kind)
        if found is not None:
            return found
    return None


@dataclass
class Remodes:
    """What one pass counted, and the entries it could not change."""

    changed: int = 0
    kept: int = 0
    links: int = 0
    other_kind: int = 0
    without: int = 0
    refused: list[str] = field(default_factory=list)


def remodes(target: Path, references: Sequence[Tree]) -> Remodes:
    """Give every entry of ``target`` the mode that the first of ``references`` holds for it.

    A directory comes after what it holds, so that its new mode cannot lock the pass out.
    """
    if not references:
        raise ValueError("no tree to take the modes from")
    counts = Remodes()
    tree = Tree(target)
    for rel, entry in reversed(tree.entries.items()):
        if entry.kind == stat.S_IFLNK:
            counts.links += 1
            continue
        held = [reference.entries.get(rel) for reference in references]
        found = next((one for one in held if one is not None and one.kind == entry.kind), None)
        if found is None:
            if any(one is not None for one in held):
                counts.other_kind += 1
            else:
                counts.without += 1
            continue
        if entry.mode == found.mode:
            counts.kept += 1
            continue
        try:
            os.chmod(target if not rel else target / rel, found.mode)
        except OSError:
            counts.refused.append(rel)
            continue
        counts.changed += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2:
        print(
            "usage: python3 -m tools.tvosroot.tvosroot_display VOLUME TREE [TREE ...]",
            file=sys.stderr,
        )
        return 2
    try:
        counts = remodes(Path(args[0]), [Tree(Path(arg)) for arg in args[1:]])
    except OSError as exc:
        print(f"tools.tvosroot.tvosroot_display: {exc}", file=sys.stderr)
        return 2
    where = " ".join(args[1:])
    print(
        f"the modes, taken from {where}: {counts.changed} entry changed, "
        f"{counts.kept} already as expected, {counts.links} symlink(s) without a mode, "
        f"{counts.without} held by no tree, {counts.other_kind} held with another kind"
    )
    for rel in counts.refused:
        print(f"the mode of /{rel} could not be set", file=sys.stderr)
    return 1 if counts.refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
