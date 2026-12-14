# Roadmap

Status as of 2026-12-05, branch `hil/pi5-bringup`. A milestone is done only when its exit
criterion is reproducible by someone else.

| Milestone | Status | Exit criterion | Main work |
|---|---|---|---|
| **M0 — Reference** | in progress | Pi 4 XNU reference boots under QEMU; tvOS 16.6 IPSW extracts cleanly | QEMU `raspi4b`, `qemu-virt-dtb`; IPSW tooling, ADT writer; HIL bench harness is in place |
| **M1 — Hello UART** | in progress | `DarwinTV loader` banner on the Pi 5 debug UART | `bootloader/`, `configs/pi5/`; loader done and checked under QEMU, first Pi 5 boot waits for the EEPROM `BOOT_ORDER` change |
| **M2 — XNU console** | in progress | XNU banner and `bsd_init` on the Pi 5 UART | under QEMU: loader handoff verified with the real kernel, then banner, platform expert, timer interrupt and `bsd_init` (`patches/0001`–`0021`), then a RAM-disk root and a first process (`patches/0022`–`0030`); next: IOKit matching (`patches/0031` onward) and the first Pi 5 boot |
| **M3 — Interrupts** | in progress | GICv2 timer and UART RX IRQs stable | the timer's interrupt is taken under QEMU through a pexpert GICv2 driver (patch 0021); UART RX and the SPIs for drivers are not done |
| **M4 — Root** | in progress | HFS+ root mounts; `launchd` starts | M4a RAM-disk root: mounted under QEMU with a static program as process 1 (mockfs holds one file; a file system with many files is next); M4b SDHCI + HFS+ persistent root, planned |
| **M5 — PineBoard** | planned | tvOS home screen drawn at 1080p | IOSurface, IOMobileFramebuffer, HID, identity |
| **M6 — Long tail** | planned | usable input/network/GPU | RP1/PCIe, USB, BT, V3D |

## Deliberately deferred

- SMP (`cpus=1` first; PSCI + GIC SGIs later).
- High memory above 4 GB (the first boot caps the kernel window below the BCM2712
  peripheral hole).
- RP1 (USB, Ethernet, 40-pin GPIO).
- GPU acceleration (CPU rendering first).

## Non-goals

- Apple ID, iCloud, the App Store, activation servers.
- Distributing Apple firmware or userland.
