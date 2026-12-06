import struct
from collections.abc import Callable

import pytest

from tools.adt.adt import PI5, QEMU_VIRT, Board, Node, pi5_adt, u32, u64, virt_adt


def test_empty_node_has_implicit_name_property() -> None:
    blob = Node("device-tree").build()
    nprops, nchildren = struct.unpack_from("<II", blob, 0)
    assert (nprops, nchildren) == (1, 0)


def test_property_name_is_padded_to_32_bytes() -> None:
    blob = Node("device-tree").build()
    assert blob[8:40].rstrip(b"\0") == b"name"


def test_u32_and_u64_are_little_endian() -> None:
    assert u32(0x01020304) == b"\x04\x03\x02\x01"
    assert u64(0x0102030405060708) == b"\x08\x07\x06\x05\x04\x03\x02\x01"


def test_property_name_must_fit() -> None:
    with pytest.raises(ValueError):
        Node("device-tree").prop("x" * 32, b"")


def test_pi5_adt_contains_required_nodes() -> None:
    blob = pi5_adt()
    assert b"brcm,bcm2712" in blob
    assert b"arm,pl011" in blob
    assert b"arm,gic-400" in blob
    assert b"arm,armv8-timer" in blob
    assert b"Raspberry Pi 5 Model B" in blob


def test_pi5_adt_is_deterministic() -> None:
    assert pi5_adt() == pi5_adt()


def test_pi5_adt_can_describe_a_ramdisk() -> None:
    blob = pi5_adt(ramdisk=(0x100000000, 0x100000))
    assert b"RAMDisk" in blob
    assert b"x0" not in blob  # sanity: no accidental textual address


# A parsed node: its properties by name, then its children by name.
Parsed = tuple[dict[str, bytes], dict[str, "Parsed"]]


def parse(blob: bytes, offset: int = 0) -> tuple[Parsed, int]:
    """Read the node at ``offset``; return it and where the next one starts."""
    nprops, nchildren = struct.unpack_from("<II", blob, offset)
    pos = offset + 8
    props: dict[str, bytes] = {}
    for _ in range(nprops):
        name = blob[pos : pos + 32].rstrip(b"\0").decode()
        (length,) = struct.unpack_from("<I", blob, pos + 32)
        props[name] = blob[pos + 36 : pos + 36 + length]
        pos += 36 + length + (-length & 3)
    children: dict[str, Parsed] = {}
    for _ in range(nchildren):
        child, pos = parse(blob, pos)
        children[child[0]["name"].rstrip(b"\0").decode()] = child
    return (props, children), pos


def parse_tree(blob: bytes) -> Parsed:
    root, end = parse(blob)
    assert end == len(blob)
    return root


def pairs(reg: bytes) -> list[tuple[int, int]]:
    """Split a ``reg`` property into its (offset, size) pairs."""
    words = struct.unpack(f"<{len(reg) // 8}Q", reg)
    return list(zip(words[::2], words[1::2], strict=True))


CONSOLES = [
    (
        pi5_adt,
        PI5,
        0x107D001000,
        [
            (0x107FFF9000, 0x1000),
            (0x107FFFA000, 0x2000),
            (0x107FFFC000, 0x2000),
            (0x107FFFE000, 0x2000),
        ],
    ),
    (virt_adt, QEMU_VIRT, 0x09000000, [(0x08000000, 0x10000), (0x08010000, 0x10000)]),
]


@pytest.mark.parametrize(("build", "board", "uart", "gic"), CONSOLES, ids=["pi5", "virt"])
def test_console_and_interrupt_controller_addresses(
    build: Callable[[], bytes], board: Board, uart: int, gic: list[tuple[int, int]]
) -> None:
    """XNU adds the parent address of /arm-io to every "reg" offset."""
    _, children = parse_tree(build())
    arm_io_props, arm_io = children["arm-io"]

    soc_base = struct.unpack("<3Q", arm_io_props["ranges"])[1]
    assert soc_base == board.soc_base
    assert soc_base != 0  # XNU reads a zero base as "no SoC" and then finds no console

    uart_props, _uart_children = arm_io["uart0"]
    assert uart_props["compatible"] == b"arm,pl011\0"
    assert [(soc_base + offset, size) for offset, size in pairs(uart_props["reg"])] == [
        (uart, board.uart_reg[1])
    ]

    gic_props, _gic_children = arm_io["gic"]
    assert gic_props["interrupt-controller"] == b"master\0"
    assert [(soc_base + offset, size) for offset, size in pairs(gic_props["reg"])] == gic


@pytest.mark.parametrize(("build", "board", "uart", "gic"), CONSOLES, ids=["pi5", "virt"])
def test_xnu_finds_what_it_panics_without(
    build: Callable[[], bytes], board: Board, uart: int, gic: list[tuple[int, int]]
) -> None:
    """/chosen with dram-base and dram-size; every /cpus child with state and reg."""
    _, children = parse_tree(build())
    chosen_props, _chosen_children = children["chosen"]
    assert len(chosen_props["dram-base"]) == 8
    assert len(chosen_props["dram-size"]) == 8
    assert len(chosen_props["random-seed"]) == 256  # the bootloader rewrites 256 bytes

    _, cpus = children["cpus"]
    assert cpus
    for cpu_props, _cpu_children in cpus.values():
        assert cpu_props["state"] == b"running\0"
        assert "reg" in cpu_props


def test_virt_adt_is_deterministic() -> None:
    assert virt_adt() == virt_adt()


def test_virt_adt_defaults_describe_the_qemu_virt_run() -> None:
    """2 GiB at 0x40000000, the kernel at the packer's --phys-base 0x43000000."""
    root_props, children = parse_tree(virt_adt())
    assert root_props["compatible"] == b"linux,dummy-virt\0"
    chosen_props, _chosen_children = children["chosen"]
    assert struct.unpack("<Q", chosen_props["dram-base"])[0] == 0x43000000
    assert struct.unpack("<Q", chosen_props["dram-size"])[0] == 0x7D000000
