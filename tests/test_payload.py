import struct
from pathlib import Path

import pytest

from tools.payload.payload import (
    HEADER_SIZE,
    MAGIC,
    RAMDISK_ROOT,
    VERSION,
    build_payload,
    info_text,
    main,
    parse_macho,
    parse_payload,
)


def make_macho() -> tuple[bytes, int, int]:
    vmaddr = 0xFFFFFFF007004000
    entry = vmaddr + 0x100

    segment = struct.pack(
        "<II16s4QIIII",
        0x19,  # LC_SEGMENT_64
        72,
        b"__TEXT".ljust(16, b"\0"),
        vmaddr,
        0x1000,
        0,
        0x1000,
        7,
        5,
        0,
        0,
    )
    unix_thread = bytearray(288)
    struct.pack_into("<II", unix_thread, 0, 0x5, 288)  # LC_UNIXTHREAD
    struct.pack_into("<II", unix_thread, 8, 6, 68)  # ARM_THREAD_STATE64
    struct.pack_into("<Q", unix_thread, 272, entry)

    commands = segment + bytes(unix_thread)
    header = struct.pack(
        "<IiiIIIII",
        0xFEEDFACF,
        0x0100000C,
        0,
        2,
        2,
        len(commands),
        0,
        0,
    )
    image = bytearray(0x1000)
    image[:32] = header
    image[32 : 32 + len(commands)] = commands
    image[0x800:0x808] = b"DTVKRNL!"
    return bytes(image), vmaddr, entry


def test_parse_macho_finds_segment_and_entry() -> None:
    image, vmaddr, entry = make_macho()
    macho = parse_macho(image)
    assert macho.entry == entry
    assert len(macho.segments) == 1
    assert macho.segments[0].vmaddr == vmaddr
    assert macho.segments[0].source_offset == 0
    assert macho.segments[0].file_size == 0x1000


def test_pack_and_parse_roundtrip() -> None:
    image, vmaddr, entry = make_macho()
    blob, header = build_payload(
        image,
        virt_base=0xFFFFFFF006000000,
        phys_base=0x02000000,
        mem_size=0x0FE000000,
        cmdline="debug=0xc serial=1",
    )
    assert header.magic == MAGIC
    assert header.version == VERSION
    assert header.header_size == HEADER_SIZE
    assert header.nsegs == 1
    assert header.entry_va == entry
    assert header.phys_base == 0x02000000
    assert header.virt_base == 0xFFFFFFF006000000
    assert len(blob) == header.total_size

    parsed, segments, adt, cmdline = parse_payload(blob)
    assert parsed.crc32 == header.crc32
    assert len(segments) == 1
    assert segments[0].vmaddr == vmaddr
    assert blob[segments[0].file_offset + 0x800 : segments[0].file_offset + 0x808] == b"DTVKRNL!"
    assert b"brcm,bcm2712" in adt
    assert cmdline == b"debug=0xc serial=1"


def test_crc_detects_corruption() -> None:
    image, _, _ = make_macho()
    blob, _ = build_payload(image)
    corrupted = bytearray(blob)
    corrupted[-1] ^= 0xFF
    with pytest.raises(ValueError, match="CRC"):
        parse_payload(bytes(corrupted))


def test_bad_macho_magic_is_rejected() -> None:
    with pytest.raises(ValueError, match="Mach-O"):
        parse_macho(b"\0" * 64)


def test_ramdisk_property_reaches_the_adt() -> None:
    image, _, _ = make_macho()
    blob, _ = build_payload(image, ramdisk=(0x100000000, 0x100000))
    _, _, adt, _ = parse_payload(blob)
    assert ramdisk_of(adt) == (0x100000000, 0x100000)


def test_ramdisk_image_is_loaded_behind_the_kernel_and_named_in_the_adt() -> None:
    image, vmaddr, _ = make_macho()
    ramdisk = bytes(range(256)) * 3  # 768 bytes, zero-padded to one 16 KiB page
    cmdline = f"serial=1 {RAMDISK_ROOT}"
    blob, header = build_payload(image, board="virt", ramdisk_image=ramdisk, cmdline=cmdline)

    assert header.nsegs == 2
    _, segments, adt, packed_cmdline = parse_payload(blob)
    kernel, disk = segments
    assert kernel.vmaddr == vmaddr
    # The first 16 KiB page above the kernel's own segment, which ends at +0x1000.
    assert disk.vmaddr == vmaddr + 0x4000
    assert disk.vmsize == disk.file_size == 0x4000
    assert blob[disk.file_offset : disk.file_offset + 0x300] == ramdisk
    assert blob[disk.file_offset + 0x300 : disk.file_offset + 0x4000] == bytes(0x3D00)

    # Where the bootloader copies a segment at that address (boot.c).
    physical = header.phys_base + 0x4000 + (disk.vmaddr - header.virt_base)
    assert ramdisk_of(adt) == (physical, 0x4000)
    assert b"linux,dummy-virt" in adt
    assert packed_cmdline == cmdline.encode()


def test_ramdisk_image_needs_its_boot_arg_in_the_command_line() -> None:
    image, _, _ = make_macho()
    with pytest.raises(ValueError, match=RAMDISK_ROOT):
        build_payload(image, ramdisk_image=b"dtv-init")


def test_ramdisk_image_needs_the_adt_built_here() -> None:
    image, _, _ = make_macho()
    with pytest.raises(ValueError, match="ADT"):
        build_payload(
            image,
            ramdisk_image=b"dtv-init",
            cmdline=RAMDISK_ROOT,
            adt=bytes(4096),
        )


def test_pack_command_places_the_ramdisk(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    image, vmaddr, _ = make_macho()
    kernel = tmp_path / "kernel"
    kernel.write_bytes(image)
    ramdisk = tmp_path / "ramdisk"
    ramdisk.write_bytes(b"dtv-init" * 32)
    out = tmp_path / "payload.bin"
    common = [
        "pack",
        "--kernel",
        str(kernel),
        "--out",
        str(out),
        "--board",
        "virt",
        "--ramdisk",
        str(ramdisk),
    ]

    assert main([*common, "--cmdline", "serial=1"]) == 1
    assert RAMDISK_ROOT in capsys.readouterr().err
    assert not out.exists()

    assert main([*common, "--cmdline", f"serial=1 {RAMDISK_ROOT}"]) == 0
    _, segments, adt, _ = parse_payload(out.read_bytes())
    assert len(segments) == 2
    assert ramdisk_of(adt) == (0x03000000 + 0x4000 + (segments[1].vmaddr - vmaddr), 0x4000)


def ramdisk_of(adt: bytes) -> tuple[int, int]:
    """The ``<base, size>`` pair of ``/chosen/memory-map/RAMDisk``, as XNU reads
    it (``IOFindBSDRoot``: two native ``uintptr_t``).

    A property is its name padded to 32 bytes, a 32-bit length, then the value
    (``tools.adt.adt._serialize``)."""
    property_header = b"RAMDisk".ljust(32, b"\0") + struct.pack("<I", 16)
    index = adt.index(property_header) + len(property_header)
    return struct.unpack_from("<QQ", adt, index)


def test_info_text_mentions_segments() -> None:
    image, _, _ = make_macho()
    blob, _ = build_payload(image)
    text = info_text(blob)
    assert "segments:   1" in text
    # The header's own link address, and a base 16 MiB into a 32 MiB block like it.
    assert "virt_base:  0xfffffff007004000" in text
    assert "phys_base:  0x0000000003000000" in text
