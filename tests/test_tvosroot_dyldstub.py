import struct
from pathlib import Path

import pytest

from tools.tvosroot.dyldstub import (
    HEAD_BYTES,
    StubError,
    kept_ranges,
    main,
    make_stub,
    parse_keep,
)

SIZE = 0x40000
SIGNATURE = (0x3F000, 0x1000)
KEPT = (0x39000, 0x1000)


def _subcache(path: Path) -> bytes:
    """A file with the shape of a subcache: a header, a signature where it says."""
    data = bytes((index * 7 + 3) & 0xFF for index in range(SIZE))
    data = data[:HEAD_BYTES] + bytes(index & 0xFF for index in range(SIGNATURE[0] - HEAD_BYTES))
    data = data[: SIGNATURE[0]] + b"SIG" * (SIGNATURE[1] // 3) + b"X"
    data = bytearray(data)
    struct.pack_into("<QQ", data, 0x28, *SIGNATURE)
    return bytes(data)


def test_stub_keeps_the_head_the_range_and_the_signature(tmp_path: Path) -> None:
    source = tmp_path / "dyld_shared_cache_arm64.23"
    target = tmp_path / "stub"
    original = _subcache(source)
    source.write_bytes(original)

    written = make_stub(source, target, [KEPT])

    assert written == HEAD_BYTES + KEPT[1] + SIGNATURE[1]
    stub = target.read_bytes()
    assert len(stub) == SIZE
    assert stub[:HEAD_BYTES] == original[:HEAD_BYTES]
    assert stub[HEAD_BYTES : KEPT[0]] == bytes(KEPT[0] - HEAD_BYTES)
    assert stub[KEPT[0] : sum(KEPT)] == original[KEPT[0] : sum(KEPT)]
    assert stub[sum(KEPT) : SIGNATURE[0]] == bytes(SIGNATURE[0] - sum(KEPT))
    assert stub[SIGNATURE[0] :] == original[SIGNATURE[0] :]


def test_stub_without_a_range_is_the_head_and_the_signature(tmp_path: Path) -> None:
    source = tmp_path / "sub"
    target = tmp_path / "stub"
    original = _subcache(source)
    source.write_bytes(original)

    make_stub(source, target, [])

    stub = target.read_bytes()
    assert len(stub) == SIZE
    assert stub[:HEAD_BYTES] == original[:HEAD_BYTES]
    assert stub[HEAD_BYTES : SIGNATURE[0]] == bytes(SIGNATURE[0] - HEAD_BYTES)
    assert stub[SIGNATURE[0] :] == original[SIGNATURE[0] :]


def test_ranges_outside_the_file_or_overlapping_are_refused() -> None:
    assert kept_ranges(SIZE, SIGNATURE, [KEPT]) == [
        (0, HEAD_BYTES),
        KEPT,
        SIGNATURE,
    ]
    with pytest.raises(StubError, match="outside"):
        kept_ranges(SIZE, SIGNATURE, [(SIZE - 16, 32)])
    with pytest.raises(StubError, match="outside"):
        kept_ranges(SIZE, (SIZE - 16, 0x1000), [])
    with pytest.raises(StubError, match="overlaps"):
        kept_ranges(SIZE, SIGNATURE, [(0x3000, 0x2000)])
    with pytest.raises(StubError, match="overlaps"):
        kept_ranges(SIZE, SIGNATURE, [(0x17000, 0x2000)])


def test_a_file_too_short_for_a_header_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "short"
    source.write_bytes(b"dyld_v1  arm64" + bytes(16))

    with pytest.raises(StubError, match="too short"):
        make_stub(source, tmp_path / "stub", [])


def test_the_command_line_and_its_numbers(tmp_path: Path) -> None:
    source = tmp_path / "sub"
    target = tmp_path / "stub"
    original = _subcache(source)
    source.write_bytes(original)

    assert parse_keep("233472:4096") == KEPT
    with pytest.raises(StubError, match="OFFSET:LENGTH"):
        parse_keep("0x10000")
    assert main([str(source), str(target), "--keep", "0x39000:0x1000"]) == 0
    assert target.stat().st_size == SIZE
    assert main([str(source), str(target), "--keep", "0x39000:1", "--keep"]) == 2
    assert main([str(source)]) == 2
    assert main([str(source), str(target), "--keep", "0x400000:1"]) == 1
