import hashlib
import struct
from collections.abc import Callable

import pytest

from tools.adt.adt import (
    BNCH_SENTENCE,
    CHOSEN_OF_APPLE_KEXTS,
    DISPLAY_COMPATIBLE,
    DISPLAY_HEIGHT,
    DISPLAY_SCALE,
    DISPLAY_WIDTH,
    MACHINE_CHIP_ID,
    MACHINE_UNIQUE_CHIP_ID,
    MANIFEST_PROPERTIES_OF_OURS,
    MANIFEST_PROPERTY_SLOTS,
    PI5,
    QEMU_VIRT,
    Board,
    Node,
    build_adt,
    has_machine_identifier,
    has_no_effaceable_storage,
    pi5_adt,
    read_prop,
    u32,
    u64,
    virt_adt,
)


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
    assert b"display-subsystem" in blob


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
def test_console_names_its_interrupt_in_the_cells_of_its_machine(
    build: Callable[[], bytes], board: Board, uart: int, gic: list[tuple[int, int]]
) -> None:
    """Without "interrupts" the kernel of 0042 polls the console."""
    _, children = parse_tree(build())
    arm_io_props, arm_io = children["arm-io"]
    uart_props, _uart_children = arm_io["uart0"]
    gic_props, _gic_children = arm_io["gic"]

    assert uart_props["interrupt-parent"] == gic_props["AAPL,phandle"]
    # A shared interrupt (0), the number the machine's tree gives, high level (4).
    assert struct.unpack("<3I", uart_props["interrupts"]) == (0, board.uart_spi, 4)
    assert 0 < board.uart_spi < 987  # the controller numbers it 32 + this, below 1019


# The SD Host Controller of the microSD slot of the Pi 5: its host registers, then
# the cfg block of the SoC (docs/facts.md, "microSD controller").
SDIO1 = [(0x1000FFF000, 0x260), (0x1000FFF400, 0x200)]


def test_pi5_tree_names_the_controller_of_the_card() -> None:
    """The driver of the card (patch 0050) finds the controller by what it is
    compatible with and takes the addresses of its two regions from the tree."""
    _, children = parse_tree(pi5_adt())
    _arm_io_props, arm_io = children["arm-io"]

    sdio1_props, _sdio1_children = arm_io["sdio1"]
    assert sdio1_props["compatible"] == b"brcm,bcm2712-sdhci\0"

    # The controller is below the window: its offsets from the base of the window are
    # negative, and the kernel adds two 64-bit words.
    (window,) = struct.unpack("<Q", sdio1_props["reg"][0:8])
    assert window == (SDIO1[0][0] - PI5.soc_base) % (1 << 64)
    assert [(offset + PI5.soc_base) % (1 << 64) for offset, _size in pairs(sdio1_props["reg"])] == [
        address for address, _size in SDIO1
    ]
    assert [size for _offset, size in pairs(sdio1_props["reg"])] == [0x260, 0x200]
    gic_props, _gic_children = arm_io["gic"]
    assert sdio1_props["interrupt-parent"] == gic_props["AAPL,phandle"]
    # What the firmware's tree says: a shared interrupt, number 273, high level (4).
    assert struct.unpack("<3I", sdio1_props["interrupts"]) == (0, 273, 4)


def test_virt_tree_names_no_controller_of_the_card() -> None:
    """QEMU models no SDHCI controller: with no node, the kernel asks the next host."""
    _, children = parse_tree(virt_adt())
    _arm_io_props, arm_io = children["arm-io"]
    assert "sdio1" not in arm_io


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


@pytest.mark.parametrize(("build", "board", "uart", "gic"), CONSOLES, ids=["pi5", "virt"])
def test_arm_io_names_one_display(
    build: Callable[[], bytes], board: Board, uart: int, gic: list[tuple[int, int]]
) -> None:
    """/arm-io/disp0: what IOMobileFramebuffer.framework counts and reads (a child whose
    device_type is display-subsystem, with a canvas), and what the framebuffer of ours
    matches (its compatible string); one display, and no reg: the memory of the
    framebuffer is not in the tree."""
    _root_props, children = parse_tree(build())
    _arm_io_props, arm_io = children["arm-io"]
    display_props, display_children = arm_io["disp0"]
    assert display_children == {}
    assert display_props["device_type"] == b"display-subsystem\0"
    assert display_props["compatible"] == DISPLAY_COMPATIBLE.encode() + b"\0"
    assert display_props["canvas-width"] == u32(DISPLAY_WIDTH)
    assert display_props["canvas-height"] == u32(DISPLAY_HEIGHT)
    assert "reg" not in display_props
    assert [
        name
        for name, (props, _children) in arm_io.items()
        if props.get("device_type") == b"display-subsystem\0"
    ] == ["disp0"]
    assert (DISPLAY_WIDTH, DISPLAY_HEIGHT) == (1920, 1080)


def test_virt_adt_is_deterministic() -> None:
    assert virt_adt() == virt_adt()


def test_virt_adt_defaults_describe_the_qemu_virt_run() -> None:
    """2 GiB at 0x40000000, the kernel at the packer's --phys-base 0x43000000."""
    root_props, children = parse_tree(virt_adt())
    assert root_props["compatible"] == b"linux,dummy-virt\0"
    chosen_props, _chosen_children = children["chosen"]
    assert struct.unpack("<Q", chosen_props["dram-base"])[0] == 0x43000000
    assert struct.unpack("<Q", chosen_props["dram-size"])[0] == 0x7D000000


@pytest.mark.parametrize("build", [pi5_adt, virt_adt], ids=["pi5", "virt"])
def test_chosen_carries_what_apple_kexts_read(build: Callable[[], bytes]) -> None:
    """Every property of CHOSEN_OF_APPLE_KEXTS is in /chosen, as the IPSW's tree has it.

    com.apple.security.AppleImage4 panics "failed to get crypto algorithm: 2"
    without /chosen/crypto-hash-method, the digest of Image4, and "failed to get
    mix-n-match policy: 2" without /chosen/mix-n-match-prevention-status, whose first
    word it reads as "mix-n-match is permitted" when zero; the device tree of the IPSW
    (DeviceTree.j42dap, /chosen) has "sha1" and four zero bytes.
    """
    _, children = parse_tree(build())
    chosen_props, _chosen_children = children["chosen"]
    assert chosen_props
    for name, value in CHOSEN_OF_APPLE_KEXTS:
        expected = value if isinstance(value, bytes) else value.encode() + b"\0"
        assert chosen_props[name] == expected
        assert read_prop(build(), "/chosen", name) == expected
    assert read_prop(build(), "/chosen", "crypto-hash-method") == b"sha1\0"
    assert read_prop(build(), "/chosen", "mix-n-match-prevention-status") == bytes(4)


@pytest.mark.parametrize("build", [pi5_adt, virt_adt], ids=["pi5", "virt"])
def test_chosen_carries_the_scale_of_the_display(build: Callable[[], bytes]) -> None:
    """/chosen/display-scale: four bytes, DISPLAY_SCALE.

    libMobileGestalt reads it in /chosen for the scale of the main screen.  Without it,
    backboardd builds a display mode "infxinf@0x (1920x1080/0) 60Hz", FrontBoardServices
    refuses it and backboardd dies by SIGTRAP on each of its lives (under QEMU,
    2026-12-07, logs/qemu_20261207-s3d-d7-a.log).  The device tree of the IPSW
    (DeviceTree.j42dap, /chosen) has the property, four zero bytes that iBoot fills.
    """
    assert read_prop(build(), "/chosen", "display-scale") == u32(DISPLAY_SCALE)
    assert read_prop(build(), "/chosen", "display-scale") == b"\x01\x00\x00\x00"


@pytest.mark.parametrize("build", [pi5_adt, virt_adt], ids=["pi5", "virt"])
def test_chosen_carries_manifest_properties_as_the_ipsw_tree_has_it(
    build: Callable[[], bytes],
) -> None:
    """/chosen/manifest-properties: the 50 properties of MANIFEST_PROPERTY_SLOTS, zero.

    com.apple.security.AppleImage4 looks the node up and panics "failed to get manifest
    properties" without it; the device tree of the IPSW (DeviceTree.j42dap,
    /chosen/manifest-properties) carries 20 UnusedIntegerProperty of 8 zero bytes, 20
    UnusedBooleanProperty of 4 and 10 UnusedStringProperty of 64.
    """
    _, children = parse_tree(build())
    _props, chosen_children = children["chosen"]
    props, kids = chosen_children["manifest-properties"]
    assert props.pop("name") == b"manifest-properties\0"
    assert kids == {}
    placeholders = {
        f"Unused{kind}Property{index}"
        for kind, count, _size in MANIFEST_PROPERTY_SLOTS
        for index in range(count)
    }
    assert len(placeholders) == 50
    assert set(props) == placeholders | {name for name, _value in MANIFEST_PROPERTIES_OF_OURS}
    for kind, count, size in MANIFEST_PROPERTY_SLOTS:
        for index in range(count):
            assert props[f"Unused{kind}Property{index}"] == bytes(size)
    assert read_prop(build(), "/chosen/manifest-properties", "UnusedStringProperty9") == bytes(64)


@pytest.mark.parametrize("build", [pi5_adt, virt_adt], ids=["pi5", "virt"])
def test_manifest_properties_carry_a_boot_nonce_hash_of_our_own(build: Callable[[], bytes]) -> None:
    """/chosen/manifest-properties/BNCH: 48 bytes of our own, the same at every build.

    com.apple.security.AppleImage4 looks the node up with SecureDTLookupEntry() and
    reads BNCH in it, a length of 48 in and out; it panics "failed to read boot nonce
    hash: secure boot level = 0: 2" when the property is missing, which it tolerates
    only at a security level other than 0.  The device tree of the IPSW has only the
    placeholders there, and nothing of Apple's is the source of ours: the value is the
    SHA-384 of one sentence of ours, as the author accepted
    (docs/decisions/0012-resume-behind-two-gates.md, point 4).
    """
    value = read_prop(build(), "/chosen/manifest-properties", "BNCH")
    assert value is not None
    assert len(value) == 48
    assert value == hashlib.sha384(BNCH_SENTENCE).digest()
    assert dict(MANIFEST_PROPERTIES_OF_OURS) == {"BNCH": value}
    # Not a property of /chosen itself: the kext reads it in the node.
    assert read_prop(build(), "/chosen", "BNCH") is None


@pytest.mark.parametrize("build", [pi5_adt, virt_adt], ids=["pi5", "virt"])
def test_tree_carries_an_empty_product_node(build: Callable[[], bytes]) -> None:
    """/product: a node of its own, and nothing in it yet.

    com.apple.security.AppleImage4 looks the node up by its path and stops with "failed to
    get ephemeral data mode property: 19" (ENODEV) without it; the property it reads there,
    ephemeral-data-mode, may be missing. On a device of Apple's the boot loader builds the
    node at each boot, and the tree of the IPSW keeps no trace of it (docs/ipsw.md).
    """
    _props, children = parse_tree(build())
    product_props, product_children = children["product"]
    assert product_props == {"name": b"product\0"}
    assert product_children == {}


def test_tree_names_no_effaceable_storage_only_when_asked() -> None:
    """/defaults/no-effaceable-storage: only when a boot asks for it.

    ios-sweet carries it with its system keybag of the root. The property is Apple's; the
    author decided on 2026-12-07 to carry it (docs/open-questions.md, Q94). Under QEMU the
    file alone passed the boot task `keybag` (docs/facts.md, "The root of the interface by
    the card").
    """
    assert read_prop(pi5_adt(), "/defaults", "no-effaceable-storage") is None

    tree = build_adt(PI5, no_effaceable_storage=True)

    assert read_prop(tree, "/defaults", "no-effaceable-storage") == u32(1)
    assert has_no_effaceable_storage(tree)
    assert not has_no_effaceable_storage(pi5_adt())


@pytest.mark.parametrize(
    ("build", "board"), [(pi5_adt, PI5), (virt_adt, QEMU_VIRT)], ids=["pi5", "virt"]
)
def test_tree_carries_a_machine_identifier_of_ours_only_when_asked(
    build: Callable[[], bytes], board: Board
) -> None:
    """/chosen/unique-chip-id and /chosen/chip-id: only when a boot asks for them.

    XNU derives IOPlatformUUID only from these two properties (generatePlatformUUID(),
    iokit/Kernel/IOPlatformExpert.cpp); without them configd of tvOS waits forever in
    gethostuuid() (under QEMU, 2026-12-07). The 8 bytes are ours, made up, the identifier
    of no device; 0x7000 is the chip of the Apple TV of the IPSW (AppleTV5,3). The author
    decided on 2026-12-07 to carry them (docs/open-questions.md, Q92).
    """
    assert read_prop(build(), "/chosen", "unique-chip-id") is None
    assert read_prop(build(), "/chosen", "chip-id") is None
    assert not has_machine_identifier(build())

    tree = build_adt(board, machine_identifier=True)

    assert read_prop(tree, "/chosen", "unique-chip-id") == MACHINE_UNIQUE_CHIP_ID
    assert read_prop(tree, "/chosen", "unique-chip-id") == bytes.fromhex("d6410a22f39128ad")
    assert len(read_prop(tree, "/chosen", "unique-chip-id") or b"") == 8
    # chip-id: 4 bytes little-endian, as XNU reads it.
    assert read_prop(tree, "/chosen", "chip-id") == u32(MACHINE_CHIP_ID)
    assert read_prop(tree, "/chosen", "chip-id") == MACHINE_CHIP_ID.to_bytes(4, "little")
    assert read_prop(tree, "/chosen", "chip-id") == bytes.fromhex("00700000")
    assert has_machine_identifier(tree)
    # Without the option the tree is byte for byte as before.
    assert build_adt(board, machine_identifier=False) == build_adt(board)
