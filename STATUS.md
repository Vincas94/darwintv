# DarwinTV status

**Snapshot:** 2026-12-05 · **Phase:** pre-alpha · **XNU on a Pi 5:** not yet.

**Test target (HIL bench, branch `hil/pi5-bringup`):** Raspberry Pi 5 Model B, 4 GB, board
revision `c04171` (rev 1.1, Sony UK), bootloader `086b83e3`, FT232R adapter on the PiKVM's
`/dev/ttyUSB0`, first boot from **TFTP** served by the PiKVM at `192.168.77.1` over a direct
Ethernet link. Power and HDMI capture go through the PiKVM; the log of every run is
`HIL_JOURNAL.md`. (The first snapshot named another unit, 8 GB `d04171`.)

This is the first file a new contributor or AI agent should read. It separates what is built
from what is assumed, and lists what is blocked on hardware.

## What exists and is verified in this repo

| Item | State | Evidence |
|---|---|---|
| Host tooling | works | `pytest` (35 tests), `ruff`, `shellcheck`, `clang-format`, `mkdocs --strict` |
| ADT writer | works | `tools/adt/adt.py`, one table per board (`pi5`, `virt`); the `virt` tree is read by the real kernel under QEMU |
| IPSW listing/extraction | works on local ZIPs | `tools/ipsw/extract.py`, tests |
| M1 loader | builds | `make loader BOARD=pi5`, `qemu-raspi4b`, `qemu-virt`, `qemu-virt-dtb`; 20 KB raw image (banner, firmware device tree, payload validator, XNU handoff) |
| M1 loader on QEMU | **verified** | `raspi4b` banner (local QEMU 11 and CI `virt`); `qemu-virt-dtb` boots it with a device tree at the Pi firmware's load address |
| M1 loader on hardware | **not run** | the bootloader's own log is captured on the bench (`HIL_JOURNAL.md` E1, E2); the loader has not been given a boot medium yet |
| M2 loader handoff | **verified under QEMU, with XNU** | segments copied, ADT patched, `boot_args` built (the device tree at its kernel address), jump at EL1 with `x0` = `boot_args`; a test stub checks XNU's image-mapping rule from `start.s` (`xnu layout: ok`) (`make testpayload`), and the real `BCM2712` kernel boots through it to its banner |
| Payload packer/validator | works | `tools/payload`; a real Mach-O round-trips, a flat binary can be wrapped as one |
| HIL bench harness | works on the real bench | `hil_tools/`: `hil-power`, `hil-uart` and `hil-screen` were exercised on the bench on 2026-12-05; `hil-deploy status` reads the PiKVM's TFTP root (still empty: no set pushed yet) |
| XNU patches, build series | 0001–0013 applied | what makes the published tree compile and link; none of it is Pi 5 work (`docs/patches.md`) |
| XNU build | **builds**, no KDK | `scripts/build-xnu.sh -j8 [MACHINE_CONFIGS=BCM2712]`: `xnu-8796.141.3` + `patches/` on the bench Mac with Xcode 27.2; about 1.5 min a configuration (`docs/building-xnu.md`) |
| XNU under QEMU | **process 1 reached** | `RELEASE_ARM64_BCM2712` (10.2 MB, no undefined symbol) on the `virt` machine: its GIC line, `Darwin Kernel Version`, a platform expert, the timer's interrupt taken (QEMU's own exception trace), the RAM disk `md0` mounted as root, `load_init_program`, and a static program running as process 1 (`docs/building-xnu.md`, "Boot it under QEMU") |
| XNU patches, board series | 0014–0030 applied | PL011 console, `BCM2712` machine configuration, platform expert, random numbers without the crypto module, GICv2 timer, the pthread kernel component, a RAM-disk root, what the first process needs; `docs/patches.md` |
| tvOS IPSW extraction | researched, not automated | `docs/ipsw.md`; `OS`/DeviceTree roles verified from the ZIP |
| tvOS root image | not built | `tools/rootfs/README.md` is the plan; `scripts/make-rootfs.sh` exits 2 |
| Pi 5 network boot | host and PiKVM ready, not hardware-tested | `docs/network-boot.md`; DHCP + TFTP provisioned on the PiKVM (`hil setup`), set pushed with `hil-deploy`; EEPROM `BOOT_ORDER=0xf12` not applied yet |
| TFTP DTB | fetched from a pinned firmware commit | `make fetch-dtb`; `raspberrypi/firmware` `d38af811`, blob `8a2e69fd…` (the first pin, `30c8179…`, went stale) |
| Hardware facts | catalogued with confidence | `docs/facts.md` — read the confidence column; the bench unit has its own table |
| Open research | listed | `docs/open-questions.md` |
| Prior-art/plan review | recorded | BCM2837 support and the newer BCM2712 branch in `docs/facts.md`, ADR 0009, and the [review addendum](https://github.com/Vincas94/darwintv/blob/main/docs/research/2026-11-08-review-addendum.md) |

## What is not done

- IOKit matching never completes on the `BCM2712` kernel under QEMU: two waits of 30 s per boot
  come back empty although the platform expert exists, so no driver can match (`patches/0031`
  onward, Q35).
- The root is a RAM disk that holds one static executable; there is no console input. No
  interrupt reaches the kernel but the timer's, and nothing starts a secondary CPU.
- No XNU kernel has run on a Pi 5 yet.
- No crypto module: `read_random()` draws from the early generator for good, seeded by the
  loader; nothing can be code-signed.
- The loader's handoff has never run on the Pi 5: it needs the first network boot.
- No SDHCI, HFS+, framebuffer, HID or RP1 driver.
- No tvOS root image or `PineBoard` run.

## The bench

The Pi 5's SD card holds a NAS OS. Its owner took the card out during the afternoon of
2026-12-05, put it back in the evening and delegated the following night to autonomous testing:
power cycles, the `BOOT_ORDER` write, and risks on the card were accepted. What ran and where the
bench was left is in `HIL_JOURNAL.md`.

1. Boot the NasPi card under UART capture, read the EEPROM config and the bootloader release
   the installed `rpi-eeprom` package would flash.
2. Apply `BOOT_ORDER=0xf12` (and nothing else) with an image of the **same** release.
3. First network boot: DHCP and TFTP from the PiKVM, `DarwinTV loader` banner, then the handoff
   stub (`build/netboot/darwintv/`), then the `BCM2712` kernel
   (`build/xnu-pi5/payload.step2.bin`).
4. From that boot: the firmware's `/memory` and `/reserved-memory` (Q4), `CNTFRQ_EL0` (Q29),
   `CTR_EL0` (Q32), the TFTP file flow (Q7, Q8, Q30, Q31), the GIC (Q5), how far XNU gets.
5. Still later on hardware: UART clock and faster baud rates (Q1, Q2).

## Immediate task queue

1. **First boot on the Pi 5:** the sequence above, delegated for the night of 2026-12-05.
2. **BCM2712, step 4:** IOKit matching, then a root with many files, console input and a static
   shell under QEMU (`patches/0031` onward).
3. **Fact pass:** replace every `C` confidence row in `docs/facts.md` that the board can answer.
4. **macOS build job in CI:** `.github/workflows/xnu.yml` only applies the series on Linux.

## Confidence legend

Used in `docs/facts.md` and `docs/open-questions.md`:

- **A — primary source.** Datasheet, DTS line, XNU source, measured on hardware, or a directly
  inspected file (e.g. IPSW central directory).
- **B — strong secondary source.** Documentation, upstream project behavior, or a well-supported
  inference from an A fact.
- **C — unverified assumption.** Must be checked before it is relied on.

## Read next

1. `docs/facts.md` — what is known, with sources and confidence.
2. `docs/open-questions.md` — what is not known and how to answer it.
3. `docs/ai-handoff.md` — how to continue without guessing.
4. `docs/patches.md` — the kernel patch plan.
5. `docs/hardware/test-rig.md` — fill in your actual hardware.
