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
- The board patch series is planned from `patches/0014`. `docs/patches.md` lists the build series
  that exists (0001–0013) and puts the console before the interrupt controller, because the
  kernel banner needs no interrupt.

### Fixed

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
