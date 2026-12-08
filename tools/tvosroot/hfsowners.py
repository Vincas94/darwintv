"""Rewrite the owner and group of every catalog record in an HFS+ root image.

Our roots of tvOS are case-sensitive, journaled HFS+ images built by a plain macOS user, so
every record in the catalog carries that user's uid and gid (commonly ``501:20``).  Kernel patch
0046 notices a root folder owned by a non-root user and reports every file of such a root as
owned by ``root`` (``0:0``).  The user ``mobile`` (uid 501 in tvOS) then owns nothing under
``/private/var/mobile``, and its daemons cannot write their data.  Once the root folder in the
catalog is owned by ``0``, patch 0046 stands aside and the kernel uses the owners stored in the
image.

This tool rewrites the ``ownerID`` and ``groupID`` fields of every file and folder record in the
catalog B-tree in place, without mounting the image, taking the owners from a reference tree
(such as the system volume of an IPSW mounted read-only with its real owners):

- when the reference tree holds the path (checked with ``os.lstat``, never following symlinks),
  that entry receives the reference's ``(uid, gid)``;
- when the reference does not hold the path, it inherits the owner of the nearest ancestor that
  the reference does hold (the root itself counts);
- entries of the HFS+ private hard-link folders (``\\x00\\x00\\x00\\x00HFS+ Private Data`` and
  ``.HFS+ Private Directory Data\\r``), and anything not otherwise resolved, receive ``0:0``.

Only ``ownerID`` and ``groupID`` in each touched catalog record may change; modes, names, flags
and every other byte of the volume stay untouched.

Safety conditions checked before reading or writing:

- the volume header signature must be ``H+`` (HFS+) or ``HX`` (HFSX);
- ``kHFSVolumeUnmountedBit`` must be set (otherwise the volume must be mounted and unmounted
  cleanly first);
- when ``kHFSVolumeJournaledBit`` is set, the journal must live inside the volume and be empty
  (``start == end``);
- the catalog file must fit within the eight inline extents of the volume header (no overflow
  extents).

Every read and write uses an offset and length that are multiples of 512 bytes so the same code
works on a raw disk device.  Each touched catalog node is rewritten whole, followed by
``os.fsync``.  Without ``--apply``, the image is opened read-only and nothing is modified.

    python -m tools.tvosroot.hfsowners --reference DIR IMAGE [--apply]

Nothing of Apple's enters the repository: the tool reads the reference's owners only.
"""

from __future__ import annotations

import argparse
import os
import stat
import struct
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

SECTOR_SIZE = 512
VOLUME_HEADER_OFFSET = 1024
VOLUME_HEADER_SIZE = 512

HFS_PLUS_SIGNATURES = frozenset((b"H+", b"HX"))

VOLUME_UNMOUNTED_BIT = 1 << 8
VOLUME_JOURNALED_BIT = 1 << 13

JOURNAL_IN_FS_MASK = 1 << 0
JOURNAL_MAGIC = 0x4A4E4C78
JOURNAL_ENDIAN = 0x12345678

BT_LEAF_NODE = -1
BT_INDEX_NODE = 0
BT_HEADER_NODE = 1
BT_MAP_NODE = 2
BT_NODE_DESCRIPTOR_SIZE = 14

RECORD_FOLDER = 1
RECORD_FILE = 2
RECORD_FOLDER_THREAD = 3
RECORD_FILE_THREAD = 4

FOLDER_RECORD_MIN_SIZE = 88
FILE_RECORD_MIN_SIZE = 248
BSD_INFO_OFFSET = 32

ROOT_PARENT_ID = 1
ROOT_FOLDER_ID = 2

PRIVATE_HARDLINK_FOLDERS = frozenset(
    (
        "\x00\x00\x00\x00HFS+ Private Data",
        ".HFS+ Private Directory Data\r",
    )
)

OwnerOf = Callable[[str], tuple[int, int] | None]


class HfsError(ValueError):
    """Raised when an HFS+ volume or catalog fails validation."""


@dataclass(frozen=True)
class Extent:
    """One contiguous run of allocation blocks."""

    start_block: int
    block_count: int


@dataclass(frozen=True)
class VolumeHeader:
    """Fields of the HFS+ volume header needed to check and read the catalog."""

    signature: bytes
    attributes: int
    journal_info_block: int
    block_size: int
    catalog_logical_size: int
    catalog_extents: tuple[Extent, ...]


@dataclass(frozen=True)
class CatalogRecord:
    """One file or folder record from the catalog B-tree."""

    relpath: str
    record_type: int
    cnid: int
    parent_id: int
    owner_id: int
    group_id: int
    mode: int
    node: int
    owner_offset: int


@dataclass(frozen=True)
class Catalog:
    """Parsed HFS+ volume header, catalog B-tree geometry and file/folder records."""

    header: VolumeHeader
    node_size: int
    first_leaf_node: int
    last_leaf_node: int
    records: tuple[CatalogRecord, ...]


@dataclass(frozen=True)
class OwnerChange:
    """One planned owner/group update to a catalog record."""

    record: CatalogRecord
    new_owner_id: int
    new_group_id: int


def _read_aligned(fd: int, offset: int, length: int, label: Path) -> bytes:
    """Read ``length`` bytes at ``offset``, both multiples of 512."""
    if offset < 0 or offset % SECTOR_SIZE != 0:
        raise ValueError(f"unaligned read offset: {offset}")
    if length <= 0 or length % SECTOR_SIZE != 0:
        raise ValueError(f"unaligned read length: {length}")
    chunks: list[bytes] = []
    remaining = length
    pos = offset
    while remaining > 0:
        chunk = os.pread(fd, remaining, pos)
        if not chunk:
            raise HfsError(f"{label}: unexpected end of file at offset {pos}")
        chunks.append(chunk)
        pos += len(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _write_aligned(
    fd: int,
    offset: int,
    data: bytes | bytearray | memoryview,
    label: Path,
) -> None:
    """Write ``data`` at ``offset``, both offset and length multiples of 512."""
    if offset < 0 or offset % SECTOR_SIZE != 0:
        raise ValueError(f"unaligned write offset: {offset}")
    if not data or len(data) % SECTOR_SIZE != 0:
        raise ValueError(f"unaligned write length: {len(data)}")
    view = memoryview(data)
    written = 0
    while written < len(view):
        count = os.pwrite(fd, view[written:], offset + written)
        if count <= 0:
            raise HfsError(f"{label}: short write at offset {offset + written}")
        written += count


def _parse_volume_header(data: bytes, label: Path) -> VolumeHeader:
    """Parse and validate the 512-byte HFS+ volume header."""
    if len(data) < VOLUME_HEADER_SIZE:
        raise HfsError(f"{label}: truncated volume header")
    signature = data[0:2]
    if signature not in HFS_PLUS_SIGNATURES:
        raise HfsError(f"{label}: not an HFS+ or HFSX volume (signature {signature!r})")
    attributes = struct.unpack_from(">I", data, 4)[0]
    if not (attributes & VOLUME_UNMOUNTED_BIT):
        raise HfsError(
            f"{label}: volume does not have kHFSVolumeUnmountedBit set; "
            "mount and unmount it cleanly first"
        )
    journal_info_block = struct.unpack_from(">I", data, 12)[0]
    block_size = struct.unpack_from(">I", data, 40)[0]
    if block_size < SECTOR_SIZE or block_size % SECTOR_SIZE != 0:
        raise HfsError(f"{label}: invalid HFS+ block size {block_size}")
    catalog_logical_size = struct.unpack_from(">Q", data, 272)[0]
    raw_extents = struct.unpack_from(">16I", data, 288)
    extents = tuple(
        Extent(start_block=raw_extents[i], block_count=raw_extents[i + 1])
        for i in range(0, 16, 2)
        if raw_extents[i + 1] > 0
    )
    covered_bytes = sum(ext.block_count for ext in extents) * block_size
    if catalog_logical_size == 0 or covered_bytes == 0:
        raise HfsError(f"{label}: catalog file has no extents")
    if catalog_logical_size > covered_bytes:
        raise HfsError(
            f"{label}: catalog needs an overflow extent "
            f"(logical size {catalog_logical_size} exceeds 8 extents of {covered_bytes} bytes)"
        )
    return VolumeHeader(
        signature=signature,
        attributes=attributes,
        journal_info_block=journal_info_block,
        block_size=block_size,
        catalog_logical_size=catalog_logical_size,
        catalog_extents=extents,
    )


def _check_journal_empty(fd: int, header: VolumeHeader, label: Path) -> None:
    """Refuse a journaled volume whose journal is external, malformed, or non-empty."""
    if not (header.attributes & VOLUME_JOURNALED_BIT):
        return
    if header.journal_info_block == 0:
        raise HfsError(f"{label}: volume is journaled but journalInfoBlock is 0")
    jib = _read_aligned(
        fd,
        header.journal_info_block * header.block_size,
        SECTOR_SIZE,
        label,
    )
    flags = struct.unpack_from(">I", jib, 0)[0]
    if not (flags & JOURNAL_IN_FS_MASK):
        raise HfsError(
            f"{label}: journal is not inside the volume (JournalInfoBlock flags {flags:#x})"
        )
    journal_offset, journal_size = struct.unpack_from(">QQ", jib, 36)
    if journal_size < 32:
        raise HfsError(f"{label}: invalid journal size {journal_size}")
    aligned_offset = (journal_offset // SECTOR_SIZE) * SECTOR_SIZE
    delta = journal_offset - aligned_offset
    read_len = SECTOR_SIZE if delta + 32 <= SECTOR_SIZE else SECTOR_SIZE * 2
    jhdr = _read_aligned(fd, aligned_offset, read_len, label)
    if struct.unpack_from(">II", jhdr, delta) == (JOURNAL_MAGIC, JOURNAL_ENDIAN):
        endian = ">"
    elif struct.unpack_from("<II", jhdr, delta) == (JOURNAL_MAGIC, JOURNAL_ENDIAN):
        endian = "<"
    else:
        raise HfsError(f"{label}: invalid journal header at offset {journal_offset}")
    start, end = struct.unpack_from(f"{endian}QQ", jhdr, delta + 8)
    if start != end:
        raise HfsError(
            f"{label}: journal is not empty (start={start}, end={end}); "
            "mount and unmount it cleanly first"
        )


def _catalog_slices(
    extents: tuple[Extent, ...],
    block_size: int,
    logical_offset: int,
    length: int,
    label: Path,
) -> list[tuple[int, int]]:
    """Map a logical catalog byte range to physical ``(offset, length)`` slices."""
    if logical_offset < 0 or length <= 0:
        raise HfsError(f"{label}: invalid catalog range [{logical_offset}, +{length})")
    slices: list[tuple[int, int]] = []
    remaining = length
    pos = logical_offset
    extent_logical = 0
    for ext in extents:
        ext_bytes = ext.block_count * block_size
        ext_end = extent_logical + ext_bytes
        if pos < ext_end:
            within = pos - extent_logical
            take = min(remaining, ext_bytes - within)
            phys = ext.start_block * block_size + within
            slices.append((phys, take))
            pos += take
            remaining -= take
            if remaining == 0:
                return slices
        extent_logical = ext_end
    raise HfsError(
        f"{label}: catalog range [{logical_offset}, {logical_offset + length}) "
        "exceeds the catalog extents"
    )


def _read_catalog_bytes(
    fd: int,
    header: VolumeHeader,
    logical_offset: int,
    length: int,
    label: Path,
) -> bytes:
    """Read a 512-aligned byte range from the catalog file."""
    slices = _catalog_slices(
        header.catalog_extents,
        header.block_size,
        logical_offset,
        length,
        label,
    )
    return b"".join(_read_aligned(fd, phys, take, label) for phys, take in slices)


def _write_catalog_bytes(
    fd: int,
    header: VolumeHeader,
    logical_offset: int,
    data: bytes | bytearray,
    label: Path,
) -> None:
    """Write a 512-aligned byte range into the catalog file."""
    slices = _catalog_slices(
        header.catalog_extents,
        header.block_size,
        logical_offset,
        len(data),
        label,
    )
    view = memoryview(data)
    cursor = 0
    for phys, take in slices:
        _write_aligned(fd, phys, view[cursor : cursor + take], label)
        cursor += take


def _read_btree_header(fd: int, header: VolumeHeader, label: Path) -> tuple[int, int, int]:
    """Read node 0 of the catalog B-tree: ``(node_size, first_leaf_node, last_leaf_node)``."""
    head = _read_catalog_bytes(fd, header, 0, SECTOR_SIZE, label)
    _f_link, _b_link, kind, _height, _num_records, _reserved = struct.unpack_from(
        ">IIbBHH", head, 0
    )
    if kind != BT_HEADER_NODE:
        raise HfsError(f"{label}: catalog node 0 is not a header node (kind={kind})")
    first_leaf_node = struct.unpack_from(">I", head, BT_NODE_DESCRIPTOR_SIZE + 10)[0]
    last_leaf_node = struct.unpack_from(">I", head, BT_NODE_DESCRIPTOR_SIZE + 14)[0]
    node_size = struct.unpack_from(">H", head, BT_NODE_DESCRIPTOR_SIZE + 18)[0]
    if (
        node_size < SECTOR_SIZE
        or node_size % SECTOR_SIZE != 0
        or (node_size & (node_size - 1)) != 0
    ):
        raise HfsError(f"{label}: invalid catalog B-tree node size {node_size}")
    return node_size, first_leaf_node, last_leaf_node


@dataclass(frozen=True)
class _RawRecord:
    """One leaf file/folder record before its POSIX path is assembled."""

    record_type: int
    cnid: int
    parent_id: int
    posix_name: str
    owner_id: int
    group_id: int
    mode: int
    node: int
    owner_offset: int


def _parse_leaf_node(
    node_num: int,
    node_data: bytes,
    node_size: int,
    label: Path,
) -> tuple[int, list[_RawRecord]]:
    """Parse one catalog leaf node, returning ``(f_link, raw_records)``."""
    f_link, _b_link, kind, _height, num_records, _reserved = struct.unpack_from(
        ">IIbBHH", node_data, 0
    )
    if kind != BT_LEAF_NODE:
        raise HfsError(f"{label}: catalog node {node_num} is not a leaf node (kind={kind})")
    offset_table_start = node_size - 2 * (num_records + 1)
    if offset_table_start < BT_NODE_DESCRIPTOR_SIZE:
        raise HfsError(f"{label}: catalog node {node_num} has too many records ({num_records})")
    records: list[_RawRecord] = []
    for idx in range(num_records):
        rec_off = struct.unpack_from(">H", node_data, node_size - 2 * (idx + 1))[0]
        next_off = struct.unpack_from(">H", node_data, node_size - 2 * (idx + 2))[0]
        if not (BT_NODE_DESCRIPTOR_SIZE <= rec_off < next_off <= offset_table_start):
            raise HfsError(
                f"{label}: catalog node {node_num} record {idx} has invalid bounds "
                f"[{rec_off}, {next_off})"
            )
        if next_off - rec_off < 8:
            raise HfsError(f"{label}: catalog node {node_num} record {idx} is truncated")
        key_length, parent_id, name_len = struct.unpack_from(">HIH", node_data, rec_off)
        name_start = rec_off + 8
        name_end = name_start + 2 * name_len
        if key_length < 6 + 2 * name_len or name_end > next_off:
            raise HfsError(
                f"{label}: catalog node {node_num} record {idx} has an invalid key length"
            )
        data_off = rec_off + 2 + key_length
        if data_off & 1:
            data_off += 1
        if data_off + 2 > next_off:
            raise HfsError(f"{label}: catalog node {node_num} record {idx} has no record body")
        record_type = struct.unpack_from(">h", node_data, data_off)[0]
        if record_type in (RECORD_FOLDER_THREAD, RECORD_FILE_THREAD):
            continue
        if record_type == RECORD_FOLDER:
            min_size = FOLDER_RECORD_MIN_SIZE
        elif record_type == RECORD_FILE:
            min_size = FILE_RECORD_MIN_SIZE
        else:
            raise HfsError(
                f"{label}: catalog node {node_num} record {idx} has unknown type {record_type}"
            )
        if data_off + min_size > next_off:
            raise HfsError(f"{label}: catalog node {node_num} record {idx} body is truncated")
        raw_name = node_data[name_start:name_end].decode("utf-16-be")
        posix_name = raw_name.replace("/", ":")
        cnid = struct.unpack_from(">I", node_data, data_off + 8)[0]
        owner_offset = data_off + BSD_INFO_OFFSET
        owner_id, group_id, _admin_flags, _owner_flags, mode, _special = struct.unpack_from(
            ">IIBBHI", node_data, owner_offset
        )
        records.append(
            _RawRecord(
                record_type=record_type,
                cnid=cnid,
                parent_id=parent_id,
                posix_name=posix_name,
                owner_id=owner_id,
                group_id=group_id,
                mode=mode,
                node=node_num,
                owner_offset=owner_offset,
            )
        )
    return f_link, records


def _build_paths(raw_records: list[_RawRecord], label: Path) -> tuple[CatalogRecord, ...]:
    """Attach a POSIX path relative to the root folder to every raw file/folder record."""
    folders: dict[int, tuple[int, str]] = {}
    for raw in raw_records:
        if raw.record_type == RECORD_FOLDER:
            folders[raw.cnid] = (raw.parent_id, raw.posix_name)
    if ROOT_FOLDER_ID not in folders:
        raise HfsError(f"{label}: catalog has no root folder (CNID {ROOT_FOLDER_ID})")

    folder_paths: dict[int, str] = {ROOT_FOLDER_ID: ""}

    def path_of_folder(cnid: int) -> str:
        cached = folder_paths.get(cnid)
        if cached is not None:
            return cached
        chain: list[int] = []
        seen: set[int] = set()
        cur = cnid
        while cur not in folder_paths:
            if cur in seen:
                raise HfsError(f"{label}: cycle in folder hierarchy at CNID {cur}")
            seen.add(cur)
            entry = folders.get(cur)
            if entry is None:
                raise HfsError(f"{label}: missing parent folder CNID {cur}")
            chain.append(cur)
            cur = entry[0]
        base = folder_paths[cur]
        for node_cnid in reversed(chain):
            name = folders[node_cnid][1]
            base = f"{base}/{name}" if base else name
            folder_paths[node_cnid] = base
        return base

    resolved: list[CatalogRecord] = []
    for raw in raw_records:
        if raw.record_type == RECORD_FOLDER and raw.cnid == ROOT_FOLDER_ID:
            relpath = ""
        else:
            parent_path = path_of_folder(raw.parent_id)
            relpath = f"{parent_path}/{raw.posix_name}" if parent_path else raw.posix_name
        resolved.append(
            CatalogRecord(
                relpath=relpath,
                record_type=raw.record_type,
                cnid=raw.cnid,
                parent_id=raw.parent_id,
                owner_id=raw.owner_id,
                group_id=raw.group_id,
                mode=raw.mode,
                node=raw.node,
                owner_offset=raw.owner_offset,
            )
        )
    return tuple(resolved)


def _open_and_validate(
    path: Path,
    flags: int,
) -> tuple[int, VolumeHeader, int, int, int]:
    """Open ``path`` and validate its volume header, journal, and catalog B-tree header."""
    fd = os.open(path, flags)
    try:
        vh_bytes = _read_aligned(fd, VOLUME_HEADER_OFFSET, VOLUME_HEADER_SIZE, path)
        header = _parse_volume_header(vh_bytes, path)
        _check_journal_empty(fd, header, path)
        node_size, first_leaf_node, last_leaf_node = _read_btree_header(fd, header, path)
    except BaseException:
        os.close(fd)
        raise
    return fd, header, node_size, first_leaf_node, last_leaf_node


def read_catalog(path: Path | str) -> Catalog:
    """Read and validate an unmounted HFS+/HFSX volume and its catalog B-tree."""
    image_path = Path(path)
    fd, header, node_size, first_leaf_node, last_leaf_node = _open_and_validate(
        image_path, os.O_RDONLY
    )
    try:
        max_nodes = header.catalog_logical_size // node_size
        raw_records: list[_RawRecord] = []
        visited: set[int] = set()
        last_visited = 0
        node_num = first_leaf_node
        while node_num != 0:
            if node_num in visited:
                raise HfsError(f"{image_path}: cycle in catalog leaf links at node {node_num}")
            if node_num >= max_nodes:
                raise HfsError(
                    f"{image_path}: catalog leaf node {node_num} out of range (max {max_nodes})"
                )
            visited.add(node_num)
            last_visited = node_num
            node_data = _read_catalog_bytes(fd, header, node_num * node_size, node_size, image_path)
            f_link, node_records = _parse_leaf_node(node_num, node_data, node_size, image_path)
            raw_records.extend(node_records)
            node_num = f_link
        if last_leaf_node != 0 and last_visited != last_leaf_node:
            raise HfsError(
                f"{image_path}: catalog leaf chain ended at node {last_visited}, "
                f"expected {last_leaf_node}"
            )
    finally:
        os.close(fd)

    records = _build_paths(raw_records, image_path)
    return Catalog(
        header=header,
        node_size=node_size,
        first_leaf_node=first_leaf_node,
        last_leaf_node=last_leaf_node,
        records=records,
    )


def iter_entries(catalog: Catalog) -> Iterator[CatalogRecord]:
    """Yield every file and folder record in ``catalog`` with its POSIX path and permissions."""
    yield from catalog.records


def is_private_hardlink_path(relpath: str) -> bool:
    """True when ``relpath`` is an HFS+ private hard-link folder or lies inside one."""
    if not relpath:
        return False
    top = relpath.split("/", 1)[0]
    return top in PRIVATE_HARDLINK_FOLDERS


def _plan_with_counts(
    entries: Iterable[CatalogRecord],
    owner_of: OwnerOf,
) -> tuple[list[OwnerChange], int, int]:
    """Plan owner updates, returning ``(changes, total_entries, found_in_reference)``."""
    cache: dict[str, tuple[int, int] | None] = {}

    def lookup(relpath: str) -> tuple[int, int] | None:
        if relpath not in cache:
            cache[relpath] = owner_of(relpath)
        return cache[relpath]

    changes: list[OwnerChange] = []
    total = 0
    found_in_ref = 0

    for record in entries:
        total += 1
        relpath = record.relpath
        if is_private_hardlink_path(relpath):
            target = (0, 0)
        else:
            direct = lookup(relpath)
            if direct is not None:
                found_in_ref += 1
                target = direct
            else:
                resolved: tuple[int, int] | None = None
                if relpath:
                    parts = relpath.split("/")
                    for end in range(len(parts) - 1, 0, -1):
                        ancestor = "/".join(parts[:end])
                        ancestor_owner = lookup(ancestor)
                        if ancestor_owner is not None:
                            resolved = ancestor_owner
                            break
                    if resolved is None:
                        resolved = lookup("")
                target = resolved if resolved is not None else (0, 0)

        new_uid, new_gid = target
        if new_uid != record.owner_id or new_gid != record.group_id:
            changes.append(
                OwnerChange(
                    record=record,
                    new_owner_id=new_uid,
                    new_group_id=new_gid,
                )
            )

    return changes, total, found_in_ref


def plan(entries: Iterable[CatalogRecord], owner_of: OwnerOf) -> list[OwnerChange]:
    """Compute the catalog owner/group changes needed to match ``owner_of``."""
    changes, _total, _found = _plan_with_counts(entries, owner_of)
    return changes


def apply(path: Path | str, changes: Iterable[OwnerChange]) -> int:
    """Write ``changes`` into the catalog of ``path``, rewriting each touched node whole."""
    change_list = list(changes)
    if not change_list:
        return 0
    image_path = Path(path)
    by_node: dict[int, list[OwnerChange]] = defaultdict(list)
    for change in change_list:
        by_node[change.record.node].append(change)

    fd, header, node_size, _first_leaf, _last_leaf = _open_and_validate(image_path, os.O_RDWR)
    try:
        max_nodes = header.catalog_logical_size // node_size
        for node_num in sorted(by_node):
            if node_num <= 0 or node_num >= max_nodes:
                raise HfsError(
                    f"{image_path}: catalog node {node_num} out of range (max {max_nodes})"
                )
            logical_offset = node_num * node_size
            node_buf = bytearray(
                _read_catalog_bytes(fd, header, logical_offset, node_size, image_path)
            )
            kind = struct.unpack_from(">b", node_buf, 8)[0]
            if kind != BT_LEAF_NODE:
                raise HfsError(
                    f"{image_path}: catalog node {node_num} is not a leaf node (kind={kind})"
                )
            for change in by_node[node_num]:
                off = change.record.owner_offset
                if off < BT_NODE_DESCRIPTOR_SIZE or off + 8 > node_size:
                    raise HfsError(
                        f"{image_path}: owner offset {off} out of range in node {node_num}"
                    )
                cur_uid, cur_gid = struct.unpack_from(">II", node_buf, off)
                if cur_uid != change.record.owner_id or cur_gid != change.record.group_id:
                    raise HfsError(
                        f"{image_path}: owner at node {node_num}+{off} changed under us "
                        f"(expected {change.record.owner_id}:{change.record.group_id}, "
                        f"found {cur_uid}:{cur_gid})"
                    )
                struct.pack_into(">II", node_buf, off, change.new_owner_id, change.new_group_id)
            _write_catalog_bytes(fd, header, logical_offset, node_buf, image_path)
        os.fsync(fd)
    finally:
        os.close(fd)
    return len(change_list)


def reference_owner_of(reference: Path) -> OwnerOf:
    """Build an ``owner_of`` lookup backed by ``os.lstat`` under ``reference``.

    Symlinks are never followed, neither at the final path component nor along intermediate
    components under ``reference``.
    """
    stat_cache: dict[str, os.stat_result | None] = {}

    def lstat_rel(relpath: str) -> os.stat_result | None:
        if relpath in stat_cache:
            return stat_cache[relpath]
        if relpath:
            parent = relpath.rpartition("/")[0]
            if parent:
                parent_st = lstat_rel(parent)
                if parent_st is None or not stat.S_ISDIR(parent_st.st_mode):
                    stat_cache[relpath] = None
                    return None
        target = reference if not relpath else reference / relpath
        try:
            st = os.lstat(target)
        except (OSError, ValueError):
            stat_cache[relpath] = None
            return None
        stat_cache[relpath] = st
        return st

    def lookup(relpath: str) -> tuple[int, int] | None:
        st = lstat_rel(relpath)
        if st is None:
            return None
        return (st.st_uid, st.st_gid)

    return lookup


def make_parser() -> argparse.ArgumentParser:
    """The command line of the tool."""
    parser = argparse.ArgumentParser(
        prog="tools.tvosroot.hfsowners",
        description="Rewrite catalog record owners in an unmounted HFS+ image from a reference.",
    )
    parser.add_argument(
        "--reference",
        required=True,
        type=Path,
        metavar="DIR",
        help="reference directory tree whose owners (via lstat) are copied",
    )
    parser.add_argument(
        "image",
        type=Path,
        metavar="IMAGE",
        help="unmounted HFS+ or HFSX volume image",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the planned owner changes into IMAGE in place",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = make_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    if not args.reference.is_dir():
        print(
            f"tools.tvosroot.hfsowners: reference directory does not exist: {args.reference}",
            file=sys.stderr,
        )
        return 2

    try:
        catalog = read_catalog(args.image)
        changes, total, found_in_ref = _plan_with_counts(
            iter_entries(catalog),
            reference_owner_of(args.reference),
        )
        if args.apply:
            apply(args.image, changes)
    except (HfsError, OSError) as exc:
        print(f"tools.tvosroot.hfsowners: {exc}", file=sys.stderr)
        return 2

    verb = "changed" if args.apply else "to change"
    print(
        f"{args.image}: {total} entries, {found_in_ref} found in the reference, "
        f"{len(changes)} owners {verb}"
    )
    for change in changes[:10]:
        label = change.record.relpath or "/"
        print(
            f"{label}: {change.record.owner_id}:{change.record.group_id} -> "
            f"{change.new_owner_id}:{change.new_group_id}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
