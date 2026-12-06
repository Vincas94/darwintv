# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Branch `hil/pi5-bringup`, 2026-12-05:

### Added

- HIL bench harness (`hil_tools/`): four non-interactive tools run from the host (`hil-power`,
  `hil-uart`, `hil-screen`, `hil-deploy`), PiKVM provisioning (`hil setup`: static `eth0`, dnsmasq
  DHCP + TFTP bound to it), and the one-command loop `hil run`. Bench addresses and passwords
  live in a gitignored `hil.env`.
- `HIL_JOURNAL.md`: every run on the real Pi 5, dead ends, and the plan for the EEPROM change.
- The loader reads the firmware device tree (`/memory`, `/reserved-memory`, the reservation
  block, `/chosen`), reports the memory map and `CNTFRQ_EL0`, and takes the payload from
  `/chosen/linux,initrd-start` when the firmware loaded one.
- The loader hands off to XNU: segments copied to `phys_base + 16 KiB`, ADT patched
  (`dram-base`, `dram-size`, `timebase-frequency`, `random-seed`), `boot_args` built, jump at
  EL1 with `x0` = physical `boot_args`. Checked under QEMU with a test stub (`make testpayload`).
- Board `qemu-virt-dtb`: the `virt` machine booted the way the Pi firmware boots (raw image,
  device tree in `x0`). `tools/payload/macho.py` wraps a flat binary as a Mach-O.
- Cross-compilation on macOS through Android NDK wrappers (`hil_tools/cross/`).
- `docs/research/2026-12-05-xnu-8796-boot-contract.md` and
  `docs/research/2026-12-05-xnu-on-pi-reference.md`.
- Facts measured on the bench unit (4 GB, `c04171`, bootloader `086b83e3`, boot timings, what
  `SD_OC: 0` really means) in `docs/facts.md`.
- XNU build without the KDK: `scripts/build-xnu.sh` compiles `xnu-8796.141.3` plus
  `patches/0001`–`0013` with Xcode 27.2 alone into `RELEASE_ARM64_BCM2837` (9.6 MB, no undefined
  symbol, 92 s on an M4). `scripts/xnu/deps.sh` replaces what the KDK ships: an SDK overlay,
  `availability.pl`, `libfirehose_kernel.a` compiled from libdispatch, `libcc_kext.a` from Xcode.
  The kernel is not booted, and `BCM2837` is not the Pi 5's SoC.
- BCM2712 port, first step (`patches/0014`–`0018`): the `BCM2712` machine configuration of XNU
  (`-mcpu=cortex-a76`, 16 KiB pages), a PL011 console that takes its address from the device
  tree, and three fixes the published tree needs to reach its banner. Under QEMU `virt` the
  kernel prints `Darwin Kernel Version` and stops at `Unable to find driver for this platform`.
  Nothing has run on a Pi 5.
- BCM2712 port, second step (`patches/0019`–`0021`): a platform expert in the kernel, matched by
  the root `compatible` of the Pi 5 and of the QEMU `virt` tree; the kernel's random numbers
  without the crypto module; the timer's interrupt taken through a GICv2 driver of pexpert, as an
  IRQ. Under QEMU the kernel reaches `bsd_init` and stops at the pthread panic.
- `tools/adt/adt.py` takes a board: `--board pi5` (the default) or `--board virt`; the tests
  parse the tree and check what XNU reads before its first panic.
- The loader prints `CTR_EL0` (`ctr:`), the cache line sizes the kernel assumes for the board.
- The loader prints `ID_AA64MMFR1_EL1`, `ID_AA64ISAR0_EL1` and `ID_AA64PFR0_EL1` (`mmfr1:`,
  `isar0:`, `pfr0:`): PAN, the architected random number generator and the exception levels the
  core reports.
- BCM2712 port, third step (`patches/0022`–`0030`): the kernel half of libpthread linked into the
  kernel image (`scripts/xnu/deps.sh` builds it from Apple's published libpthread), mockfs built,
  a RAM disk as root, a static executable as the first process, and the fixes the boot needed on
  the way (no Fast Open without the crypto module, SHA-256 from the kernel's own corecrypto, PAN).
  Under QEMU `virt` the kernel mounts the RAM disk, runs `/sbin/launchd` and a static program
  prints as process 1.
- `tools.payload pack --ramdisk FILE`: the RAM disk as the last segment of the payload, named in
  the ADT as the root device; `--board virt|pi5` chooses the addresses and the timebase.
- `tools/init/dtv-init`: a static arm64 program (`make -C tools/init`) that opens the console and
  ticks; the first userland process of the port.
- `docs/research/2026-12-06-pi5-storage-pcie-rp1.md`: the microSD slot, the PCIe root complexes
  and RP1 read from the firmware's device tree and from the Linux sources at the commit that
  built it (`raspberrypi/linux` `c9052a63`). The slot is the SoC's own SDHCI controller on SPI
  273 (`sdhci-brcmstb.c`), so the microSD driver does not wait for PCIe; RP1 is `1de4:0001` on
  `pcie2`, its interrupts MSI-X through `mip0` on SPIs 128 to 191. Rows added to `docs/facts.md`
  and `docs/hardware/pi5.md`; Q16 and Q23 are partly answered.
- A read-only probe of the test payload (`bootloader/test/probe.c`, `make testpayload
  VARIANT=probe`): it prints, one register a line, the state in which the firmware leaves the
  GIC-400, the core's system registers and, on the Pi 5, the always-on GPIO block, the SDHCI
  controller with its `cfg` block, the PCIe root complex `pcie2` and its two reset controllers,
  and writes nothing. The stub built without `VARIANT` is unchanged byte for byte. The GIC lines
  are checked under QEMU `virt`; the Pi 5 blocks have not run on a board.
- The loader enables floating point and SIMD at EL1 just before the jump to the kernel, and the
  test stub prints what it left (`cpacr:`). XNU's `start.s` enables them with one write to
  `CPACR_EL1` and no context synchronization event after it; QEMU applies the write at once, and
  on the bench Pi 5 the kernel took an SIMD trap from kernel mode in its first instructions and
  printed nothing (9 boots, `HIL_JOURNAL.md`). Under QEMU the stub reads `0x300000`.
- The loader can be built for `0x80000`, the address the Pi 5 firmware gives an arm64 kernel
  when nothing says otherwise: `make BOARD=pi5 LOAD_ADDR=0x00080000 BUILD_NAME=pi5-0x80000`.

### Changed

- `xnu-on-pi` is 23 commits on top of `xnu-12377.121.6`; the "33 ahead, merge base
  `xnu-8796.101.5`" of the compare view counts 10 release snapshots. `docs/facts.md`,
  `docs/patches.md`, `docs/building-xnu.md`, `docs/tvos.md` and a dated note under ADR 0009.
- `make qemu` passes a `qemu-*` `BOARD` to the runner; before, every board ran `raspi4b`.
- The network-boot configs set `arm_64bit=1` and say the file is served at the TFTP root.
- `make testpayload BOARD=pi5` builds the handoff stub for the Pi 5.
- `check-yaml` checks syntax only: it could not build mkdocs-material's `!!python/name:` tag.
- `trailing-whitespace` and `end-of-file-fixer` skip `patches/`: they rewrote the 13 patch files
  in place (blank context lines of a unified diff are one space long).
- The board patch series is planned from `patches/0031`. `docs/patches.md` lists the build series
  (0001–0013) and the three steps of the board series (0014–0030), and puts IOKit matching
  before the interrupt controller, because no driver matches while it never completes.
- `scripts/build-xnu.sh`: a make variable that names one of its settings (`MACHINE_CONFIGS=BCM2712`
  for instance) can be given as an argument; the board define of the library the script compiles
  itself follows the first machine configuration.

### Fixed

- The row "Firmware base DTB" of `docs/facts.md` said the pinned device tree has no `/chosen` and
  no `/reserved-memory`. The file of `d38af811` has both: `/chosen` with `bootargs` and
  `stdout-path`, `/reserved-memory` with the 512 KiB reserved for TF-A and a 64 MiB CMA pool. It
  has no `/memreserve/` entry.
- The loader gave XNU a `virtBase` one page above the page below the kernel image, and the
  packer took a fixed `virt_base` (`0xfffffff006000000`) instead of the kernel's own header
  address. XNU maps its image as `VA = virtBase + (PA - physBase)`, so a real kernel would have
  run 16 KiB off. The test stub now checks that rule: with the old loader it reports
  `xnu layout: WRONG by 0x4000`.
- The kernel is loaded at `0x03000000`, no longer `0x02000000`. XNU maps its image with whole
  32 MiB blocks whose index comes from the virtual address, and its link base
  (`0xfffffff007000000`) is 16 MiB into a block: the physical base has to be too. The loader
  refuses a base that does not line up.
- `make fetch-dtb`: the blob pin was stale. It now fetches from a pinned `raspberrypi/firmware`
  commit and no longer depends on GNU `stat`.
- The loader handed XNU the device tree as a physical address. XNU keeps `boot_args.deviceTreeP`
  as it is given and still reads the tree after the identity map is gone, so the kernel was
  silent. The tree is handed over at its kernel address, `virtBase + (ADT − physBase)`. Found
  with the first real kernel under QEMU; `docs/facts.md` and `docs/boot-flow.md` said the
  opposite and are corrected.

Earlier entries:

### Added

- Initial repository scaffold: docs, ADRs, CI, devcontainer, AI-agent instructions.
- Architecture, hardware and tvOS research notes.
- Apple Device Tree writer and IPSW listing tools.
- M1 bare-metal AArch64 loader: EL3/EL2→EL1, PL011 console, Pi 5 and QEMU targets.
- Update workflow: FAT32 boot files, separate `payload.bin`, incremental root updates, A/B slots.
- Large-image strategy: block-backed root, RAM-disk bring-up path, U-Boot/EDK2 first stage.
- Testing strategy: test pyramid, QEMU-first, fast hardware smoke, UART as fallback.
- Ethernet-first network boot loop, TFTP tree helper, and Pi 5 vs phone comparison.
- Status, canonical facts, open questions, AI handoff, XNU build, IPSW, patch, glossary,
  test-rig, safety and CI docs.
- `qemu-virt` loader target; anchored `.gitignore` so `tools/ipsw` and `tools/rootfs` are tracked.
- Payload format, packer/inspector (`tools/payload`), 6 tests, and loader-side CRC/bounds validation.
- TFTP first-boot EEPROM config, no-payload M1 config, and the detected host/network values.
- QEMU smoke CI for `virt` with a synthetic payload; `raspi4b` local target; dependency/action bumps.
- Host TFTP server (`tftp-hpa`/`tftpd.socket`), publish helper, and UFW rule.

## [0.0.1] - 2026-11-08

### Added

- Project created as a fresh repository rather than a fork of an existing port.
