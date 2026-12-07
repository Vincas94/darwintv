"""A stub of a subcache of a split dyld cache, for a root that must stay small.

The cache of dyld of tvOS 16.6 is split in subcaches, and dyld refuses the whole cache when
one of them is missing or does not have its size.  A stub keeps the size: the first 224 KiB of
the original (the header of the subcache and the table of the images it holds, which dyld reads
to find them), the ranges asked for (the text of dyld itself, an image of the cache in ``.23``),
and the code signature, each at its place;
zeros between.  Stored compressed on the volume (``ditto --hfsCompression``), a stub of zeros
takes about 1.5 % of its size.

    python -m tools.tvosroot.dyldstub SOURCE TARGET [--keep OFFSET:LENGTH ...]

The layout read is that of ``dyld_cache_header`` (dyld's ``dyld_cache_format.h``): the offset
and the size of the code signature are two little-endian 64-bit words at 0x28.  TARGET is
written sparse: no hole of the stub takes room on the volume that holds it.  Nothing of Apple's
enters the repository: the tool reads a root outside it and writes beside it.
"""

from __future__ import annotations

import struct
import sys
from collections.abc import Sequence
from pathlib import Path

HEAD_BYTES = 0x38000
SIGNATURE_FIELDS = 0x28
CHUNK_BYTES = 1 << 20


class StubError(Exception):
    """The source is not a subcache, or a range asked for is impossible."""


def kept_ranges(
    size: int, signature: tuple[int, int], keeps: Sequence[tuple[int, int]]
) -> list[tuple[int, int]]:
    """The ranges of the original that a stub keeps, in order: (offset, length)."""
    ranges = [(0, min(HEAD_BYTES, size))]
    sig_offset, sig_length = signature
    if sig_length:
        ranges.append((sig_offset, sig_length))
    ranges.extend(keeps)
    for offset, length in ranges:
        if offset < 0 or length < 0 or offset > size or length > size - offset:
            raise StubError(f"range {offset:#x}+{length:#x} is outside a file of {size:#x} bytes")
    ranges.sort()
    for (before, length), (after, _) in zip(ranges, ranges[1:], strict=False):
        if before + length > after:
            raise StubError(f"range {after:#x} overlaps the one at {before:#x}")
    return ranges


def make_stub(source: Path, target: Path, keeps: Sequence[tuple[int, int]]) -> int:
    """Write the stub of ``source`` to ``target``; the bytes the stub keeps."""
    size = source.stat().st_size
    with source.open("rb") as src:
        head = src.read(HEAD_BYTES)
        if len(head) < SIGNATURE_FIELDS + 16:
            raise StubError(f"{source}: {size} bytes, too short for a dyld cache header")
        signature = struct.unpack_from("<QQ", head, SIGNATURE_FIELDS)
        ranges = kept_ranges(size, signature, keeps)
        written = 0
        with target.open("wb") as dst:
            for offset, length in ranges:
                if not length:
                    continue
                src.seek(offset)
                dst.seek(offset)
                left = length
                while left:
                    chunk = src.read(min(CHUNK_BYTES, left))
                    if not chunk:
                        raise StubError(f"{source}: shorter than its size past {offset:#x}")
                    dst.write(chunk)
                    left -= len(chunk)
                written += length
            dst.truncate(size)
    return written


def parse_keep(text: str) -> tuple[int, int]:
    """``OFFSET:LENGTH``, two numbers Python reads (decimal or 0x...)."""
    offset, separator, length = text.partition(":")
    if not separator:
        raise StubError(f"--keep {text}: OFFSET:LENGTH expected")
    try:
        return int(offset, 0), int(length, 0)
    except ValueError as error:
        raise StubError(f"--keep {text}: OFFSET:LENGTH expected") from error


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    keeps: list[tuple[int, int]] = []
    positional: list[str] = []
    while args:
        arg = args.pop(0)
        if arg == "--keep":
            if not args:
                print("dyldstub: --keep wants OFFSET:LENGTH", file=sys.stderr)
                return 2
            keeps.append(parse_keep(args.pop(0)))
        else:
            positional.append(arg)
    if len(positional) != 2:
        print(
            "usage: python -m tools.tvosroot.dyldstub SOURCE TARGET [--keep OFFSET:LENGTH ...]",
            file=sys.stderr,
        )
        return 2
    source, target = (Path(name) for name in positional)
    try:
        written = make_stub(source, target, keeps)
    except (OSError, StubError) as error:
        print(f"dyldstub: {error}", file=sys.stderr)
        return 1
    print(f"{target}: {source.stat().st_size} bytes, {written} kept ({len(keeps)} range(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
