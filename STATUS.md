# DarwinTV status

**Snapshot:** 2026-12-06 · **Phase:** pre-alpha · **XNU on a Pi 5:** boots to its first userland
process (2026-12-06, 04:46 Atlantic time).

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
| XNU patches, build series | 0001–0013 applied | what makes the published tree compile and link; none of it is Pi 5 work (`docs/patches.md`) |
| XNU build | **builds**, no KDK | `scripts/build-xnu.sh -j10 MACHINE_CONFIGS=BCM2712`: `xnu-8796.141.3` + `patches/` on the bench Mac with Xcode 27.2 (`docs/building-xnu.md`) |
| XNU under QEMU | **root shell** | `RELEASE_ARM64_BCM2712` (10.2 MB, no undefined symbol) on the `virt` machine: the RAM disk `md0` mounted as root, `/sbin/launchd` of the image running four test programs (fork, exec, a pipe, threads), then a shell on the serial console at boot +0.55 s; input through the boot argument `serial=3` (`docs/building-xnu.md`) |
| XNU patches, board series | 0014–0034 applied | PL011 console, `BCM2712` machine configuration, platform expert, GICv2 timer, libpthread in the kernel, a RAM-disk root, PAN, IOKit matching, MD5 and Apple's msdosfs in the kernel; `docs/patches.md` |
| XNU on the Pi 5 | **boots; process 1 exits** | 2026-12-06 04:46: `Darwin Kernel Version 22.6.0` at boot +27.089 s, the platform expert, `BSD root: md0`, a first line from process 1, then `pid 1 exited -- exit reason namespace 2 subcode 0xa` and the panic `initproc failed to start` at +27.457 s; one CPU; `logs/uart_20261206-044604.log`, quoted in `HIL_JOURNAL.md` |
| tvOS root image | not built | `tools/rootfs/README.md` is the plan; `scripts/make-rootfs.sh` exits 2; the system volume of tvOS 16.6 is APFS, so its files are to be copied into an HFS+ root (`docs/ipsw.md`) |
| Pi 5 network boot | **verified on hardware** | DHCP at +15.8 s with the PXE vendor option, then TFTP from the PiKVM: 10 MB in 2.94 s (`docs/network-boot.md`) |
| TFTP DTB | fetched from a pinned firmware commit | `make fetch-dtb`; `raspberrypi/firmware` `d38af811`, blob `8a2e69fd…` |
| Hardware facts | catalogued with confidence | `docs/facts.md`: the bench unit has its own table, filled on 2026-12-05 and 2026-12-06 |
| Open research | listed | `docs/open-questions.md` |
| The other ports of XNU | surveyed, cloned, decided | `docs/research/2026-12-06-comparable-projects.md` and three notes; `make refs` clones the references (ignored); ADR 0010 ports the patches of `ios-sweet` from `0035` |

## What is not done

- Process 1 (`dtv-init`) exits right after its first line on the Pi 5 with a SIGBUS (exit reason
  namespace 2, subcode `0xa`), not proven for certain (Q36): there is no shell on the board
  while this lasts. Lead of 2026-12-06: ios-sweet met the same SIGBUS on the phone and not under
  QEMU, and fixed it by aligning `sp` to 16 bytes at the entry of its init; ours
  (`tools/init/dtv_start.S`) does not.
- The kernel works around nothing itself: the `isb` after the FP/SIMD enable is still to be
  written in XNU (`patches/0035`); only the bench can validate it.
- The kernel is given 964 MiB; the upper bank of 3 GiB is not handed over (Q37), and the range
  runs over a reservation of the firmware: the loader prints `0x3fd23240+0x37` and still ends at
  `0x3f400000` (Q39).
- No PRNG of the kernel, no interrupts for drivers, no secondary CPU, no entropy from the board.
- The bench has never sent a byte to the Pi 5's console (Q38); the probe payload and the stub's
  `cpacr:` line have not run on the board.
- No SDHCI, HFS+, framebuffer, HID or RP1 driver.
- No tvOS root image; `PineBoard` has never run.
- Serial input from the PiKVM to the Pi 5 is not wired, as far as the harness shows.

## The bench

The Pi 5's SD card held a NAS OS (NasPi, Debian 13) until 2026-12-06. Its owner took the card out
during the afternoon of 2026-12-05, put it back in the evening and delegated the following night
to autonomous testing: power cycles, the `BOOT_ORDER` write, and risks on the card were accepted.
What ran and where the bench was left is in `HIL_JOURNAL.md`.
On 2026-12-06 a card of its own was prepared for DarwinTV (a 16 GB card: a FAT32 boot volume
with the loader and a known-good payload, an empty HFS+ volume for the root; `HIL_JOURNAL.md`,
the entry of 08:10), to replace the NAS card in the board; which card is in the Pi 5 is read on
the UART at the start of a session (`DarwinTV loader` against the lines of the NAS OS).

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

1. **The board, before the kernel series:** the stack alignment of `tools/init/dtv_start.S` for
   the exit of process 1 (Q36), as in the init of ios-sweet; the `ram end` of the loader, which
   runs over a reservation of the firmware (Q39); one more line a boot over TFTP if it persists.
2. **Port from the ecosystem** (ADR 0010): the plan of `docs/patches.md` from `0035`, with the
   upstream number beside each patch: the `isb`, the PRNG, driver interrupts, secondary CPUs,
   HFS+, SHA-1 and SHA-384/512, AMFI with entitlements.
3. **The tvOS root**: copy the files of the APFS system volume into an HFS+ root, with the
   identity of `AppleTV5,3` in the ADT, following the recipe of ios-sweet.
4. **The upper bank** (Q37) and **console input** (Q38).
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
