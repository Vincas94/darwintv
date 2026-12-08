# DarwinTV status

**Snapshot:** 2026-12-08 · **Phase:** pre-alpha · **XNU on a Pi 5:** a root shell on the serial
console (2026-12-06, 09:43 Atlantic time). **XNU under QEMU:** Apple's `launchd` of tvOS 16.6 is
process 1 and starts the daemons of tvOS (gate G1a, 2026-12-06, 23:01 Atlantic time).
**Apple's tvOS on the Pi 5:** `launchd` and its daemons run (gate G1b, 2026-12-07, 07:59 Atlantic
time), from a root of 616 MiB that the firmware reads from the SD card behind the kernel.
**From the root of the card:** every boot task of `launchd` passes and Apple's `backboardd`
presents a frame on HDMI (2026-12-07, 21:46 Atlantic time), black. **Under QEMU, PineBoard launches
the first setup of tvOS** (`Setup`, 2026-12-07, 23:05), which waits on `lockdownd`, which waits on
FairPlay: the wall of DRM that `AGENTS.md` forbids to circumvent (Q40, the author decides).
The board reaches the same wall (2026-12-08, 01:38), and the author leaves it standing.
**The GPU of the Pi 5 clears the HDMI frame through Mesa** (gate G2a, 2026-12-08, 06:07 Atlantic
time): a program of ours, Mesa's `v3d` driver over our libdrm, and a driver of the GPU in our kernel.

**State of the work:** closed and published on 2026-12-06, then resumed the same evening behind
two exit gates (ADR 0012 (`docs/decisions/0012-resume-behind-two-gates.md`)). The fork
[`elkir0/darwintv`](https://github.com/elkir0/darwintv) and the pull request
[`Vincas94/darwintv#13`](https://github.com/Vincas94/darwintv/pull/13) show the branch as it was
published, at `f6bd7b0`; the new work goes to the author's Forgejo, and on 2026-12-08 he asked for it to be published as a separate draft pull request on `Vincas94/darwintv` (ADR 0012, third amendment). The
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
third; G2a passed in session 1**, on 2026-12-08 at 06:07 (`HIL_JOURNAL.md`, the entry of 01:30), and steps 1 to 3 of ADR 0013 under QEMU in the same session: at 10:45, `backboardd` composes the boot screen of tvOS through our Metal device and `softpipe` (the entry of 06:40); **step 4 on the Pi 5 at 16:58: the same through `v3d`, the logo and its bar drawn by the GPU on HDMI** (the entry of 14:20; the budget set on 2026-12-07, G1a having taken one session: gate 2 has no recipe for this GPU, and
asks for a driver, a port of Mesa, a Metal device and the drawing of CoreAnimation). **Budget of gate G1c: six
sessions**, set by the author on 2026-12-07 (ADR 0012, second amendment), `PineBoard` on the
HDMI output being the goal he names. **The third session (2026-12-07, from 08:30) goes to it.**
The whole root of tvOS 16.6 is on the card, and the driver of the card reads it there (patches
0049, 0050 and 0061: on the board, `TVOS` is the root at boot +44.64 s and `launchd` says `hello`
at +53.02 s; the reads go at 4.01 MiB/s, one block at a time). The services of the display are in
the tree (patches 0051 to 0060, from ios-sweet): under QEMU, on a RAM root that userland can write
to, `backboardd` stays up and presents, a black frame while `PineBoard` waits on the data
migration of tvOS; on the board the four test bands of the service are on HDMI (14:42). **The frame of Apple's interface is not there: two of the six sessions of G1c are spent** (the fourth session of task 3 is the second; Claude took it over from ZCode at 21:05 and went on alone through the night, at the author's request). On the board, from the root of the card made writable in memory (0063, 0064: nothing is written to the card), every boot task of `launchd` passes and `backboardd` presents, black; with the reads of several blocks (0067) it opens the display at boot +82.92 s instead of +266.35 s. Under QEMU the night read the chain that kept the frame black and answered it link by link: the owners of the system volume written into the image (`tools/tvosroot/hfsowners.py`; `accountsd`), a class of data protection answered (0065; `installcoordinationd`), one CPU and the per-CPU walks (0066; a panic at +374 s), a machine identifier of ours (the author's decision; `configd` in `gethostuuid()`, then `lockdownd`, then `PineBoard`). **`PineBoard` then launches `Setup`, the first setup of tvOS, and `Setup` waits on `lockdownd`, whose main thread waits on a reply that an obfuscated part asks of FairPlay, while `fairplayd` exits every 30 s** (`docs/facts.md`, "What `Setup` waits on"). Going past it means making FairPlay answer or `lockdownd` skip it: DRM circumvention, which `AGENTS.md` forbids. That is the author's to decide (Q40). The ramdisk is no road for the root of the interface (Q66, closed).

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
| XNU patches, board series | 0014–0068 applied | PL011 console, `BCM2712` machine configuration, platform expert, GICv2 timer, libpthread in the kernel, a RAM-disk root, PAN, IOKit matching, MD5 and Apple's msdosfs in the kernel; 0035 the `isb` after the FP/SIMD enable (validated on the board at 10:41 with a loader that enables nothing); 0036 a PRNG of the kernel (ported from ios-sweet 0014, MIT; the board prints its line at 10:43); 0037 and 0038 the two exports the prelinking kit needs (taken from XnuPrelink, BSD-2-Clause-Patent); 0039 the RAM the loader withholds, never released to the free lists (the board prints `reserved ranges: 1, 768 pages withheld` at 12:50); 0040 the slid window of a native prelink (under QEMU a prelinked kext runs its module start); 0041 every shared peripheral interrupt given to its handler and 0042 the receive interrupt of the console (ours; on the board at 18:46, the line of the console being SPI 120 there); 0043 mockfs claims only a device that holds a Mach-O (the part on mockfs of ios-sweet 0026, MIT), so that a file system that came as a kext can mount the root; 0044 the shared cache of a root made by a plain user maps, 0045 the SHA-1 of the kernel image (ours, from FIPS 180-4) and 0046 the files of such a root reported as root's; 0047 AMFI with entitlements and the binaries of the root as platform binaries (ios-sweet 0035 and 0036, MIT); 0048 a policy named "Sandbox", which runs without one (ios-sweet 0050, MIT). 0049 the card as a block device with its MBR slices and as the root, and 0050 the SD Host Controller of the BCM2712 behind the slot, by PIO (ours, from the two specifications; on the board since 2026-12-07 13:46), 0061 its measure of rate; 0051 and 0052 `IOSurface` and `IOMobileFramebuffer` in software, on the framebuffer the loader hands over, 0053 a throttled present, 0054 a log of the surfaces, 0055 a cached lookup, 0056 a crash diagnostic on the console, 0060 a sampler of threads, 0057 a RAM root read-write, 0058 a swap of two files, 0059 AMFI answering `csops` (all from ios-sweet, MIT, except 0054 and 0061), 0062 a key store in software, `AppleKeyStore` saying what it is (ios-sweet 0038; registered on the board at 17:57); `docs/patches.md` |
| XNU on the Pi 5 | **root shell** | 2026-12-06 09:43: `Darwin Kernel Version 22.6.0` at boot +40.055 s, `launchd: process 1, pid 1`, the four test programs of the RAM disk (fork, exec, a pipe, threads) and `dtv# ` at +40.6 s, over the network; the same image with the bare `dtv-init` ticks every 2 s (09:41). The process 1 of the first boot (04:46) died of a SIGBUS: the stack pointer's alignment (Q36, closed); `logs/uart_20261206-094209.log`, quoted in `HIL_JOURNAL.md`. At 10:41 the kernel of patch 0035 printed its banner with a loader that enables no FP/SIMD (its own `isb`), and at 10:43 the kernel of 0036 installed its PRNG: `logs/uart_20261206-104044.log`, `logs/uart_20261206-104318.log`. At 12:50 the kernel of 0039 took the whole memory of the board: `mem 0xfd000000`, `ram end 0x100000000`, `vm_page_bootstrap: 255606 free pages`, the hole withheld (768 pages), and `dtv-fork` typed at the prompt answered: `logs/uart_20261206-124956.log` (Q37 closed). At 13:44 `dtv-page`, typed at the prompt, wrote and read 163,840 pages of 16 KiB (2.5 GiB, more than the first bank holds), 0 wrong: `logs/uart_20261206-134354.log` |
| The root file system | **Apple's HFS+ mounts a root of ours** (2026-12-06, 21:50, under QEMU) | the closed `com.apple.filesystems.hfs.kext` of the kernelcache, prelinked by the kit as its only component, mounts a case-sensitive HFS+ volume made by `hdiutil` as the root (`hfs: mounted DTVROOT on device b(1, 0)`), and the four programs and the shell run from it; patch 0043 lets `vfs_mountroot()` reach it. No port of the open-source HFS+, and none of the demands that APFS brings (`docs/patches.md`, "The HFS+ of the cache on a root of ours") |
| tvOS root image | **a pruned copy, for QEMU** (2026-12-06, 22:15) | the files of the system volume of tvOS 16.6 copied by a plain user into a case-sensitive HFS+ volume of 2.5 GiB, outside the repository: 2.3 GiB on the volume, 26,553 entries, the frameworks and the symbol file of the cache left out. It is the root as a RAM disk under QEMU, where the guest RAM is backed by a file |
| A root that fits the ramdisk of the firmware | **built, 616 MiB** (2026-12-07) | `scripts/mktvosroot-g1b.sh`: the cache of dyld with nine text subcaches, `.25` and `.26` whole and compressed, `.07`, `.11` and `.19` as stubs of their first 224 KiB and their signature (`tools/tvosroot/dyldstub.py`); outside it, the files of 1 MiB or less. It reads on the kernel prelinked with Apple's `AppleFSCompressionTypeZlib` (`scripts/build-tvos-qemu.sh`, a roots file of two lines: no patch of the kernel). What the cache must keep is measured: `xpcproxy`, through which `launchd` starts its jobs, imports weakly the trampoline of the cryptexes, 81 images in eight subcaches (`docs/facts.md`, "The root of tvOS from the card") |
| A root behind the payload | **under QEMU** (2026-12-07, 00:05) | the loader names what follows the payload in the ramdisk as `/chosen/memory-map/RAMDisk` and withholds it; XNU mounts it as `md0` and the daemons of tvOS start (`logs/qemu_20261207-g1b-q2.log`; `5a7efb8`, `6c48e03`). On the board since 2026-12-07 07:59: `initrd: 0x0000000006000000+0x0000000028b54000`, `root: 0x0000000008354000`, `BSD root: md0` (`logs/uart_20261207-075924.log`) |
| Apple's launchd on the Pi 5 | **gate G1b passed** (2026-12-07, 07:59) | from the card, with the netboot service uninstalled: the firmware gives the network up at boot +49.10 s, reads `payload.bin` of 682,967,040 bytes in 29.5 s, `launchd` says `hello` at +96.5 s, and at +106.8 s at the latest `(system/com.apple.notifyd [49]) <Notice>: service state: running`, with `configd`, `logd`, `remoted`, `mediaserverd` and `distnoted.xpc.daemon`. At the end of 330 s: `notifyd`, `distnoted.xpc.daemon` and `timed` up, 26 services having run, no panic. A second boot (08:09): the same up to `fseventsd` and `runningboardd` holding (`logs/uart_20261207-080926.log`). The HDMI capture shows the console of the kernel, not the interface |
| The driver of the card on the Pi 5 | **verified on hardware** (2026-12-07, 13:46) | with the kernel from TFTP and the root from the card: the controller found at boot +44.28 s where the tree of the firmware says (SPI 273), the card identified at +44.44 s, block 0 and its MBR read, `hfs: mounted TVOS on device b(1, 512)` at +44.64 s, `hello` at +53.02 s; 64 MiB read in 15.955 s (121.7 us a block, 4107 KiB/s), 262,123 interrupts answered, no error (`logs/uart_20261207-134637.log`, `-141537.log`); then the panic of `mount -P 1` (Q70) |
| The modes of a root of tvOS | **kept by the builder, given back to the card** (2026-12-07) | the
system volume of the IPSW has `/private/var/tmp` in `1777`; the copies had lost the write bits of
the group and of the others, `ditto` by a plain user the set-user-ID and the sticky bit.
`scripts/mktvosroot-display.sh` ends with a pass of `tools/tvosroot/tvosroot_display.py`:
`tvos-root-display-d3.img` differs from Apple's volume on 0 of 102,769 shared entries; on the
card, 5,999 entries changed and 0 of 203,718 differ after (Q89) |
| The boot tasks of `launchd` on a root of the card | **answered up to `keybag` on the board**
(2026-12-07 19:39) | tvOS 16.6 has no shell, so a static program of DarwinTV,
`tools/init/shim_mount.c`, stands as `/sbin/mount` beside Apple's `mount.real`; it is signed ad
hoc `com.apple.mount` because `launchd` compares the identifier of each boot task. Apple's `fsck`
passes alone. On the board: `mount -P 1` and `-P 2` answered at boot +64.25 s and +72.77 s,
`fips: all tests PASSED`, then the boot task `keybag` fails for want of the system keybag and the
machine stops (Q94) (`logs/uart_20261207-193858.log`; `docs/facts.md`, "The root of the interface
by the card") |
| The display on the Pi 5 | **the test pattern of the service on HDMI** (2026-12-07 14:42) | the loader describes the framebuffer of the firmware in the tree, the kernel's `IOMobileFramebuffer` opens it (`dtv fb: 1920x1080 stride 7680 at 0x3f400000` at boot +49.53 s), and with `dtvfb_pattern=1` the capture shows its four bands, the whole frame (`logs/screen_20261207-144207.jpg`). Userland has not reached the display on the board: the root of the card ends the boot at +64.01 s (Q70) |
| The display under QEMU | **`backboardd` presents** (2026-12-07) | on a root of the interface of 1,935 MiB as a RAM disk, read-write with `dtv_root_rw=1`, and `/chosen/display-scale` at 1: `containermanagerd` stands, `backboardd` stays 1,000 s, creates four surfaces 1920x1080 BGRA and swaps; the frame is black while `PineBoard` waits on the data migration (`logs/qemu_20261207-s3d-d8-c.log`; Q76, Q77). The guest's own stack reports say why: the migration fails at `KeychainMigrator`, the kernel having no key store (`docs/facts.md`, "Why the data migration does not end") |
| A key store of ours | **in the tree, taken by userland** (2026-12-07, patch 0062) | `AppleKeyStore` built in as software that says so; under QEMU 285 calls of 287 answered, from 25 processes; the data migration ends no more for it (Q76, Q87, Q88). On the Pi 5 (17:57): `dtv aks: AppleKeyStore registered: a store of DarwinTV in software, no hardware key store behind it (no passcode, unlocked)` at boot +49.57 s (`logs/uart_20261207-175753.log`) |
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
- The driver of the card reads one block at a time, at 4.01 MiB/s, and writes nothing: blocks by
  several, DMA, the high speed and the measure of Q85 remain (M4 of the card); no APFS, no HID, no
  RP1 driver (the firmware leaves the PCIe link down: Q23). The services of the display are in
  software only (a copy into the framebuffer the loader hands over; no swap chain of the GPU), and
  userland has not reached them on the board.
- The whole root of tvOS is on the card (`TVOS`), the driver reads it on the board, and since
  2026-12-07 19:25 the boot volume carries the kernel through 0062 alone: the root comes from the
  card itself, and it is read-only (the driver writes nothing; a layer that keeps the writes in RAM
  is being rehearsed). The interface cannot come by the ramdisk of the firmware: a window of
  653 MiB (Q66, closed), where the root of the interface is 2.5 GiB as a payload. TFTP carries
  100 MB.
- The interface of tvOS on the Pi 5 (gate G1c, not reached; one of six sessions spent): on the
  root of the card, `launchd`'s boot task `mount -P 1` panics the kernel (Q70: the author decides
  three knobs); on a RAM root that userland can write to, `backboardd` presents a black frame
  while `PineBoard` waits on the data migration of tvOS (Q76: with the key store of 0062 the
  migrator of the keychain answers NO all the same, for a reason not read, and the migration
  waits on `tccd`, then on `accountsd`); no watchdog of Apple (IOWatchdog: Q62), and
  `locationd`, `mediaserverd`, `watchdogd` and six others crash in loops (Q61, Q79).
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
Since 2026-12-07 09:04 its HFS+ volume
`TVOS` carries the whole root of tvOS 16.6, the root of gate G1c: 7.2 GiB, 162,197 files checked
against the image, name and size (`HIL_JOURNAL.md`, the entry of 08:30). The driver of the card
(plan row 0049) reads it on the board since 13:46, with the kernel from TFTP. Since 2026-12-07
19:25 the boot volume carries the kernel through 0062 alone (`payload.bin`, 37,137,152 bytes) and
the card boots its own root: the modes of Apple's system volume are on `TVOS` again, and a
program of DarwinTV stands as `/sbin/mount` beside Apple's `mount.real`
(`configs/pi5/SD_CARD_README.txt`; `HIL_JOURNAL.md`, the entry of 18:22). The payload of G1b,
the kernel and the RAM root of 616 MiB, is kept in `payloads/`.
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
   kernel under QEMU (IOWatchdog, SHA-384/512; the sandbox policy landed as 0048, the key store
   as 0062), then driver interrupts, secondary CPUs.
3. **The tvOS root**: the whole root is on the card and the driver reads it on the board
   (2026-12-07); the root of the interface comes by the card, never by the ramdisk (Q66, closed:
   a window of 653 MiB). The boot task `mount -P 1` of `launchd` is answered by a program of
   DarwinTV as `/sbin/mount` (Q70, on the board since 19:39). The boot stops at the boot task
   `keybag`: the author chose a system keybag of ours on the root (Q94), and a layer that keeps
   the writes of the read-only root in RAM is to follow. On a RAM root, the data migration of
   tvOS (Q76: with the key store of 0062 and the modes restored, it waits on `accountsd`, Q88).
4. **The storage**: the driver reads, one block at a time (patches 0049, 0050, 0061). M4 remains:
   blocks by several, DMA, the high speed (Q85), and a write the day one is needed.
5. **The interface (gate G1c)**: the services of the display are in the tree (0051 to 0060) and
   the key store (0062); the image of QEMU keeps the modes of the system volume (Q89), and the
   author chose to follow the migration chain without writing a state of tvOS. In order: the
   rehearsal under QEMU, then the card pass, of the system keybag (Q94), and which boot task of
   `launchd` stops next; the layer of the writes; `accountsd` (Q88) and the migrator of the
   keychain (Q87); `backboardd` and `PineBoard` to a visible frame under QEMU, then on the board.
6. **Fact pass:** replace every `C` row of `docs/facts.md` that the board can answer.
7. **macOS build job in CI:** `.github/workflows/xnu.yml` only applies the series on Linux.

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
