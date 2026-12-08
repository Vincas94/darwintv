import hashlib
import os
import shutil
import stat
import struct
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from tools.tvosroot.hfsowners import (
    JOURNAL_ENDIAN,
    JOURNAL_MAGIC,
    PRIVATE_HARDLINK_FOLDERS,
    RECORD_FILE,
    RECORD_FOLDER,
    SECTOR_SIZE,
    VOLUME_HEADER_OFFSET,
    VOLUME_UNMOUNTED_BIT,
    CatalogRecord,
    HfsError,
    apply,
    iter_entries,
    main,
    plan,
    read_catalog,
    reference_owner_of,
)

CREATED_DIRS = (
    "private",
    "private/var",
    "private/var/mobile",
    "private/var/mobile/Library",
)
CREATED_FILES = {
    "private/var/mobile/Library/note.txt": "hello tvos\n",
    "private/var/mobile/Library/a:b.txt": "colon name\n",
}
CREATED_SYMLINK = ("var", "private/var")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_hdiutil(*args: str) -> None:
    subprocess.run(["hdiutil", *args], check=True, capture_output=True, text=True)


def _detach(mountpoint: Path) -> None:
    res = subprocess.run(
        ["hdiutil", "detach", str(mountpoint)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        subprocess.run(
            ["hdiutil", "detach", "-force", str(mountpoint)],
            check=True,
            capture_output=True,
            text=True,
        )


@pytest.fixture(scope="module")
def base_image(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    if shutil.which("hdiutil") is None:
        pytest.skip("hdiutil is not available")
    work = tmp_path_factory.mktemp("hfsowners")
    dmg = work / "t.dmg"
    mnt = work / "mnt"
    mnt.mkdir()

    _run_hdiutil(
        "create",
        "-size",
        "16m",
        "-layout",
        "NONE",
        "-fs",
        "Case-sensitive Journaled HFS+",
        "-volname",
        "T",
        "-o",
        str(dmg),
    )
    _run_hdiutil("attach", "-nobrowse", "-mountpoint", str(mnt), str(dmg))
    try:
        for rel_dir in CREATED_DIRS:
            (mnt / rel_dir).mkdir(parents=True, exist_ok=True)
        for rel_file, content in CREATED_FILES.items():
            (mnt / rel_file).write_text(content)
        link_name, link_target = CREATED_SYMLINK
        (mnt / link_name).symlink_to(link_target)
    finally:
        _run_hdiutil("detach", str(mnt))

    yield dmg


def _copy_image(base_image: Path, tmp_path: Path, name: str = "t.dmg") -> Path:
    copy = tmp_path / name
    shutil.copyfile(base_image, copy)
    return copy


def _physical_offset(image_path: Path, node: int, offset_in_node: int) -> int:
    catalog = read_catalog(image_path)
    logical = node * catalog.node_size + offset_in_node
    cursor = 0
    for ext in catalog.header.catalog_extents:
        ext_bytes = ext.block_count * catalog.header.block_size
        if logical < cursor + ext_bytes:
            return ext.start_block * catalog.header.block_size + (logical - cursor)
        cursor += ext_bytes
    raise AssertionError(f"logical offset {logical} out of catalog extents")


def test_read_catalog_lists_created_entries_and_owners(base_image: Path) -> None:
    catalog = read_catalog(base_image)
    records = {rec.relpath: rec for rec in iter_entries(catalog)}

    assert "" in records
    assert records[""].record_type == RECORD_FOLDER
    for rel_dir in CREATED_DIRS:
        assert rel_dir in records
        assert records[rel_dir].record_type == RECORD_FOLDER
    for rel_file in CREATED_FILES:
        assert rel_file in records
        assert records[rel_file].record_type == RECORD_FILE
    link_name, _ = CREATED_SYMLINK
    assert link_name in records
    assert records[link_name].record_type == RECORD_FILE
    assert stat.S_ISLNK(records[link_name].mode)

    expected_uids = {501, os.getuid()}
    for rel in ("", *CREATED_DIRS, *CREATED_FILES, link_name):
        assert records[rel].owner_id in expected_uids


def test_dry_run_leaves_image_unchanged(
    base_image: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    image = _copy_image(base_image, tmp_path)
    before_hash = _sha256(image)

    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "private/var/mobile").mkdir(parents=True)

    rc = main(["--reference", str(ref), str(image)])
    assert rc == 0
    out = capsys.readouterr().out
    assert f"{image}:" in out
    assert "found in the reference" in out
    assert "owners to change" in out
    assert _sha256(image) == before_hash

    catalog = read_catalog(image)
    changes = plan(iter_entries(catalog), {"": (0, 0), "private/var/mobile": (501, 501)}.get)
    assert changes
    assert _sha256(image) == before_hash


def test_plan_and_apply_rewrites_only_owner_and_group(
    base_image: Path,
    tmp_path: Path,
) -> None:
    image = _copy_image(base_image, tmp_path)
    before_bytes = image.read_bytes()
    before_catalog = read_catalog(image)
    before_records = {rec.relpath: rec for rec in iter_entries(before_catalog)}

    owners: dict[str, tuple[int, int]] = {
        "": (0, 0),
        "private/var/mobile": (501, 501),
        "private/var/mobile/Library/a:b.txt": (262, 262),
    }

    changes = plan(iter_entries(before_catalog), owners.get)
    assert changes

    changed_offsets: set[int] = set()
    for change in changes:
        phys = _physical_offset(image, change.record.node, change.record.owner_offset)
        changed_offsets.update(range(phys, phys + 8))

    applied = apply(image, changes)
    assert applied == len(changes)

    after_bytes = image.read_bytes()
    assert len(after_bytes) == len(before_bytes)
    diff_positions = {
        idx for idx, (a, b) in enumerate(zip(before_bytes, after_bytes, strict=True)) if a != b
    }
    assert diff_positions <= changed_offsets
    assert diff_positions

    after_catalog = read_catalog(image)
    after_records = {rec.relpath: rec for rec in iter_entries(after_catalog)}
    assert set(after_records) == set(before_records)

    assert (after_records[""].owner_id, after_records[""].group_id) == (0, 0)
    assert (after_records["private"].owner_id, after_records["private"].group_id) == (0, 0)
    assert (after_records["private/var"].owner_id, after_records["private/var"].group_id) == (0, 0)
    assert (after_records["var"].owner_id, after_records["var"].group_id) == (0, 0)
    assert (
        after_records["private/var/mobile"].owner_id,
        after_records["private/var/mobile"].group_id,
    ) == (501, 501)
    # Absent from owners dict -> inherits nearest ancestor private/var/mobile (501:501).
    assert (
        after_records["private/var/mobile/Library"].owner_id,
        after_records["private/var/mobile/Library"].group_id,
    ) == (501, 501)
    assert (
        after_records["private/var/mobile/Library/note.txt"].owner_id,
        after_records["private/var/mobile/Library/note.txt"].group_id,
    ) == (501, 501)
    # Explicit override under an absent parent directory.
    assert (
        after_records["private/var/mobile/Library/a:b.txt"].owner_id,
        after_records["private/var/mobile/Library/a:b.txt"].group_id,
    ) == (262, 262)

    for rel, before in before_records.items():
        after = after_records[rel]
        assert after.record_type == before.record_type
        assert after.cnid == before.cnid
        assert after.parent_id == before.parent_id
        assert after.mode == before.mode
        assert after.node == before.node
        assert after.owner_offset == before.owner_offset

    # Re-planning against the same owners is empty and applying does nothing.
    second_plan = plan(iter_entries(after_catalog), owners.get)
    assert second_plan == []
    after_first_hash = _sha256(image)
    assert apply(image, second_plan) == 0
    assert _sha256(image) == after_first_hash


def test_applied_image_still_mounts_readonly_and_reads_files(
    base_image: Path,
    tmp_path: Path,
) -> None:
    image = _copy_image(base_image, tmp_path)
    catalog = read_catalog(image)
    changes = plan(
        iter_entries(catalog),
        {"": (0, 0), "private/var/mobile": (501, 501)}.get,
    )
    apply(image, changes)

    mnt = tmp_path / "ro_mnt"
    mnt.mkdir()
    _run_hdiutil("attach", "-readonly", "-nobrowse", "-mountpoint", str(mnt), str(image))
    try:
        for rel_file, expected_text in CREATED_FILES.items():
            assert (mnt / rel_file).read_text() == expected_text
        link_name, link_target = CREATED_SYMLINK
        assert os.readlink(mnt / link_name) == link_target
    finally:
        _detach(mnt)


def test_refuses_non_hfs_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "not_hfs.img"
    bad.write_bytes(b"\0" * 4096)

    with pytest.raises(HfsError, match="not an HFS\\+ or HFSX"):
        read_catalog(bad)

    ref = tmp_path / "ref"
    ref.mkdir()
    assert main(["--reference", str(ref), str(bad)]) == 2
    assert "not an HFS+ or HFSX" in capsys.readouterr().err


def test_refuses_volume_without_unmounted_bit(
    base_image: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dirty = _copy_image(base_image, tmp_path, "dirty.dmg")
    raw = bytearray(dirty.read_bytes())
    attrs = struct.unpack_from(">I", raw, VOLUME_HEADER_OFFSET + 4)[0]
    struct.pack_into(">I", raw, VOLUME_HEADER_OFFSET + 4, attrs & ~VOLUME_UNMOUNTED_BIT)
    dirty.write_bytes(raw)

    with pytest.raises(HfsError, match="mount and unmount it cleanly first"):
        read_catalog(dirty)

    ref = tmp_path / "ref"
    ref.mkdir()
    assert main(["--reference", str(ref), str(dirty)]) == 2
    assert "mount and unmount it cleanly first" in capsys.readouterr().err


def test_refuses_non_empty_journal(base_image: Path, tmp_path: Path) -> None:
    dirty = _copy_image(base_image, tmp_path, "nonempty_journal.dmg")
    catalog = read_catalog(dirty)
    header = catalog.header
    raw = bytearray(dirty.read_bytes())

    jib_off = header.journal_info_block * header.block_size
    journal_off = struct.unpack_from(">Q", raw, jib_off + 36)[0]
    if struct.unpack_from(">II", raw, journal_off) == (JOURNAL_MAGIC, JOURNAL_ENDIAN):
        endian = ">"
    else:
        assert struct.unpack_from("<II", raw, journal_off) == (JOURNAL_MAGIC, JOURNAL_ENDIAN)
        endian = "<"
    start, _end = struct.unpack_from(f"{endian}QQ", raw, journal_off + 8)
    struct.pack_into(f"{endian}Q", raw, journal_off + 16, start + 4096)
    dirty.write_bytes(raw)

    with pytest.raises(HfsError, match="journal is not empty"):
        read_catalog(dirty)


def test_refuses_catalog_needing_overflow_extent(base_image: Path, tmp_path: Path) -> None:
    overflow = _copy_image(base_image, tmp_path, "overflow.dmg")
    catalog = read_catalog(overflow)
    header = catalog.header
    covered = sum(ext.block_count for ext in header.catalog_extents) * header.block_size
    raw = bytearray(overflow.read_bytes())
    struct.pack_into(">Q", raw, VOLUME_HEADER_OFFSET + 272, covered + header.block_size)
    overflow.write_bytes(raw)

    with pytest.raises(HfsError, match="overflow extent"):
        read_catalog(overflow)


def test_plan_rules_for_private_hardlinks_and_unresolved_fallback() -> None:
    def rec(relpath: str, uid: int = 501, gid: int = 20) -> CatalogRecord:
        return CatalogRecord(
            relpath=relpath,
            record_type=RECORD_FILE,
            cnid=100,
            parent_id=2,
            owner_id=uid,
            group_id=gid,
            mode=0o100644,
            node=1,
            owner_offset=64,
        )

    private_folders = sorted(PRIVATE_HARDLINK_FOLDERS)
    entries = [
        rec(""),
        rec("orphan/file"),
        rec(private_folders[0]),
        rec(f"{private_folders[0]}/iNode42"),
        rec(private_folders[1]),
        rec(f"{private_folders[1]}/dir_7"),
    ]

    # Even if root is owned by 99:99 in the reference, private hard-link entries get 0:0.
    changes = plan(entries, {"": (99, 99)}.get)
    targets = {c.record.relpath: (c.new_owner_id, c.new_group_id) for c in changes}
    assert targets == {
        "": (99, 99),
        "orphan/file": (99, 99),
        private_folders[0]: (0, 0),
        f"{private_folders[0]}/iNode42": (0, 0),
        private_folders[1]: (0, 0),
        f"{private_folders[1]}/dir_7": (0, 0),
    }

    # When reference has nothing at all, everything falls back to (0, 0).
    fallback_changes = plan([rec(""), rec("a/b")], lambda _p: None)
    assert [(c.record.relpath, c.new_owner_id, c.new_group_id) for c in fallback_changes] == [
        ("", 0, 0),
        ("a/b", 0, 0),
    ]


def test_cli_usage_errors_and_apply_summary(
    base_image: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert main([]) == 2
    assert main(["--reference", str(tmp_path / "missing"), str(base_image)]) == 2
    assert "reference directory does not exist" in capsys.readouterr().err

    image = _copy_image(base_image, tmp_path)
    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "private/var/mobile").mkdir(parents=True)

    # Patch reference_owner_of so we can exercise --apply with distinct target uids without root.
    from tools.tvosroot import hfsowners

    monkeypatch.setattr(
        hfsowners,
        "reference_owner_of",
        lambda _ref: {"": (0, 0), "private/var/mobile": (501, 501)}.get,
    )

    assert main(["--reference", str(ref), str(image), "--apply"]) == 0
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert lines[0].startswith(f"{image}: ")
    assert "2 found in the reference" in lines[0]
    assert "owners changed" in lines[0]
    assert 1 <= len(lines) - 1 <= 10
    assert any(" -> " in line for line in lines[1:])

    # Second run with --apply reports 0 owners changed.
    assert main(["--reference", str(ref), str(image), "--apply"]) == 0
    out2 = capsys.readouterr().out
    assert "0 owners changed" in out2


def test_reference_owner_of_never_follows_symlinks(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("x")

    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "dangling").symlink_to("no_such_target")
    (ref / "escape").symlink_to(outside)

    lookup = reference_owner_of(ref)
    root_st = os.lstat(ref)
    assert lookup("") == (root_st.st_uid, root_st.st_gid)
    # Dangling symlink itself is reported via lstat (not followed).
    dangling_st = os.lstat(ref / "dangling")
    assert lookup("dangling") == (dangling_st.st_uid, dangling_st.st_gid)
    # Intermediate symlink is not traversed into `outside`.
    assert lookup("escape/secret") is None
    assert lookup("missing/path") is None
    assert lookup("\x00\x00\x00\x00HFS+ Private Data/iNode1") is None


def test_io_is_512_byte_aligned_and_apply_calls_fsync(
    base_image: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = _copy_image(base_image, tmp_path)
    reads: list[tuple[int, int]] = []
    writes: list[tuple[int, int]] = []
    fsyncs: list[int] = []

    real_pread = os.pread
    real_pwrite = os.pwrite
    real_fsync = os.fsync

    def tracked_pread(fd: int, length: int, offset: int) -> bytes:
        reads.append((offset, length))
        return real_pread(fd, length, offset)

    def tracked_pwrite(fd: int, data: bytes | bytearray | memoryview, offset: int) -> int:
        writes.append((offset, len(data)))
        return real_pwrite(fd, data, offset)

    def tracked_fsync(fd: int) -> None:
        fsyncs.append(fd)
        real_fsync(fd)

    monkeypatch.setattr(os, "pread", tracked_pread)
    monkeypatch.setattr(os, "pwrite", tracked_pwrite)
    monkeypatch.setattr(os, "fsync", tracked_fsync)

    catalog = read_catalog(image)
    assert reads
    assert not writes
    assert not fsyncs

    changes = plan(iter_entries(catalog), {"": (0, 0)}.get)
    assert changes
    apply(image, changes)

    assert writes
    assert len(fsyncs) == 1
    for offset, length in reads + writes:
        assert offset % SECTOR_SIZE == 0
        assert length > 0
        assert length % SECTOR_SIZE == 0
