# DarwinTV status

**Snapshot:** 2026-12-06 · **Phase:** pre-alpha · **XNU on a Pi 5:** a root shell on the serial
console (2026-12-06, 09:43 Atlantic time).

**Test target (HIL bench, branch `hil/pi5-bringup`):** Raspberry Pi 5 Model B, 4 GB, board
revision `c04171` (rev 1.1, Sony UK), bootloader `086b83e3`, FT232R adapter on the PiKVM's
`/dev/ttyUSB0`, boot from **TFTP** served by the PiKVM at `192.168.77.1` over a direct Ethernet
link. The EEPROM tries the network first since 2026-12-05 (`BOOT_ORDER=0xf12`, the upper slot;
the lower one keeps `0xf461`). Power and HDMI capture go through the PiKVM; the log of every run
is `HIL_JOURNAL.md`. (The first snapshot named another unit, 8 GB `d04171`.)

This is the first file a new contributor or AI agent should read. It separates what is built
from what is assumed, and lists what is blocked on hardware.

## What exists and is verified in this repo

| Item | State | Evidence |
|---|---|---|
| Host tooling | works | `pytest` (42 tests), `ruff`, `shellcheck`, `clang-format`, `mkdocs --strict` |
| ADT writer | works | `tools/adt/adt.py`, one table per board (`pi5`, `virt`); the `virt` tree is read by the real kernel under QEMU, the `pi5` tree by the real kernel on the board |
| IPSW listing/extraction | works on local ZIPs | `tools/ipsw/extract.py`, tests |
| tvOS IPSW | on the bench Mac, verified | `../darwintv-apple/AppleTV5,3_16.6_20M73_Restore.ipsw`, outside the repository: 3,887,550,686 bytes, archive intact, SHA-256 equal to the published one; the system volume mounted read-only and inventoried; the device tree records decoded (`docs/ipsw.md`) |
| M1 loader | builds | `make loader BOARD=pi5`, `qemu-raspi4b`, `qemu-virt`, `qemu-virt-dtb`; 20 KB raw image (banner, firmware device tree, payload validator, XNU handoff, FP/SIMD on before the jump); at `0x80000` for the stock path of the Pi 5 firmware |
| M1 loader on QEMU | **verified** | `raspi4b` banner (local QEMU 11 and CI `virt`); `qemu-virt-dtb` boots it with a device tree at the Pi firmware's load address |
| M1 loader on hardware | **verified** | its banner on the Pi 5's UART in the captures of the night; on the stock path at `0x80000` since 04:43 (`HIL_JOURNAL.md`, entry of 2026-12-05 23:20) |
| M2 loader handoff | **verified under QEMU and on the Pi 5** | segments copied, ADT patched, `boot_args` built, jump at EL1 with `x0` = `boot_args`; the test stub ends in `payload done` on the board (+24.5 s), and the real `BCM2712` kernel boots through it |
| Payload packer/validator | works | `tools/payload`; a real Mach-O round-trips, a flat binary can be wrapped as one |
| HIL bench harness | works on the real bench | `hil_tools/`: `hil-power`, `hil-uart`, `hil-screen` and `hil-deploy` exercised on 2026-12-05 and 2026-12-06; `hil setup` installs the DHCP + TFTP service on the PiKVM (uninstalled at the end of a run); `hil eeprom apply` refuses on this bench, the change was made by hand |
| Console input of the bench | **verified on hardware** | `hil-uart --send TEXT --at SEC` types through the capture, which holds the port: `dtv-fork` and `dtv-echo` typed at the prompt of the Pi 5 ran on the board on 2026-12-06 10:07 (Q38 closed); `hil-deploy --empty` leaves the TFTP root without a `kernel8.img` (09:45) |
| XNU patches, build series | 0001–0013 applied | what makes the published tree compile and link; none of it is Pi 5 work (`docs/patches.md`) |
| XNU build | **builds**, no KDK | `scripts/build-xnu.sh -j10 MACHINE_CONFIGS=BCM2712`: `xnu-8796.141.3` + `patches/` on the bench Mac with Xcode 27.2 (`docs/building-xnu.md`) |
| XNU under QEMU | **root shell** | `RELEASE_ARM64_BCM2712` (10.2 MB, no undefined symbol) on the `virt` machine: the RAM disk `md0` mounted as root, `/sbin/launchd` of the image running four test programs (fork, exec, a pipe, threads), then a shell on the serial console at boot +0.55 s; input through the boot argument `serial=3` (`docs/building-xnu.md`) |
| XNU patches, board series | 0014–0040 applied | PL011 console, `BCM2712` machine configuration, platform expert, GICv2 timer, libpthread in the kernel, a RAM-disk root, PAN, IOKit matching, MD5 and Apple's msdosfs in the kernel; 0035 the `isb` after the FP/SIMD enable (validated on the board at 10:41 with a loader that enables nothing); 0036 a PRNG of the kernel (ported from ios-sweet 0014, MIT; the board prints its line at 10:43); 0037 and 0038 the two exports the prelinking kit needs (taken from XnuPrelink, BSD-2-Clause-Patent); 0039 the RAM the loader withholds, never released to the free lists (the board prints `reserved ranges: 1, 768 pages withheld` at 12:50); 0040 the slid window of a native prelink (under QEMU a prelinked kext runs its module start); `docs/patches.md` |
| XNU on the Pi 5 | **root shell** | 2026-12-06 09:43: `Darwin Kernel Version 22.6.0` at boot +40.055 s, `launchd: process 1, pid 1`, the four test programs of the RAM disk (fork, exec, a pipe, threads) and `dtv# ` at +40.6 s, over the network; the same image with the bare `dtv-init` ticks every 2 s (09:41). The process 1 of the first boot (04:46) died of a SIGBUS: the stack pointer's alignment (Q36, closed); `logs/uart_20261206-094209.log`, quoted in `HIL_JOURNAL.md`. At 10:41 the kernel of patch 0035 printed its banner with a loader that enables no FP/SIMD (its own `isb`), and at 10:43 the kernel of 0036 installed its PRNG: `logs/uart_20261206-104044.log`, `logs/uart_20261206-104318.log`. At 12:50 the kernel of 0039 took the whole memory of the board: `mem 0xfd000000`, `ram end 0x100000000`, `vm_page_bootstrap: 255606 free pages`, the hole withheld (768 pages), and `dtv-fork` typed at the prompt answered: `logs/uart_20261206-124956.log` (Q37 closed) |
| tvOS root image | not built | `tools/rootfs/README.md` is the plan; `scripts/make-rootfs.sh` exits 2; the system volume of tvOS 16.6 is APFS, so its files are to be copied into an HFS+ root (`docs/ipsw.md`) |
| Pi 5 network boot | **verified on hardware** | DHCP at +15.8 s with the PXE vendor option, then TFTP from the PiKVM: 10 MB in 2.94 s (`docs/network-boot.md`) |
| TFTP DTB | fetched from a pinned firmware commit | `make fetch-dtb`; `raspberrypi/firmware` `d38af811`, blob `8a2e69fd…` |
| Hardware facts | catalogued with confidence | `docs/facts.md`: the bench unit has its own table, filled on 2026-12-05 and 2026-12-06; the probe payload read the GIC, the SDHCI controller, the PCIe root complex and the AON GPIO on the board on 2026-12-06 at 10:16 (Q5 closed) |
| The loader on the Pi 5 | **reads the firmware's tree** | since 2026-12-06 10:58: the cells in use, `/psci` (`smc`), the four cores (`0x0` to `0x300`), the interrupt of the console (INTID 153) and the total of the banks (`0xff400000`); no secondary enters it; 83 host tests on the reader (`bootloader/src/fdt.c`, `tests/test_loader_fdt.py`) |
| Display on the Pi 5 | **first pixels on HDMI** (2026-12-06 11:11) | the framebuffer the EEPROM bootloader sets (`0x3f400000`, 1920×1080, 32 bpp, over the network) stays live after the handoff: the test stub painted four bands and the capture shows them (`logs/screen_20261206-111148.jpg`). `start4.elf` is never loaded; the framebuffer is not in the tree (Q50). No kernel driver yet |
| Road B for the root of tvOS (ADR 0011) | **gate B0 passed** (2026-12-06, on the host) | XnuPrelink emits a prelinked image from our kernel and the kernelcache of tvOS 16.6: 9 kexts for the APFS root set, 12,856 binding sites, none unresolved. The packer takes such a kernel. **B1: not passed (2026-12-06, under QEMU)**: since patch 0040 a prelinked kext runs its module start; `AppleImage4` then panics four times in a row for want of facts of `/chosen`. Three are answered with the values of the IPSW's own tree (`crypto-hash-method`, `mix-n-match-prevention-status`, the node `manifest-properties`); the fourth, the boot nonce hash `BNCH`, has no source in the IPSW and waits for a decision (Q53) (`docs/patches.md`, "Under QEMU (gate B1)") |
| Open research | listed | `docs/open-questions.md` |
| The other ports of XNU | surveyed, cloned, decided | `docs/research/2026-12-06-comparable-projects.md` and three notes; `make refs` clones the references (ignored); ADR 0010 ports the patches of `ios-sweet` from `0035` |

## What is not done

- No program has written to a page of the upper bank on the board on purpose: the kernel counts
  the whole memory since 12:50 (Q37 closed), and a test that writes and reads a page above
  `0x40000000` is still to run.
- No interrupts for drivers, no secondary CPU, no entropy source measured on the board (Q49).
- No SDHCI (the firmware leaves the slot powered, the SD clock disabled, nothing signalled:
  `docs/facts.md`, "microSD controller as the firmware leaves it"), HFS+, framebuffer (the
  bootloader's is proven live; the kernel does not draw in it), HID or RP1 driver (the firmware
  leaves the PCIe link down: Q23).
- No tvOS root image; `PineBoard` has never run.

## The bench

The Pi 5's SD card held a NAS OS (NasPi, Debian 13) until 2026-12-06. Its owner took the card out
during the afternoon of 2026-12-05, put it back in the evening and delegated the following night
to autonomous testing: power cycles, the `BOOT_ORDER` write, and risks on the card were accepted.
What ran and where the bench was left is in `HIL_JOURNAL.md`.
On 2026-12-06 a card of its own was prepared for DarwinTV (a 16 GB card: a FAT32 boot volume
with the loader and a known-good payload, an empty HFS+ volume for the root; `HIL_JOURNAL.md`,
the entry of 08:10), and it is in the Pi 5 since the morning; the NAS card is out of the board.
Which card is in the Pi 5 is still read on the UART at the start of a session (`DarwinTV
loader` against the lines of the NAS OS: the entry of 09:20 shows the boot).

What the night settled, and what stays:

1. The EEPROM tries the network first. That is the only EEPROM write of the project; the
   bootloader was not updated, and it must not be: the `rpi-eeprom` package of the NAS OS is
   newer than the installed release.
2. The network boot works from the PiKVM's TFTP root, with the stock firmware path: no armstub.
3. XNU boots on the board through the loader, which enables FP/SIMD before the jump.
4. The NAS OS boots again when nothing is served (proven at 06:39: `NasPi login:` at boot
   +141.7 s); the service is uninstalled at the end of a run, and the Pi 5 is left off from the
   plug.

## Immediate task queue

1. **The loader and the serial input, before the kernel series:** the `ram end` of the loader,
   which runs over a reservation of the firmware (Q39); what the loader reads of the firmware
   tree for the cores, PSCI and the UART's interrupt (A0 of `NEXT_TASK.md`). The stack
   alignment of process 1 (Q36) and the serial input (Q38) are closed.
2. **Port from the ecosystem** (ADR 0010): the plan of `docs/patches.md` from `0035`, with the
   upstream number beside each patch: the `isb`, the PRNG, driver interrupts, secondary CPUs,
   HFS+, SHA-1 and SHA-384/512, AMFI with entitlements.
3. **The tvOS root**: copy the files of the APFS system volume into an HFS+ root, with the
   identity of `AppleTV5,3` in the ADT, following the recipe of ios-sweet; a short study first
   (what UniXNU takes from the kernelcache against a root of our own).
4. **The storage** (SDHCI, then the root on the card), after a test of a page of the upper bank.
5. **Fact pass:** replace every `C` row of `docs/facts.md` that the board can answer.
6. **macOS build job in CI:** `.github/workflows/xnu.yml` only applies the series on Linux.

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
5. `docs/research/2026-12-06-comparable-projects.md` — what the other ports solved.
6. `docs/hardware/test-rig.md` — fill in your actual hardware.
