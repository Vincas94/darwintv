# Open questions and research backlog

Each item has a priority, a reason, and a concrete way to answer it. When it is answered, move the
fact to `docs/facts.md` with a confidence level and close the item here.

## P0 — before the first hardware boot

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q1 | What is the actual debug UART clock and maximum reliable baud? | The DTS says 9.216 MHz; the real firmware clock and signal integrity may differ | Loopback at 115200/460800/576000; measure with a scope if possible; update `facts.md` |
| Q2 | Does the Raspberry Pi Debug Probe support 460800/576000? | Determines the recovery/kernel transfer speed | Loopback test on `/dev/ttyACM0`; `stty -F /dev/ttyACM0 460800`; update `facts.md` |
| Q4 | What are the firmware `/memory` and `/reserved-memory` ranges? | The loader must not hand reserved regions to XNU | Dump the DTB from the firmware or a Pi 5 Linux boot; parse with `dtc`; update `facts.md` |
| Q5 | What are `GICD_PIDR2`, `GICD_TYPER`, `GICC_IIDR` on the Pi 5? | Confirms GIC-400 revision and line count | Read via a small bare-metal loader or `/dev/mem` on Linux. **The kernel prints the first two itself at boot (patch 0021: interrupt count, CPU interfaces, Security Extensions)** |
| Q7 | Does the Pi 5 EEPROM TFTP boot fetch `config.txt`, `kernel8.img`, the DTB and `ramfsfile`? | The network-boot loop depends on it | `tcpdump -i <interface> port 67 or 69` during a network boot; update `docs/network-boot.md` |
| Q8 | Does the Pi 5 firmware honor `TFTP_PREFIX` for `config.txt`? | Determines the TFTP directory layout | Try `TFTP_PREFIX=1` with `darwintv/`; if not, root layout |
| Q9 | Does XNU accept the ADT and boot args of this loader? | The first real XNU milestone | **Under QEMU `virt`, yes: banner, then the platform panic (2026-12-05).** On the Pi 5: first network boot; serial banner |
| Q10 | Does the A76 accept the 16K XNU build and non-PAC code? | The Pi 5 is ARMv8.2, not Apple silicon | **Under QEMU's `cortex-a76`, to `bsd_init` (2026-12-05).** On the Pi 5: check for PAC/illegal-instruction faults |
| Q32 | What is `CTR_EL0` on the bench Pi 5? | The kernel hard-codes 64-byte cache lines for `BCM2712` (`MMU_CLINE 6`, patch 0015); QEMU's model answers `0x8444c004` | The loader prints `ctr:` on the first boot; if bits [19:16] or [3:0] are not 4, fix the board header |
| Q33 | Does the kernel run Secure or Non-secure on the Pi 5, and does the timer's interrupt reach it? | The GICv2 driver (patch 0021) writes the same registers for both views, by the book; only the board can say which view it gets | First boot with `build/xnu-pi5/payload.step2.bin`: the kernel's GIC line, then whether the boot passes the points that wait on the timer. A timer taken as a FIQ would end in `sleh_fiq` |
| Q34 | Does the Pi 5's core report PAN (`ID_AA64MMFR1_EL1.PAN`)? | The kernel now declares it for `BCM2712` (patch 0030), from the Cortex-A76 manual and QEMU's model; if the core did not have it, every copy to or from a process would be wrong | The loader prints `mmfr1:` on the first boot: `ID_AA64MMFR1_EL1`, whose PAN field is bits [23:20] (0: not implemented, 1: PAN, 2: PAN with S1E1R and S1E1W); or boot `payload.step3.bin`: without PAN the first syscall of process 1 would hang as it did under QEMU before the patch |
| Q35 | Why does IOKit matching never complete on BCM2712? | Two 30 s waits per boot come back empty although the platform expert exists; no driver will match while this lasts | Breakpoints on `IOService::waitForMatchingService` and on the expert's `start`/`registerService` under QEMU; check what the matching dictionary asks for |

## P1 — first XNU bring-up

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q11 | Should the first interrupt path be `pe_gicv2.c` or the IOKit `BCM2712InterruptController`? | GIC/timer is the hardest early driver; the prior-art branch chose IOKit | Start with `pe_gicv2.c` for timer/console (ADR 0009), then evaluate the IOKit driver for SPI/userland. **The pexpert path is in (patch 0021: the timer, as an IRQ, under QEMU); the IOKit controller remains to be done for the SPIs** |
| Q12 | Is GIC INTID 27 (DT PPI 11) the virtual timer on the Pi 5? | XNU's rtclock needs it | Read `GICD_ISENABLER`/timer; test timer ticks; verify `CNTFRQ_EL0`. **Under QEMU, yes: deadlines of 10 and 20 ms are served on time (2026-12-05). On the Pi 5: see Q33** |
| Q13 | Does PSCI `CPU_ON` work through the Pi 5 TF-A? | SMP is deferred, but needed later | `smc` call test from the loader; start secondary cores |
| Q14 | Does the PL011 console work on the Pi 5 with the firmware's divisor? | The console is the primary debug channel | **Under QEMU `virt`, yes (patch 0014, 2026-12-05).** On the Pi 5: serial banner; test RX |
| Q15 | What is the correct `arm-io/ranges` and `soc` base for the ADT? | The serial/GIC nodes are offsets from it | **The rule is settled (2026-12-05): XNU adds the parent address of `/arm-io` (second word of `ranges`) to every `reg`; `docs/facts.md`, "SoC base".** On the Pi 5: `0x107c000000` from the DTS, confirmed by the banner on the UART |
| Q16 | Which of the two Linux SD behaviours does the Pi 5 SD slot need? **Partly answered 2026-12-06:** `cfg` is the second `reg` region of `sdio1`, `0x10_00fff400` (0x200); `busisol` and `lcpll` were `reg-names` of the `rpi-6.6.y` node and are gone from the branch that built the firmware DTB (`lcpll` survives only in the SD Express path, which the Pi 5 tree cannot reach); the driver is `sdhci-brcmstb.c`, not `sdhci-of-dwcmshc.c`; it writes four `cfg` registers (`docs/research/2026-12-06-pi5-storage-pcie-rp1.md`, sections 6.2 and 6.6) | The microSD root depends on it | On hardware, with patch 0037: read the capabilities register at `0x10_00fff040`, apply the four `cfg` writes of section 6.2, and compare with mainline v7.3 on a Pi 5, which runs the slot without the clock callback and the command-queue write |
| Q17 | Does the firmware framebuffer mailbox path work under XNU? | The tvOS UI needs a framebuffer | Mailbox `FB_ALLOCATE`/`FB_GET_INFO`; test a solid color |
| Q18 | What is the exact `/product` identity of `AppleTV5,3`? | `MobileGestalt`/`PineBoard` need it | Extract `DeviceTree.j42dap.im4p`, decompress the ADT, read `/product` |

## P2 — tvOS and long tail

| ID | Question | Why it matters | How to answer |
|---|---|---|---|
| Q19 | Is the tvOS 16.6 userland arm64 or arm64e? | PAC would fault on A76 | Inspect the dyld shared cache and a few binaries with `otool`/`lief`/`ipsw` |
| Q20 | What are the APFS volumes inside `096-56462-077.dmg`? | The HFS+ root build needs the system/data layout | Decompress the UDIF; `apfs-fuse`; list volumes |
| Q21 | What does `PineBoard` require from IOKit (display, HID, keybag)? | The UI will crash-loop without them | `launchd` logs, `dyld` traces, `ios-sweet`/HakiOS analogues |
| Q22 | Which daemons must be disabled for the Pi 5? | Avoid crash loops and slow boot | Compare `ios-sweet` `sweet-root-tweaks.py`; test |
| Q23 | What is the RP1/PCIe topology for USB/Ethernet/GPIO? **Partly answered 2026-12-06:** RP1 is PCI device `1de4:0001` on `pcie2` (`0x10_00120000`); its peripherals are at CPU `0x1f_00000000` plus their RP1 offset (USB0 `+0x200000`, USB1 `+0x300000`, Ethernet `+0x100000`, GPIO `+0xd0000`); its 61 interrupts are MSI-X writes to `mip0` (`0x10_00130000`), which raises GIC SPIs 128 to 191 (`docs/research/2026-12-06-pi5-storage-pcie-rp1.md`) | M6 input/network | On a Linux Pi 5: `sudo lspci -vv` for the bus and device numbers, the BAR sizes and the MSI-X table, `dmesg` for "link up", and `/proc/interrupts` for the SPI of each RP1 interrupt. From the loader on hardware: read `0x10_00124068` to learn whether the firmware leaves the link up |
| Q24 | Is V3D/VideoCore VII feasible under XNU? | GPU acceleration | Mesa V3D driver, Linux DRM; long-term |
| Q25 | What is the legal boundary for the tvOS userland? | Avoid distributing Apple files | `NOTICE`, `THIRD_PARTY_LICENSES.md`, `docs/tvos.md`; not legal advice |
| Q26 | Can PSCI `CPU_ON` start cores that the loader parked in `wfe`? | SMP is deferred, but the parked-core model may block it | Test on QEMU/Pi 5; compare with TF-A held state; update `docs/boot-flow.md` |
| Q27 | Which closed kexts/services are required by tvOS (AMFI, Sandbox, AppleKeyStore, etc.)? | The plan stubs security, but the exact dependency set is unverified | Read `launchd`/`dyld` failures, `ios-sweet`/HakiOS stubs; add to `docs/open-questions.md` and patches |
| Q28 | Should the BCM2712 port be backported to `xnu-8796.141.3` or repin to `xnu-on-pi`? | The prior branch diverges (merge base .101.5), uses 4K and IOKit GIC. Correction 2026-12-05: `xnu-on-pi` is 23 commits on top of `xnu-12377.121.6` (the "33 ahead" counts 10 release snapshots), so a backport carries every hunk across one kernel generation | ADR 0009 chose backport; revisit only if backport cost is prohibitive |
| Q29 | What is the ARM generic timer frequency (`CNTFRQ_EL0`)? | The DTS has no timer frequency; the ADT currently assumes 54 MHz | The loader prints it as `cntfrq:` (commit e71bbcd) and patches `timebase-frequency` from it (commit 71ec6ec); run it on the board, then update `facts.md` and the ADT/payload |
| Q30 | Does Pi 5 TFTP firmware load `bcm2712-rpi-5-b.dtb` from the TFTP tree? | The loader needs the firmware DTB for `/memory` | Add the DTB to the TFTP tree; `tcpdump`; serial `dtb:` pointer |
| Q31 | What is the measured TFTP time for a 15 MB payload? | Stop-and-wait TFTP is not line-rate; current docs have no measurement | Measure after the first network boot; update `docs/network-boot.md` and `docs/facts.md` |

## Answered questions

Move answered items here with a one-line answer and a link to the fact row. Do not delete the
history; it is how the next agent knows what was already tried.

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
