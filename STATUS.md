# DarwinTV status

**Snapshot:** 2026-12-07 · **Phase:** pre-alpha · **XNU on a Pi 5:** a root shell on the serial
console (2026-12-06, 09:43 Atlantic time). **XNU under QEMU:** Apple's `launchd` of tvOS 16.6 is
process 1 and starts the daemons of tvOS (gate G1a, 2026-12-06, 23:01 Atlantic time).
**Apple's tvOS on the Pi 5:** `launchd` and its daemons run (gate G1b, 2026-12-07, 07:59 Atlantic
time), from a root of 616 MiB that the firmware reads from the SD card behind the kernel.

**State of the work:** closed and published on 2026-12-06, then resumed the same evening behind
two exit gates (ADR 0012 (`docs/decisions/0012-resume-behind-two-gates.md`)). The fork
[`elkir0/darwintv`](https://github.com/elkir0/darwintv) and the pull request
[`Vincas94/darwintv#13`](https://github.com/Vincas94/darwintv/pull/13) show the branch as it was
published, at `f6bd7b0`; the new work stays on the author's Forgejo until he asks for more. The
mission of a session is `NEXT_TASK.md`. **Budget of gate G1a: passed in session 1 of three or
four**, on 2026-12-06 at 23:01 Atlantic time: under QEMU, Apple's `launchd` is process 1 on a
pruned copy of the system volume of tvOS 16.6 and starts its daemons (`docs/patches.md`, "Apple's
launchd on a root of tvOS"; `HIL_JOURNAL.md`, the entry of 21:13). With 0048 and the key of the jobs
renamed, that boot runs five minutes; what it still lacks is in Q61 to Q63. **Budget of gate G1b:
passed in session 2**, on 2026-12-07 at 07:59 Atlantic time: on the board, the firmware reads
`payload.bin` (651 MiB) from the card, the kernel prelinked with Apple's decompressor mounts a
root of tvOS pruned to 616 MiB, and `launchd` runs its daemons (`HIL_JOURNAL.md`, the entry of
07:59; `docs/facts.md`, "The root of tvOS from the card"). What that boot still lacks: the daemons
that draw, whose images are not in that root; a driver of the card for a root that keeps the whole
cache (Q59, closed, says why). **Budget of gate G2b: six sessions, G2a being passed by the
third** (set on 2026-12-07, G1a having taken one session: gate 2 has no recipe for this GPU, and
asks for a driver, a port of Mesa, a Metal device and the drawing of CoreAnimation). **Budget of gate G1c: six
sessions**, set by the author on 2026-12-07 (ADR 0012, second amendment), `PineBoard` on the
HDMI output being the goal he names. **The third session (2026-12-07, from 08:30) goes to it.**
The whole root of tvOS 16.6 is on the card. The driver of the card is written (patches 0049 and
0050: the card as a block device and as the root under QEMU, behind a fake host; the controller
tested against a fake only; the board under way). Under QEMU the services of the display are
ported from ios-sweet (six patches in a checkout of their own) and work as far as tvOS uses them;
`backboardd` stops before them on its shared system container. Two walls before the first frame:
a root that userland can write to (Q70, Q71).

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
| XNU patches, board series | 0014–0048 applied | PL011 console, `BCM2712` machine configuration, platform expert, GICv2 timer, libpthread in the kernel, a RAM-disk root, PAN, IOKit matching, MD5 and Apple's msdosfs in the kernel; 0035 the `isb` after the FP/SIMD enable (validated on the board at 10:41 with a loader that enables nothing); 0036 a PRNG of the kernel (ported from ios-sweet 0014, MIT; the board prints its line at 10:43); 0037 and 0038 the two exports the prelinking kit needs (taken from XnuPrelink, BSD-2-Clause-Patent); 0039 the RAM the loader withholds, never released to the free lists (the board prints `reserved ranges: 1, 768 pages withheld` at 12:50); 0040 the slid window of a native prelink (under QEMU a prelinked kext runs its module start); 0041 every shared peripheral interrupt given to its handler and 0042 the receive interrupt of the console (ours; on the board at 18:46, the line of the console being SPI 120 there); 0043 mockfs claims only a device that holds a Mach-O (the part on mockfs of ios-sweet 0026, MIT), so that a file system that came as a kext can mount the root; 0044 the shared cache of a root made by a plain user maps, 0045 the SHA-1 of the kernel image (ours, from FIPS 180-4) and 0046 the files of such a root reported as root's; 0047 AMFI with entitlements and the binaries of the root as platform binaries (ios-sweet 0035 and 0036, MIT); 0048 a policy named "Sandbox", which runs without one (ios-sweet 0050, MIT). Patches 0044 to 0048 have run under QEMU only; `docs/patches.md` |
| XNU on the Pi 5 | **root shell** | 2026-12-06 09:43: `Darwin Kernel Version 22.6.0` at boot +40.055 s, `launchd: process 1, pid 1`, the four test programs of the RAM disk (fork, exec, a pipe, threads) and `dtv# ` at +40.6 s, over the network; the same image with the bare `dtv-init` ticks every 2 s (09:41). The process 1 of the first boot (04:46) died of a SIGBUS: the stack pointer's alignment (Q36, closed); `logs/uart_20261206-094209.log`, quoted in `HIL_JOURNAL.md`. At 10:41 the kernel of patch 0035 printed its banner with a loader that enables no FP/SIMD (its own `isb`), and at 10:43 the kernel of 0036 installed its PRNG: `logs/uart_20261206-104044.log`, `logs/uart_20261206-104318.log`. At 12:50 the kernel of 0039 took the whole memory of the board: `mem 0xfd000000`, `ram end 0x100000000`, `vm_page_bootstrap: 255606 free pages`, the hole withheld (768 pages), and `dtv-fork` typed at the prompt answered: `logs/uart_20261206-124956.log` (Q37 closed). At 13:44 `dtv-page`, typed at the prompt, wrote and read 163,840 pages of 16 KiB (2.5 GiB, more than the first bank holds), 0 wrong: `logs/uart_20261206-134354.log` |
| The root file system | **Apple's HFS+ mounts a root of ours** (2026-12-06, 21:50, under QEMU) | the closed `com.apple.filesystems.hfs.kext` of the kernelcache, prelinked by the kit as its only component, mounts a case-sensitive HFS+ volume made by `hdiutil` as the root (`hfs: mounted DTVROOT on device b(1, 0)`), and the four programs and the shell run from it; patch 0043 lets `vfs_mountroot()` reach it. No port of the open-source HFS+, and none of the demands that APFS brings (`docs/patches.md`, "The HFS+ of the cache on a root of ours") |
| tvOS root image | **a pruned copy, for QEMU** (2026-12-06, 22:15) | the files of the system volume of tvOS 16.6 copied by a plain user into a case-sensitive HFS+ volume of 2.5 GiB, outside the repository: 2.3 GiB on the volume, 26,553 entries, the frameworks and the symbol file of the cache left out. It is the root as a RAM disk under QEMU, where the guest RAM is backed by a file |
| A root that fits the ramdisk of the firmware | **built, 616 MiB** (2026-12-07) | `scripts/mktvosroot-g1b.sh`: the cache of dyld with nine text subcaches, `.25` and `.26` whole and compressed, `.07`, `.11` and `.19` as stubs of their first 224 KiB and their signature (`tools/tvosroot/dyldstub.py`); outside it, the files of 1 MiB or less. It reads on the kernel prelinked with Apple's `AppleFSCompressionTypeZlib` (`scripts/build-tvos-qemu.sh`, a roots file of two lines: no patch of the kernel). What the cache must keep is measured: `xpcproxy`, through which `launchd` starts its jobs, imports weakly the trampoline of the cryptexes, 81 images in eight subcaches (`docs/facts.md`, "The root of tvOS from the card") |
| A root behind the payload | **under QEMU** (2026-12-07, 00:05) | the loader names what follows the payload in the ramdisk as `/chosen/memory-map/RAMDisk` and withholds it; XNU mounts it as `md0` and the daemons of tvOS start (`logs/qemu_20261207-g1b-q2.log`; `5a7efb8`, `6c48e03`). On the board since 2026-12-07 07:59: `initrd: 0x0000000006000000+0x0000000028b54000`, `root: 0x0000000008354000`, `BSD root: md0` (`logs/uart_20261207-075924.log`) |
| Apple's launchd on the Pi 5 | **gate G1b passed** (2026-12-07, 07:59) | from the card, with the netboot service uninstalled: the firmware gives the network up at boot +49.10 s, reads `payload.bin` of 682,967,040 bytes in 29.5 s, `launchd` says `hello` at +96.5 s, and at +106.8 s at the latest `(system/com.apple.notifyd [49]) <Notice>: service state: running`, with `configd`, `logd`, `remoted`, `mediaserverd` and `distnoted.xpc.daemon`. At the end of 330 s: `notifyd`, `distnoted.xpc.daemon` and `timed` up, 26 services having run, no panic. A second boot (08:09): the same up to `fseventsd` and `runningboardd` holding (`logs/uart_20261207-080926.log`). The HDMI capture shows the console of the kernel, not the interface |
| Apple's launchd under QEMU | **gate G1a passed** (2026-12-06, 23:01) | kernel 0047 + HFS+ on that root: `(system/com.apple.watchdogd [28]) <Notice>: service state: running`, `Successfully spawned watchdogd[28] because semaphore`, and `watchdogd: ERROR: failed to discover watchdog KEXT service`; `runningboardd`, `fseventsd`, `configd`, `logd`, `notifyd`, `timed`, `keybagd`, `lockdownd` and `mediaserverd` among those spawned in the first 37 s. With 0048 and the key `_PanicOnCrash` of the jobs renamed (`tools/tvosroot/nopanic.py`), the boot runs five minutes without a panic: 49 daemons spawned, `PineBoard` and `backboardd` starting and leaving (`logs/qemu_20261206-t3-tv13.log`). `docs/patches.md`, "Apple's launchd on a root of tvOS" |
| Pi 5 network boot | **verified on hardware** | DHCP at +15.8 s with the PXE vendor option, then TFTP from the PiKVM: 10 MB in 2.94 s (`docs/network-boot.md`) |
| TFTP DTB | fetched from a pinned firmware commit | `make fetch-dtb`; `raspberrypi/firmware` `d38af811`, blob `8a2e69fd…` |
| Hardware facts | catalogued with confidence | `docs/facts.md`: the bench unit has its own table, filled on 2026-12-05 and 2026-12-06; the probe payload read the GIC, the SDHCI controller, the PCIe root complex and the AON GPIO on the board on 2026-12-06 at 10:16 (Q5 closed) |
| The loader on the Pi 5 | **reads the firmware's tree** | since 2026-12-06 10:58: the cells in use, `/psci` (`smc`), the four cores (`0x0` to `0x300`), the interrupt of the console (INTID 153) and the total of the banks (`0xff400000`); no secondary enters it; since 2026-12-07 00:34 it reads the ramdisk of the firmware from `/chosen` on the board (`initrd: 0x0000000008000000+0x0000000000100000`, `logs/uart_20261207-003446.log`); 138 tests on the reader (`bootloader/src/fdt.c`, `tests/test_loader_fdt.py`) |
| Display on the Pi 5 | **the console of the kernel on HDMI** (2026-12-06 14:07) | the framebuffer the EEPROM bootloader sets is not in the tree; its log states it (`/chosen/log`: records of 12 bytes of header and text), and the loader fills `boot_args.Video` from it (`ba9a534`). No patch of the kernel: with `serial=2` the kernel's console is on HDMI (1920×1080, 240 columns), the serial line keeps the input, and `dtv-fork` typed from the Mac is answered on the screen (`logs/screen_20261206-140727.jpg`); at 16 bpp the loader follows the bootloader (`-140959.jpg`). Before: four bands painted by the stub at 11:11. No driver for userland |
| Road B for the root of tvOS (ADR 0011) | **gate B0 passed** (2026-12-06, on the host) | XnuPrelink emits a prelinked image from our kernel and the kernelcache of tvOS 16.6: 9 kexts for the APFS root set, 12,856 binding sites, none unresolved. The packer takes such a kernel. **B1: not passed (2026-12-06, under QEMU)**: since patch 0040 a prelinked kext runs its module start; `AppleImage4` then panics four times in a row for want of facts of `/chosen`. Three are answered with the values of the IPSW's own tree (`crypto-hash-method`, `mix-n-match-prevention-status`, the node `manifest-properties`); the fourth, the boot nonce hash `BNCH`, has no source in the IPSW: decided as a value of our own (ADR 0012, point 4) and closed (Q53), a property of the node `/chosen/manifest-properties` (2026-12-06, 21:22). Past it the kext asks for a node `/product` (done), then a node `/options`, the NVRAM, where XNU itself panics for want of a bank in Apple's format: B1 stands there (`docs/patches.md`, "Under QEMU, the gate resumed") |
| Open research | listed | `docs/open-questions.md` |
| The other ports of XNU | surveyed, cloned, decided | `docs/research/2026-12-06-comparable-projects.md` and three notes; `make refs` clones the references (ignored); ADR 0010 ports the patches of `ios-sweet` from `0035` |

## What is not done

- No controller of IOKit for the interrupts (a driver built into the kernel takes its own
  through pexpert since 0041; only the console's SPI is proven on the board), no secondary CPU,
  no entropy source measured on the board (Q49).
- No SDHCI (the firmware leaves the slot powered, the SD clock disabled, nothing signalled:
  `docs/facts.md`, "microSD controller as the firmware leaves it"), no APFS, no driver of the
  display for userland (the kernel's own console draws in the bootloader's framebuffer; the 16 bpp
  layout is not the one XNU paints), no HID, no RP1 driver (the firmware leaves the PCIe link
  down: Q23).
- A root of tvOS is on the Pi 5 only as that pruned image of 616 MiB, read once by the firmware
  into RAM: it holds `launchd` and its daemons, not the daemons that draw (`backboardd` and
  `PineBoard` link twelve subcaches), and every file is root's there (patch 0046). To change it,
  the card goes to the reader of the Mac: TFTP carries 100 MB. Under QEMU, with the sandbox
  policy of 0048, `PineBoard` and `backboardd` start and do not stay: no store of Apple
  (AppleKeyStore, IOWatchdog), no crash report in the kernel, nothing to draw with (IOSurface,
  the framebuffer); `locationd`, `mediaserverd` and `watchdogd` crash in loops.
- The interface of tvOS on the Pi 5 (gate G1c, not reached): it needs the whole cache of dyld
  (1.59 GiB), more than the ramdisk carries, and the firmware reads the 651 MiB of the present
  payload in 29.5 s, half a second under the limit it sets over TFTP (Q66). So it needs the
  driver of the card and the root on the card itself: SDHCI, whose controller QEMU does not
  model.
- A smaller root by ranged stubs is not reached: with the images named by load commands kept,
  `xpcproxy` still dies on a page of text that nothing names (Q65).
- No driver of the GPU. The road is measured in the study of 2026-12-06
  (`docs/research/2026-12-06-gpu-through-mesa.md`): Mesa knows this GPU,
  a Metal device for Darwin 16 exists elsewhere, and the driver of the kernel is to be written.

## The bench

The Pi 5's SD card held a NAS OS (NasPi, Debian 13) until 2026-12-06. Its owner took the card out
during the afternoon of 2026-12-05, put it back in the evening and delegated the following night
to autonomous testing: power cycles, the `BOOT_ORDER` write, and risks on the card were accepted.
What ran and where the bench was left is in `HIL_JOURNAL.md`.
On 2026-12-06 a card of its own was prepared for DarwinTV (a 16 GB card: a FAT32 boot volume
with the loader and a known-good payload, an HFS+ volume for the root; `HIL_JOURNAL.md`,
the entry of 08:10), and it is in the Pi 5 since the morning; the NAS card is out of the board.
Since 2026-12-07 07:54 its boot volume carries `payload.bin` of 682,967,040 bytes: the kernel and
the root of G1b (`configs/pi5/SD_CARD_README.txt`). Since 2026-12-07 09:04 its HFS+ volume
`TVOS` carries the whole root of tvOS 16.6, the root of gate G1c: 7.2 GiB, 162,197 files checked
against the image, name and size (`HIL_JOURNAL.md`, the entry of 08:30). It waits for the driver
of the card (plan row 0049), which the third session is writing.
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

## Task queue

The order is ADR 0012 (`docs/decisions/0012-resume-behind-two-gates.md`): gate G1a first (a local
`BNCH`, then Apple's `launchd` under QEMU) — **passed**; then G1b on the board — **passed**
(2026-12-07) — and G1c (a frame of Apple's interface drawn by the processor, which asks for the
driver of the card), then the GPU through Mesa. The list
below is what those gates draw on.

1. **The loader and the serial input, before the kernel series:** the `ram end` of the loader,
   which runs over a reservation of the firmware (Q39); what the loader reads of the firmware
   tree for the cores, PSCI and the UART's interrupt (A0 of `NEXT_TASK.md`). The stack
   alignment of process 1 (Q36) and the serial input (Q38) are closed.
2. **Port from the ecosystem** (ADR 0010): the plan of `docs/patches.md` from the next free
   number, with the upstream number beside each patch: what the daemons of tvOS still ask of the
   kernel under QEMU (IOWatchdog, AppleKeyStore, crash reports; the sandbox policy landed as
   0048), SHA-384/512,
   then driver interrupts, secondary CPUs.
3. **The tvOS root**: done as a pruned copy for QEMU; a root made with root's account, and one
   for the board, remain.
4. **The storage** (SDHCI, then the root on the card), after a test of a page of the upper bank;
   or a RAM root on the board, if the figures of `docs/facts.md` allow it (Q59).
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
