# Roadmap

Status as of 2026-12-05, branch `hil/pi5-bringup`. A milestone is done only when its exit
criterion is reproducible by someone else.

| Milestone | Status | Exit criterion | Main work |
|---|---|---|---|
| **M0 — Reference** | in progress | Pi 4 XNU reference boots under QEMU; tvOS 16.6 IPSW extracts cleanly | QEMU `raspi4b`, `qemu-virt-dtb`; IPSW tooling, ADT writer; HIL bench harness is in place |
| **M1 — Hello UART** | in progress | `DarwinTV loader` banner on the Pi 5 debug UART | `bootloader/`, `configs/pi5/`; loader done and checked under QEMU, first Pi 5 boot waits for the EEPROM `BOOT_ORDER` change |
| **M2 — XNU console** | in progress | XNU banner and `bsd_init` on the Pi 5 UART | loader handoff verified with the real kernel under QEMU; the `BCM2712` kernel builds without the KDK and prints its banner under QEMU, where it stops at the platform panic; next: platform expert, GICv2 and timer (`patches/0019` onward), then the first Pi 5 boot |
| **M3 — Interrupts** | planned | GICv2 timer and UART RX IRQs stable | GIC-400 driver, PPI 27, SPI attach |
| **M4 — Root** | planned | HFS+ root mounts; `launchd` starts | M4a RAM-disk root via U-Boot; M4b SDHCI + HFS+ persistent root |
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
