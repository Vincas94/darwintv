# Open questions and research backlog

Each item has a priority, a reason, and a concrete way to answer it. When it is answered, move the
fact to `docs/facts.md` with a confidence level and close the item here.

## P0 — before the first hardware boot

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q1 | What is the actual debug UART clock and maximum reliable baud? | The DTS says 9.216 MHz; the real firmware clock and signal integrity may differ | Loopback at 115200/460800/576000; measure with a scope if possible; update `facts.md` |
| Q2 | Does the Raspberry Pi Debug Probe support 460800/576000? | Determines the recovery/kernel transfer speed | Loopback test on `/dev/ttyACM0`; `stty -F /dev/ttyACM0 460800`; update `facts.md` |
| Q4 | What are the firmware `/memory` and `/reserved-memory` ranges? | The loader must not hand reserved regions to XNU | Dump the DTB from the firmware or a Pi 5 Linux boot; parse with `dtc`; update `facts.md` **2026-12-06, from the loader on the Pi 5: `/memory` is `0x0+0x3f400000` and `0x40000000+0xc0000000`; reserved `0x0+0x80000` and `0x3fd23240+0x37` (`docs/facts.md`, "Memory as the firmware describes it"). The kernel is given the first bank alone: Q37.** |
| Q7 | Does the Pi 5 EEPROM TFTP boot fetch `config.txt`, `kernel8.img`, the DTB and `ramfsfile`? | The network-boot loop depends on it | `tcpdump -i <interface> port 67 or 69` during a network boot; update `docs/network-boot.md` |
| Q8 | Does the Pi 5 firmware honor `TFTP_PREFIX` for `config.txt`? | Determines the TFTP directory layout | Try `TFTP_PREFIX=1` with `darwintv/`; if not, root layout |
| Q9 | Does XNU accept the ADT and boot args of this loader? | The first real XNU milestone | **Under QEMU `virt`, yes: banner, then the platform panic (2026-12-05).** On the Pi 5: first network boot; serial banner |
| Q10 | Does the A76 accept the 16K XNU build and non-PAC code? | The Pi 5 is ARMv8.2, not Apple silicon | **Under QEMU's `cortex-a76`, to `bsd_init` (2026-12-05).** On the Pi 5: check for PAC/illegal-instruction faults |
| Q32 | What is `CTR_EL0` on the bench Pi 5? | The kernel hard-codes 64-byte cache lines for `BCM2712` (`MMU_CLINE 6`, patch 0015); QEMU's model answers `0x8444c004` | The loader prints `ctr:` on the first boot; if bits [19:16] or [3:0] are not 4, fix the board header **Answered 2026-12-06: `ctr: 0x9444c004`, 64-byte lines, as the kernel assumes (`docs/facts.md`, "Cache line and ID registers").** |
| Q33 | Does the kernel run Secure or Non-secure on the Pi 5, and does the timer's interrupt reach it? | The GICv2 driver (patch 0021) writes the same registers for both views, by the book; only the board can say which view it gets | First boot with `build/xnu-pi5/payload.step2.bin`: the kernel's GIC line, then whether the boot passes the points that wait on the timer. A timer taken as a FIQ would end in `sleh_fiq` |
| Q34 | Does the Pi 5's core report PAN (`ID_AA64MMFR1_EL1.PAN`)? | The kernel now declares it for `BCM2712` (patch 0030), from the Cortex-A76 manual and QEMU's model; if the core did not have it, every copy to or from a process would be wrong | The loader prints `mmfr1:` on the first boot: `ID_AA64MMFR1_EL1`, whose PAN field is bits [23:20] (0: not implemented, 1: PAN, 2: PAN with S1E1R and S1E1W); or boot `payload.step3.bin`: without PAN the first syscall of process 1 would hang as it did under QEMU before the patch **Answered 2026-12-06: `mmfr1: 0x0000000010212122`, PAN = 1 on the bench unit (same row).** |
| Q35 | Why does IOKit matching never complete on BCM2712? | Two 30 s waits per boot come back empty although the platform expert exists; no driver will match while this lasts | Breakpoints on `IOService::waitForMatchingService` and on the expert's `start`/`registerService` under QEMU; check what the matching dictionary asks for |

## P1 — first XNU bring-up

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q11 | Should the first interrupt path be `pe_gicv2.c` or the IOKit `BCM2712InterruptController`? | GIC/timer is the hardest early driver; the prior-art branch chose IOKit | Start with `pe_gicv2.c` for timer/console (ADR 0009), then evaluate the IOKit driver for SPI/userland. **The pexpert path is in (patch 0021: the timer, as an IRQ, under QEMU); the IOKit controller remains to be done for the SPIs** |
| Q12 | Is GIC INTID 27 (DT PPI 11) the virtual timer on the Pi 5? | XNU's rtclock needs it | Read `GICD_ISENABLER`/timer; test timer ticks; verify `CNTFRQ_EL0`. **Under QEMU, yes: deadlines of 10 and 20 ms are served on time (2026-12-05). On the Pi 5: see Q33** |
| Q13 | Does PSCI `CPU_ON` work through the Pi 5 TF-A? | SMP is deferred, but needed later | `smc` call test from the loader; start secondary cores **2026-12-06:** xnu-on-pi starts the secondary CPUs of the Pi 5 through PSCI, from a trampoline its loader installs (the same notes, the commits `2699f75` to `f41618e`). A fact of their board: a lead for ours until the bench shows it. |
| Q14 | Does the PL011 console work on the Pi 5 with the firmware's divisor? | The console is the primary debug channel | **Under QEMU `virt`, yes (patch 0014, 2026-12-05).** On the Pi 5: serial banner; test RX |
| Q15 | What is the correct `arm-io/ranges` and `soc` base for the ADT? | The serial/GIC nodes are offsets from it | **The rule is settled (2026-12-05): XNU adds the parent address of `/arm-io` (second word of `ranges`) to every `reg`; `docs/facts.md`, "SoC base".** On the Pi 5: `0x107c000000` from the DTS, confirmed by the banner on the UART |
| Q16 | Which of the two Linux SD behaviours does the Pi 5 SD slot need? **Partly answered 2026-12-06:** `cfg` is the second `reg` region of `sdio1`, `0x10_00fff400` (0x200); `busisol` and `lcpll` were `reg-names` of the `rpi-6.6.y` node and are gone from the branch that built the firmware DTB (`lcpll` survives only in the SD Express path, which the Pi 5 tree cannot reach); the driver is `sdhci-brcmstb.c`, not `sdhci-of-dwcmshc.c`; it writes four `cfg` registers (`docs/research/2026-12-06-pi5-storage-pcie-rp1.md`, sections 6.2 and 6.6) | The microSD root depends on it | On hardware, with the SDHCI patches (0049 and 0050: the row 0049 of `docs/patches.md`): read the capabilities register at `0x10_00fff040`, apply the four `cfg` writes of section 6.2, and compare with mainline v7.3 on a Pi 5, which runs the slot without the clock callback and the command-queue write. **Read on the board on 2026-12-06 at 10:16, with the DarwinTV card in the slot (`logs/uart_20261206-101548.log`):** `SDHCI_CAPABILITIES` `0x55eec832`, `SDHCI_PRESENT_STATE` `0x1fff0000`, `SDHCI_HOST_CONTROL` `0x2`, `SDHCI_POWER_CONTROL` `0xf`, `SDHCI_CLOCK_CONTROL` `0x207`, `SDHCI_INT_ENABLE` `0x77ff003f`, `SDHCI_SIGNAL_ENABLE` 0, `SDHCI_HOST_VERSION` `0x1002`, `SDIO_CFG_CTRL` `0x40003c03` and the three other `cfg` registers zero (`docs/facts.md`, "microSD controller as the firmware leaves it"); nothing is signalled, and the SD clock runs at 12.5 MHz (`CLOCK_CONTROL` `0x207`: **corrected on 2026-12-07**, the bits had been numbered from 1, which read the clock as disabled); the driver sets its own clock (Q67, Q68) |
| Q17 | Does the firmware framebuffer mailbox path work under XNU? | The tvOS UI needs a framebuffer | Mailbox `FB_ALLOCATE`/`FB_GET_INFO`; test a solid color |
| Q18 | What is the exact `/product` identity of `AppleTV5,3`? | `MobileGestalt`/`PineBoard` need it | Extract `DeviceTree.j42dap.im4p`, decompress the ADT, read `/product` **2026-12-06: the records of `DeviceTree.j42dap.im4p` are decoded (`docs/ipsw.md`): `target-type` `J42d`, `target-sub-type` `J42dAP`, `compatible` `J42dAP`, `AppleTV5,3`, `AppleARM`, `model` `AppleTV5,3`; `board-id` and `chip-id` are empty in the file (`0x34` and `0x7000` per `Restore.plist`). `/product` is not in the file: it is built at boot.** |
| Q40 | Does tvOS 16.6 reach its home screen on a Pi without Apple's activation, and what does its first setup ask? | `AGENTS.md` forbids activation circumvention; ios-sweet marks its device activated locally and that is not ported | Boot the tvOS userland under QEMU with the logs of `Setup.app`, `mobileactivationd` and `PineBoard`; write down what they ask; decide with Anthony before any local state is written |
| Q49 | What entropy can the Pi 5 give the kernel's PRNG? | The seed is worth what `/chosen/random-seed` and the timer samples are worth; nothing measures them on this board. **Read 2026-12-06 11:20: the firmware's tree carries `/chosen/rng-seed` (64 bytes) and `kaslr-seed` (8 bytes)** | Measure the jitter of `CNTVCT_EL0` samples from the loader; find the hardware RNG of the SoC in the firmware device tree before citing any address |

## P2 — tvOS and long tail

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q19 | Is the tvOS 16.6 userland arm64 or arm64e? | PAC would fault on A76 | Inspect the dyld shared cache and a few binaries with `otool`/`lief`/`ipsw` |
| Q20 | What are the APFS volumes inside `096-56462-077.dmg`? | The HFS+ root build needs the system/data layout | Decompress the UDIF; `apfs-fuse`; list volumes |
| Q21 | What does `PineBoard` require from IOKit (display, HID, keybag)? | The UI will crash-loop without them | `launchd` logs, `dyld` traces, `ios-sweet`/HakiOS analogues |
| Q22 | Which daemons must be disabled for the Pi 5? | Avoid crash loops and slow boot | Compare `ios-sweet` `sweet-root-tweaks.py`; test |
| Q23 | What is the RP1/PCIe topology for USB/Ethernet/GPIO? **Partly answered 2026-12-06:** RP1 is PCI device `1de4:0001` on `pcie2` (`0x10_00120000`); its peripherals are at CPU `0x1f_00000000` plus their RP1 offset (USB0 `+0x200000`, USB1 `+0x300000`, Ethernet `+0x100000`, GPIO `+0xd0000`); its 61 interrupts are MSI-X writes to `mip0` (`0x10_00130000`), which raises GIC SPIs 128 to 191 (`docs/research/2026-12-06-pi5-storage-pcie-rp1.md`) | M6 input/network | On a Linux Pi 5: `sudo lspci -vv` for the bus and device numbers, the BAR sizes and the MSI-X table, `dmesg` for "link up", and `/proc/interrupts` for the SPI of each RP1 interrupt. From the loader on hardware: read `0x10_00124068` to learn whether the firmware leaves the link up. **Read on the board on 2026-12-06 at 10:16:** `PCIE_MISC_PCIE_STATUS` `0x1e080`: root complex mode, `DL_ACTIVE` and `PHYLINKUP` clear, so the link is down and `PERSTB` is clear; the windows the firmware left are not those Linux programs (`docs/facts.md`, "PCIe 2 as the firmware leaves it"). Our driver does the whole setup |
| Q24 | Is V3D/VideoCore VII feasible under XNU? | GPU acceleration | Mesa V3D driver, Linux DRM; long-term |
| Q25 | What is the legal boundary for the tvOS userland? | Avoid distributing Apple files | `NOTICE`, `THIRD_PARTY_LICENSES.md`, `docs/tvos.md`; not legal advice |
| Q26 | Can PSCI `CPU_ON` start cores that the loader parked in `wfe`? | SMP is deferred, but the parked-core model may block it | Test on QEMU/Pi 5; compare with TF-A held state; update `docs/boot-flow.md` **Read on the board 2026-12-06 10:58:** `/psci` says `smc` (`arm,psci-1.0 arm,psci-0.2`), the cores are `0x0`, `0x100`, `0x200`, `0x300`, and no secondary enters the loader (`secondaries entered: 0`). |
| Q27 | Which closed kexts/services are required by tvOS (AMFI, Sandbox, AppleKeyStore, etc.)? | The plan stubs security, but the exact dependency set is unverified | Read `launchd`/`dyld` failures, `ios-sweet`/HakiOS stubs; add to `docs/open-questions.md` and patches |
| Q28 | Should the BCM2712 port be backported to `xnu-8796.141.3` or repin to `xnu-on-pi`? | The prior branch diverges (merge base .101.5), uses 4K and IOKit GIC. Correction 2026-12-05: `xnu-on-pi` is 23 commits on top of `xnu-12377.121.6` (the "33 ahead" counts 10 release snapshots), so a backport carries every hunk across one kernel generation | ADR 0009 chose backport; revisit only if backport cost is prohibitive |
| Q29 | What is the ARM generic timer frequency (`CNTFRQ_EL0`)? | The DTS has no timer frequency; the ADT currently assumes 54 MHz | The loader prints it as `cntfrq:` (commit e71bbcd) and patches `timebase-frequency` from it (commit 71ec6ec); run it on the board, then update `facts.md` and the ADT/payload **Answered 2026-12-06: `cntfrq: 0x337f980`, 54 MHz (`docs/facts.md`, "Timer frequency").** |
| Q30 | Does Pi 5 TFTP firmware load `bcm2712-rpi-5-b.dtb` from the TFTP tree? | The loader needs the firmware DTB for `/memory` | Add the DTB to the TFTP tree; `tcpdump`; serial `dtb:` pointer **2026-12-06: yes. With the PXE vendor option in the DHCP offer, the firmware fetched `bcm2712-rpi-5-b.dtb`, `config.txt`, `pieeprom.sig`, `kernel8.img` and `payload.bin` from the PiKVM (`HIL_JOURNAL.md`, entry of 2026-12-05 23:20).** |
| Q31 | What is the measured TFTP time for a 15 MB payload? | Stop-and-wait TFTP is not line-rate; current docs have no measurement | Measure after the first network boot; update `docs/network-boot.md` and `docs/facts.md` **2026-12-06: `payload.bin` of 10,269,552 bytes took 2.94 s over the direct Ethernet link (same entry).** |

## P3 — the root for tvOS: the gates of Road B (2026-12-06)

Road B prelinks the kexts of the IPSW's kernelcache and boots the system volume as it is; the
gates are those of [ADR 0011](decisions/0011-the-root-for-tvos-two-roads.md), the measurements
those of [the study](research/2026-12-06-tvos-root-two-roads.md). Gates B0 and B1 were run on
2026-12-06: `docs/patches.md`, "The kit on the host" and "Under QEMU (gate B1)".

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q41 | Does a kernel prelinked with this cache start on BCM2712? | Decides the road | B0 on the host, then B1 under QEMU |
| Q42 | Do kexts built on `xnu-8796.143.1` agree with the structures of our `141.3`? | The source of 143.1 is not published | Only a boot: a fault in a path of `com.apple.kpi.private` closes Road B |
| Q43 | What does APFS do without a root hash, and with `UF_COMPRESSED` files? | B2 | A block driver under QEMU, the raw system image, the serial log |
| Q44 | Does `AppleARMPE` (`IONameMatch` `AppleARM`) take the expert from ours? | The closure of AMFI brings it | Drop its personalities, boot |
| Q45 | Does the closed AMFI run anything outside the trust caches? | Our helper programs cannot be signed | Boot with the four trust caches of the IPSW |
| Q46 | Is the HFS+ of ios-sweet and of Inokinoki case-sensitive only? | The root image of Road A | Read ios-sweet 0026 and Inokinoki 0035 |
| Q47 | Which name passed to `hdiutil create` gives a journaled, case-sensitive HFS+? | ios-sweet journals its root | Try the names; `diskutil info` |
| Q48 | Does `/private/var` need a data volume? | The system volume holds a skeleton | Read `096-56456-077.dmg` (Q20) |
| Q51 | Which root sets beyond APFS can the kit emit? | Road B needs AMFI, sandbox and AppleKeyStore, and every set with `AppleSEPKeyStore`, `IOMobileGraphicsFamily` or `AppleARMPlatform` stops in `com.apple.kec.Libm` | Read `instruction_inventory()` and its list of known inline data in `emit_prelink.py` at `com.apple.kec.Libm` `__TEXT_EXEC+0x11cc`; add the range in a fork or upstream; run the ten-root set again |
| Q52 | Does a prelinked image of the kit boot, and does a kext of the cache run on our kernel? | Gate B1 of ADR 0011; the kernelcache is built from `xnu-8796.143.1` | **2026-12-06:** yes since patch 0040 (12:10: the shell was reached and every kext refused; 12:34: a kext runs its module start). The gate then stopped on four demands of `/chosen` in a row, three answered from the tree of the IPSW; the fourth is Q53 |
| Q54 | Why do the trees give the console UART SPI 121 where the board answers at 120, and what does Linux count there? | A driver of the console follows the board today (`Board.uart_spi`); the other numbers of the trees (SDHCI 273, the display 97) rest on the same trust | On the same board, under Raspberry Pi OS: `cat /proc/interrupts` before and after typing on the serial line. The line of `uart-pl011` carries the GIC ID: 153 says the trees are right under Linux, and the firmware routes the line otherwise for a bare kernel (then find how); 152, or no count, says the trees are wrong for this board revision, and every number of a tree is read on the board before a driver trusts it |
| Q55 | Is the kernel in the Secure state on the bench? | Decides whether a write of `GICD_IGROUPR` can move an SPI to Group 1, and how a driver of IOKit will take one | In the kernel, at the end of `pe_gicv2_init()`: write 1 in bit 1 of `GICD_CTLR` (`EnableGrp1`, writable from Secure only: ignored from Non-secure, where the bit reads 0) and read it back: 1 says Secure. Print the answer with the line of the controller |
| Q56 | Is the GPU of the bench alive at the clock the EEPROM bootloader leaves, with no `start4.elf`? | Its clock is a clock of the firmware (`firmware_clocks` 5), and the network boot loads no firmware: the answer decides whether a driver of the GPU needs `start4.elf` and a change of the boot path | From the loader, where a fault costs one cycle and never the kernel: read the identification registers of the hub (`0x10_02000000`), once, after checking that the PM block powers the domain by default. Then time one job at that clock, and again after a boot that loads `start4.elf` (`docs/research/2026-12-06-gpu-through-mesa.md`) |
| Q57 | Are the two interrupts of the GPU where the tree puts them, SPI 250 and 249? | The first driver of the GPU; the trees were wrong for the console (Q54) | With a job that ends by interrupt: read the pending bits of INTIDs 282 and 281 at the Distributor before the handler acknowledges, and type the numbers as the console's were read |
| Q58 | Does a device of the Pi 5 reach the RAM at its physical address through the IOMMU, or must it be mapped? | The GPU reads the surfaces that the processor wrote; a driver that assumes one answer and gets the other corrupts memory | Under Linux on the card: the IOMMU group and the domains of `v3d` (`/sys/kernel/iommu_groups`). From our kernel: the GPU reads a pattern the processor wrote and returns its checksum |

## P2 — Apple's launchd and the daemons of tvOS (2026-12-06, night)

Gate G1a is passed under QEMU (`docs/patches.md`, "Apple's launchd on a root of tvOS"), and gate
G1b on the Pi 5 (2026-12-07: `docs/facts.md`, "The root of tvOS from the card"). What the boot
still shows, in the order in which it stops things:

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q60 | Who makes the root with root's account? | Every file of the present root belongs to the user who copied it; the kernel reports them all as root's (patch 0046), so `mobile` has no file of its own, and tvOS keeps its data under `/private/var/mobile` | Build the image once with root's account on the Mac (`chown -R 0:0` in the mount, then the owners of the volume): the rule of 0046 stays unused, since the root directory is root's |
| Q61 | What do `PineBoard` and `backboardd` need to stay up and to draw, and why do `locationd`, `mediaserverd` and `bluetoothuserd` crash in loops? | They draw the interface of tvOS (G1c). With the sandbox policy (0048) the first two start under QEMU and do not stay; the others crash 80, 52 and 28 times in five minutes | The crash reports in the kernel (ios-sweet 0043, 0044, 0051, 0066) to learn why they leave, then `IOSurface` and `IOMobileFramebuffer` in software (ios-sweet 0046, 0056; the rows 0047 and 0052 of the plan). `Setup.app`, `mobileactivationd` and `PineBoard` are read, never written to: Q40 asks before any local state |
| Q62 | The watchdog: a store of ours, or nothing? | `watchdogd` finds no kext `IOWatchdog` and leaves, 29 times in five minutes; it no longer stops the boot, its key `_PanicOnCrash` being renamed in the root, but it will ask again as soon as a root keeps its key. **The store landed on 2026-12-07 as patch 0062** (ios-sweet 0038, MIT): it says on the console that it is software, and userland takes it; the watchdog remains | ios-sweet has 0040 (an `IOWatchdog` with no hardware behind it) and 0045. The board has no watchdog in the tree that we know: a store of ours must say so, as theirs does; nothing may claim a hardware watchdog (`AGENTS.md`). **Since 2026-12-07:** the data migration of tvOS stops at `KeychainMigrator` for want of a key store (Q76), so the store comes first: ios-sweet 0038 (MIT) is being ported as patch 0062; a second stand-in, with a whitelist of callers, is read in the OnePlus Pad 2 Pro port (BSD-2-Clause-Patent) |
| Q63 | What does `launchd` lack in `assertion failed: 99Z999: launchd + 66148 …: 0xffffffffffffffff`, and in `Unable to record system event. Result: -1 errno: 1`? | Neither stops the boot; the second follows each boot task, and may be the audit of the kernel refusing an event | `launchd + 66148` from the UUID of `launchd` in the shared cache (`dyld_shared_cache_arm64`), disassembled; the second by stopping the kernel on the entry points of the audit (`bsd/kern/kern_audit.c`) under QEMU and reading the error they return |
| Q65 | Which image does `xpcproxy` execute that no load command names? | The root that boots the board is 616 MiB, and the firmware reads it in 29.5 s: within half a second of what it allows over TFTP (Q66). A root by ranged stubs would be 250 MiB, with room for the files over 1 MiB that were left out and for more of tvOS; but with eight subcaches keeping the header of every image, the images of 64 KiB or less and 92 images of the closures of `launchd`, `xpcproxy`, `libcryptex_trampoline`, `libcryptex` and ten daemons, every `xpcproxy` dies at once on a page of text put to zero (`logs/qemu_20261207-g1b-ranged-c.log`) | The address of the page is in the log (`cs_invalid_page(0x…)`), but the slide of the cache changes at each boot and nothing prints it: (a) print the base of the shared region once from the kernel (a line of ours, beside `vm_shared_region_start_address()`), then name the image with the table of the images of the cache (`cachemap.py images`, beside the IPSW); or (b) bisect under QEMU, keeping the whole text of one half of the images of each subcache at a time. Then rebuild with `tools/tvosroot/dyldstub.py --keep`, and boot the board |
| Q66 | Does the firmware end a read from the card at 30 s, as it ends one over TFTP? **And since the third session: does it take a `ramfsfile` of 2.5 GiB?** | The read of `payload.bin` of 682,967,040 bytes took 29.5 s and 29.4 s in two boots, 0.5 s under the limit seen over TFTP. If the limit holds there too, the root cannot grow by this route on this card, and a slower card would not boot. Under QEMU a root of the interface of 1,935 MiB (the whole cache, the applications, the frameworks) runs `PineBoard` and `backboardd` and 76 services: if the firmware reads 2.5 GiB from the card, about 110 s at the 23 MB/s measured, the interface comes by the ramdisk and G1c does not wait for the driver of the card | With the card in the reader of the Mac: a `ramfsfile` of 2,500 MiB, the kernel of G1b and that root of the interface (`tools/tvosroot`: `payload`, padding, root), and a boot (`logs/uart_…`: `Read <file> failed`, or `Read <file> bytes`). A file of 760 MiB of bytes that do not compress answers the 30 s alone |
| Q68 | In which state does the firmware leave the card, and does CMD0 return it to the default speed? **Partly answered 2026-12-07 (13:46):** after CMD0 the card answers CMD8 and ACMD41 and reads at 25 MHz with no error | The firmware reads 682 MB in 29.5 s, 23 MB/s: the default speed by its rate. The driver resets the card by CMD0 and sets 25 MHz; a card left in the timing of the high speed by a CMD6 of the firmware would show CRC errors on CMD8 or ACMD41 | The first boots on the board (`dtv_sdhci:` lines); if errors show, a CMD6 to the default function, with M4 |
| Q70 | How does a boot go on when its root is on a block device? | `launchd` then runs `/sbin/mount -P 1` as pid 3, and a non-zero exit panics the kernel, 0.3 s after `hello` (`docs/facts.md`, "The disk of DarwinTV and its driver"). Three knobs were each found by a boot: (1) `/chosen/boot-manifest-hash`, 48 bytes, a property of Apple's that we do not have: a stand-in of ours would be the SHA-384 of a sentence of ours, as the local `BNCH` is (ADR 0012); (2) the two directories `/private/preboot/<HEX>/usr/standalone/firmware` and `/usr/standalone/firmware` on the root; (3) the update of `/` read-write, which the kernel refuses: it would have to accept it read-only for a disk of ours, or `mount` would have to read an `fstab` node saying `ro` (its format in Apple's tree is unknown: not invented) | The author decides the three. **A fourth way, read on 2026-12-07 in the OnePlus Pad 2 Pro port:** two scripts over the root, `fsck` that exits 0 and `mount` that exits 0 for `-P` and runs Apple's `mount` otherwise (`docs/research/2026-12-07-oneplus-pad-2pro-macos.md`): a change of our root image, of the kind of the renamed key of the jobs. Then one boot per knob under QEMU, and the boot on the board |
| Q71 | Why does `backboardd` get no shared system container while `containermanagerd` is up, and why does the daemon leave after each of its crashes? **Answered in part 2026-12-07:** on a RAM root that userland can write to (patch 0057), the daemon answers and stands, and `backboardd` goes on to the display | Under QEMU, with the services of the display (ios-sweet 0046, ported in a checkout of their own), `backboardd` aborts 17 times in 421 s on `-[NSURL initFileURLWithPath:]: nil string parameter`, thrown in BaseBoard after `Error getting shared system container`; the daemon is up when it asks and exits 0.1 to 1.1 s after each crash (`exit(0)`, "a dirty state"). `PineBoard` runs and waits. So the next wall of G1c is the container, not the display | A root that userland can write (row 0047: ios-sweet 0029, 0031, 0052): whether the daemon then answers and stands. The crash reports of ReportCrash and the store of `logd`, read from the RAM of the guest; the entitlement `com.apple.security.system-container` read in the signature of `backboardd`; a boot where `backboardd` is not started |
| Q72 | What does `backboardd` ask of the service of the display on tvOS 16.6, and is the service's guess right? **Partly answered 2026-12-07:** under QEMU it asks 16 selectors of the framebuffer and 5 of the surface root, creates four surfaces 1920x1080 BGRA and swaps, and does not crash in 1,000 s; the dot pitch, the swap record and the properties were accepted, not read. On the board (14:42) the pattern of the service is on HDMI with its colours and its order: the pixel word is `A R G B` in little-endian there too | The dot pitch (selector 28: 55, a guess), the swap record (0x46c bytes, taken from iOS 16.7), the properties `AppleTV`, `dfr` and `external`, and the order of the bytes of a surface (blue, green, red, alpha on the guest of QEMU) were not exercised: `backboardd` stopped before | The first `dtv fb: backboardd sel …` lines once `backboardd` reaches the display; on the board, `dtvfb_pattern=1` and the capture of the HDMI output |
| Q73 | Is `amfid` loaded on a root of tvOS? | No line of `launchd` names it in 421 s, and a daemon that evaluates the entitlements of a client may need it (Q71) | Its job under `/System/Library/LaunchDaemons` of the root, and its state under a `logd` that stands |
| Q74 | What is the value of `display-scale` on a device of Apple's? | The layout of the interface, in points against pixels. Ours is 1: at 0, `backboardd` dies on a display mode at a scale of 0; the tree of the IPSW carries the property with four zero bytes that iBoot fills | The layout at 1x on 1920x1080 points is the documented one for tvOS; on the bench, whether `backboardd` accepts the mode with 1 |
| Q75 | Why does the recovery of the journal of `lsd` take six minutes under QEMU? | Six minutes lost before the front end starts, on every boot: `lsd` sits in `performJournalRecovery` and `PineBoard` in `getServerStoreBlockingWithCompletionHandler:`. It is the first plugin of the migration: `com.apple.-0LaunchServicesMigrator`, of which `datamigrator` takes a precautionary stackshot after two minutes (`docs/facts.md`, "Why the data migration does not end") | The logs of `lsd` (a longer boot, so that `logd` writes its store), and the sampler of 0060 on `lsd` at a finer interval |
| Q76 | The data migration: how does `PineBoard` go past `checkInAndWaitForDataMigration:`? | `backboardd` holds the check-in of `PineBoard` until the migration ends, and it does not end in seventeen minutes under QEMU; `com.apple.datamigrator` dies 17 times in a boot. So nothing is drawn. ios-sweet stopped it by writing `LastSystemVersion` into the image and `/chosen/unique-chip-id` and `chip-id` into its ADT (the kernel derives the IOPlatform UUID from them, and every preference "of the current host" fails without it). **Those are states of ours written into a root of tvOS: the author decides (Q40)**. **With the key store (0062), 16:04 to 17:48:** the same NO of the KeychainMigrator, which makes no call to the store (Q87); the migration then waits on `tccd`, which dies for a mode lost by the image of QEMU; that mode restored, it waits on `accountsd` (Q88, Q89) | Read `com.apple.datamigrator` and `migrationpluginwrapper` (their heaps with `dtvcrashscan`, their threads with `dtvsample`); a boot of an hour. Then the decision. **Answered in part 2026-12-07, 15:25:** the guest says it itself, in the stack reports of `datamigrator` (`docs/facts.md`, "Why the data migration does not end"): the migration of an erase install fails at `KeychainMigrator`, which answers NO. A platform identity alone changes nothing (twenty minutes, the same loop). The cause held: no key store in the kernel (Q62). **Done 2026-12-07, 16:04 to 17:48:** the store is ported as 0062; the NO stays, for a reason not read (Q87), and the stops of the migration moved to `tccd` and `accountsd` (Q88, Q89) |
| Q77 | Why is the frame black? | The first present is reached, but nothing is drawn on tvOS while the migration runs | The surface of `backboardd` read at a present (a sum of its bytes in the log); a boot after the migration |
| Q78 | Does Security read the XML blob when `csops` for the DER blob gives nothing? | With patch 0059 that is what every entitled process gets; nothing asked the DER blob in 1,000 s | `SecTaskCopyValueForEntitlement` in Security of the cache, or a probe in the guest |
| Q79 | The daemons that crash in loops: `tccd`, `watchdogd`, `accountsd` 95 times in 1,000 s, `triald` 89, `contextstored` 83, `assistantd` 79, `mobileactivationd` 78 | None stops the display today; they take the CPU. **Since the key store (2026-12-07, evening):** `tccd` 112 times on the image of QEMU (none with the modes of the full root), `accountsd` 107, `installcoordinatord` 90, `cloudd` 55, `profiled` and `dmd` (Q88, Q91) | One at a time in `dtvcrashscan` |
| Q80 | Is patch 0058 (the swap of two files) needed? | It is in the series with no line to show it | Log the exchange; look for `/private/var/keybags` on a RAM root after a boot |
| Q81 | Why does ReportCrash write no report for `backboardd` ("Too many corpses being created")? | `logd`, `watchdogd`, `contextstored` and `assistantd` have one | The limit of corpses and the rate of the crashes |
| Q82 | What is the CID of the card of the bench as another host prints it? | The driver reads `6f0303434241445310aa00041f0169`: MID `0x6f`, OID `0x0303`, PNM `CBADS`, which look odd for a 16 GB card | Linux on a reader that holds the card: `cat /sys/block/mmcblk0/device/cid` |
| Q83 | What is at the offset `0x200` of the host registers of the controller? | The first two boots of the driver wrote `0x0200` there eleven times, with no effect seen; Linux maps the registers of its command queue there | Read `0x200` to `0x25f` after the reset and compare with what Linux expects |
| Q84 | Does the slot detect its card by itself? | The driver forces the presence of the card in the `cfg` control register, as Linux does for a slot it polls; the tree of the board names a `cd-gpios` | A boot with `sdhcicfg=0` and the Card Inserted bit of the Present State read |
| Q85 | Where do the 122 us of a block go, and does the card take the high speed? | The line is used at a third of its capacity at 25 MHz (about 41 us a block); the rest is per-block cost. CMD6 was never sent, and the controller announces the high speed | A boot with `sdhciconfig=1 sdhstrate=64`; then M4 (blocks by several, SDMA or ADMA2, the high speed) and the same measure |
| Q86 | Why does a block fail its CRC at 25 MHz, at the read that follows block 0, in the two boots that carried the patches of the display (2026-12-07, 14:42 and 17:57)? | The four boots that read at 25 MHz without those patches had no error (262,144 blocks in two of them); the driver fell back to 12.5 MHz each time and lost 7.6 s to `hello` | Ten boots with `sdhstrate=64` on the kernel through 0062, and the same on the kernel of 0050 alone: whether the display is in the cause; the error counter of the driver read after each |
| Q87 | Why does `SecKeychainForceUpgradeIfNeeded()` return nonzero? | It is what makes the KeychainMigrator answer NO, with and without the key store, on an erase install | Read the method of `/usr/libexec/securityd` that answers `secKeychainForceUpgradeIfNeeded:`, or the line `Failed to perform keychain migration: %d` of the guest, once the store of `logd` holds it: it has the status |
| Q88 | Why does `accountsd` die, and does the migration end once it stays up? | With `tccd` up, the migration of the profiles waits on `profiled`, which waits for `accountsd`: an exception under CoreData, in a process of `mobile` that owns no file (Q60) | Read the exception (`AccountsDaemon+0x9af4`, `CoreData+0xae324`); then a root where `mobile` has its directories, a boot of 3,000 s, the reports of `datamigrator` |
| Q89 | Where does the builder of the image of QEMU lose the modes of `/private/var/tmp` and `/private/var/run`? | The image of the display has `0755` where the full root has `1777` and `0775`: `tccd`, `dmd` and `assistantd` die of it. The root of the card was copied by `ditto` and keeps them | `ls -ld` on the staging directory of the builder and on its volume before the copy of the cache; then the image built again |
| Q90 | What does `mobile` still lack? | Its files are root's (the limit written in the commit of 0046), so its daemons may fail after their temporary directory | The `dtv crash:` of each daemon that still dies on an image that keeps the modes |
| Q91 | Why do `watchdogd`, `mobileactivationd` and `installcoordinatord` die? | `watchdogd` wants the kext of a watchdog (Q62); `mobileactivationd` traps at `mh+0x1b8b5c` from `main+0x4a648`; `installcoordinatord` aborts on `Failed to create data directory … Code=45` | `dtvcrashscan` for each, one at a time |
| Q92 | Is the platform identity needed for the migration to be recorded as done? | ios-sweet writes that its migration ran again at each boot for lack of a `ByHost` preference (`LastSystemVersion`); here no `ByHost` directory exists after 3,000 s | Look for `private/var/mobile/Library/Preferences/ByHost` on a root where the migration ended; the author decides of the identity |
| Q93 | Why does the first present of `backboardd` come at +5:31 in one boot and at +1:27 in another, the same payload and root? | In the first its layers are made at +1:25, as in the second, and the first swap waits four minutes | Boots of 400 s with `dtvsample=backboardd,PineBoard`, a few times; the thread that presents in the stackshot of +2:59 |

Road B keeps its reserve questions above; two readings of 2026-12-06 sharpen them: by its code,
`AppleImage4` cannot finish its start without a node `/options` that carries the NVRAM variable
`40A0DDD2-77F8-4392-B4A3-1E7304206516:nonce-seeds`, which is where boot p7 stood; and the APFS of
the cache has a path of its own for `rd=mdX` ("boot from ramdisk"), so Road B may not need a block
driver under QEMU (`docs/facts.md`, the rows of the two readings).

## Answered questions

Move answered items here with a one-line answer and a link to the fact row. Do not delete the
history; it is how the next agent knows what was already tried.

- **Q59 — how does a root of tvOS reach the Pi 5 for G1b?** In the file the firmware reads from
  the card: `payload.bin` is the kernel, then a root of tvOS pruned to 616 MiB
  (`scripts/mktvosroot-g1b.sh`); the firmware reads the 651 MiB from the FAT partition in 29.5 s,
  with no driver of ours (`logs/uart_20261207-075924.log`). Over TFTP the same file is refused:
  the firmware ends a read 30 s after its request. The driver of the card (SDHCI, the row 0049 of
  the plan) stays needed for G1c, whose daemons link the whole cache (1.59 GiB), more than the
  ramdisk can carry. Closed on 2026-12-07. See `docs/facts.md`, "The root of tvOS from the card".
- **Q64 — can the cache of dyld be made to fit the lower bank?** Yes, at 607 MiB for the root:
  the kernel prelinked with Apple's `AppleFSCompressionTypeZlib` reads the files stored
  compressed by `ditto --hfsCompression`; nine text subcaches, `.25` and `.26` whole and
  compressed make 524 MiB; `.07`, `.11` and `.19` as stubs of their first 224 KiB and their
  signature. The seven others cannot be stubs: `xpcproxy` imports weakly the trampoline of the
  cryptexes, whose closure stands in eight subcaches. No daemon links `.01` and `.09` alone: the
  closure of `launchd` is in `.01` and `.23`. What the firmware takes from the card: 682,967,040
  bytes (Q66 asks for more). Closed on 2026-12-07. See `docs/facts.md`, "The root of tvOS from
  the card".
- **Q53 — what answers AppleImage4's demand for `BNCH`, the boot nonce hash?** A value of our
  own, decided by Anthony ([ADR 0012](decisions/0012-resume-behind-two-gates.md), point 4): 48
  bytes, the SHA-384 of one sentence of ours, written in the node
  `/chosen/manifest-properties`. Not in `/chosen`: the first boot with it there, on 2026-12-06
  at 21:19, panicked as before (`failed to read boot nonce hash: secure boot level = 0: 2`), and
  the code of the kext reads it in the handle of that node, a length of 48 in and out. The next
  boot, at 21:22, passed it and stopped on the next demand, the node `/product`
  (`docs/patches.md`, "Under QEMU (gate B1)"). Closed on 2026-12-06. See `docs/facts.md`, "Where
  AppleImage4 reads `BNCH`".
- **Q50 — is the bootloader's framebuffer always at the end of the first bank?** Yes in three
  boots: `0x3f400000` over the network at 32 bpp, `0x3f800000` from the card and over the
  network at 16 bpp; the firmware ends the first bank where its framebuffer starts and keeps 4 MiB
  above it. The loader does not need the rule: it reads the framebuffer in the log of the
  bootloader (`/chosen/log`), and followed it to 16 bpp at 14:10. Closed on 2026-12-06. See
  `docs/facts.md`, "The framebuffer the bootloader sets" and "The log of the bootloader".
- **Q37 — how is the upper bank of the Pi 5 given to the kernel?** As one window: the
  payload carries `/chosen/reserved-ranges` (empty, as a mark) and the loader widens the
  window to the top of the highest `/memory` bank, then fills the property with the ranges
  of the tree inside it (here the 12 MiB hole between the banks, which XNU could never
  cross: its pages are numbered by index). Patch 0039 keeps those pages out of the free
  lists. Closed on 2026-12-06 at 12:50: `mem 0xfd000000`, `ram end 0x100000000`, 255,606
  free pages on the board (60,779 before), `reserved ranges: 1, 768 pages withheld`, the
  shell answering. See `docs/facts.md`, "Memory the kernel is given" and "The hole
  between the banks is withheld", `docs/patches.md` (0039) and `HIL_JOURNAL.md`, entry of
  12:50.
- **Q39 — the reservation printed above the range handed to XNU:** no contradiction. The
  reservation of 55 bytes lies above the first bank, in the hole below `0x40000000`
  (`0x3fd23240` over the network, `0x3fd233a0` from the card), and the range never covered it.
  The reader of `/reserved-memory` did take its cells from defaults and not from the parent
  nodes: a real defect on other trees, fixed (cells are inherited; `tests/test_loader_fdt.py`,
  83 tests). Closed on 2026-12-06 at 10:58: the loader prints `cells root 2/2 memory 2/2
  reserved 2/2` on the board. See `docs/facts.md`, "The firmware's 55-byte reservation", and
  `HIL_JOURNAL.md`, entry of 10:58.
- **Q36 — exit of process 1 on the Pi 5:** a SIGBUS. The kernel leaves `sp` at `argc`, eight
  bytes off a multiple of 16, and it checks the alignment of the stack pointer; the first
  SP-relative access of `dtv-init` faulted, which is where its line was cut. Closed on
  2026-12-06 at 09:41 by the entry point of `tools/init` (`dtv_start.S`, shared by `init.c`
  since); the shell `dtv# ` on the board at 09:43. See `docs/facts.md`, "Stack alignment
  check" and "Initial stack of a process", and `HIL_JOURNAL.md`, entry of 09:20.
- **Q38 — can the bench type into the Pi 5's console?** Yes: the wire from the adapter's TX to
  the RX pin was already in place, and `hil-uart --send TEXT --at SEC` types through the
  capture (which holds the port). Closed on 2026-12-06 at 10:07: `dtv-fork` and `dtv-echo`
  typed at the prompt ran on the board, the DUT's line 200 ms after the write. See
  `docs/facts.md`, "Serial input of the bench", and `HIL_JOURNAL.md`, entry of 09:45.
- **Q5 — `GICD_PIDR2`, `GICD_TYPER`, `GICC_IIDR` on the Pi 5:** `0x2b`, `0xfc69`, `0x0202143b`,
  read on the board on 2026-12-06 at 10:16 by the probe payload (`GICD_IIDR` `0x0200143b`): 320
  interrupts, 4 CPU interfaces, the Security Extensions, the distributor and the CPU interface
  both disabled as the firmware leaves them. See `docs/facts.md`, "GIC-400 as the firmware leaves
  it", and `HIL_JOURNAL.md`, entry of 10:15.

- **Q3 — Pi 5 RAM/revision:** first recorded as 8 GB, board revision `d04171` (rev 1.1, Sony UK):
  another unit than the bench. The bench unit measured on 2026-12-05 is `c04171`, rev 1.1,
  **4 GB**, Sony UK (`total-size: 32Gbit`). See `docs/facts.md` ("The bench unit") and
  `docs/hardware/test-rig.md`.
- **Q6 — microSD controller:** `sdio1`; the Pi 5 board DTS says "SDIO1 is used to drive the SD
  card" and "SDIO2 drives the WLAN interface". See `docs/facts.md`.
- **Boot contract of `deviceTreeP` (was an open point of
  `docs/research/2026-12-05-xnu-8796-boot-contract.md`):** the pointer is a kernel virtual
  address, `virtBase + (ADT - physBase)`. With a physical address the kernel is silent; with the
  kernel address it boots to its banner (QEMU, 2026-12-05). See `docs/facts.md`,
  "`boot_args.deviceTreeP`".

- **Q16 (part), SD quirk names:** `cfg`, `busisol` and `lcpll` are `reg-names` of the `sdio1` node on
  `rpi-6.6.y`; only `cfg` (`0x10_00fff400`) remains on the branch that built the firmware DTB, and the
  driver of the slot is `sdhci-brcmstb.c`. See `docs/facts.md`, "microSD `cfg` writes".
- **Q23 (part), RP1 topology:** RP1 is `1de4:0001` behind `pcie2`, addressed at `0x1f_00000000` plus
  offset, with 61 MSI-X interrupts through `mip0` on GIC SPIs 128 to 191. See `docs/facts.md`, "RP1".
- **Q67 — the interrupt of the controller `sdio1`:** the tree of the firmware is right: SPI 273,
  INTID 305. On the board, 2026-12-07 at 14:15 (`logs/uart_20261207-141537.log`), the handler of
  the driver found the status of the controller at each of its 262,123 interrupts and 0 times
  anything else. See `docs/facts.md`, "The card read by its driver on the board".
- **Q69 — the rate of the reads of the driver:** 4.01 MiB/s as the driver is (one block by
  CMD17, through the Buffer Data Port register, four bits at 25 MHz): 64 MiB in 15.955 s, 121.7 us
  a block. The same capture. M4 is not started (Q85).
