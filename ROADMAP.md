# Roadmap

Status as of 2026-12-07, branch `hil/pi5-bringup`. A milestone is done only when its exit
criterion is reproducible by someone else.

| Milestone | Status | Exit criterion | Main work |
|---|---|---|---|
| **M0 — Reference** | in progress | Pi 4 XNU reference boots under QEMU; tvOS 16.6 IPSW extracts cleanly | QEMU `raspi4b`, `qemu-virt-dtb`; IPSW tooling, ADT writer; HIL bench harness is in place |
| **M1 — Hello UART** | in progress | `DarwinTV loader` banner on the Pi 5 debug UART | `bootloader/`, `configs/pi5/`; loader done and checked under QEMU, first Pi 5 boot waits for the EEPROM `BOOT_ORDER` change |
| **M2 — XNU console** | in progress | XNU banner and `bsd_init` on the Pi 5 UART | under QEMU: loader handoff verified with the real kernel, then banner, platform expert, timer interrupt and `bsd_init` (`patches/0001`–`0021`), then a RAM-disk root and a first process (`patches/0022`–`0030`); next: IOKit matching (`patches/0031` onward) and the first Pi 5 boot |
| **M3 — Interrupts** | in progress | GICv2 timer and UART RX IRQs stable | the timer's interrupt is taken under QEMU through a pexpert GICv2 driver (patch 0021); UART RX and the SPIs for drivers are not done |
| **M4 — Root** | in progress | HFS+ root mounts; `launchd` starts (Apple's `launchd` on the Pi 5 since 2026-12-07, gate G1b) | M4a RAM-disk root: mounted under QEMU with a static program as process 1 (mockfs holds one file; a file system with many files is next); M4b SDHCI + HFS+ persistent root, planned |
| **M5 — PineBoard** | planned | tvOS home screen drawn at 1080p | IOSurface, IOMobileFramebuffer, HID, identity |
| **M6 — Long tail** | planned | usable input/network/GPU | RP1/PCIe, USB, BT, V3D |

## Exit gates ([ADR 0012](docs/decisions/0012-resume-behind-two-gates.md))

The work was closed and published on 2026-12-06 and resumed the same evening behind two gates.
A gate that is not passed within its budget stops the work.

| Gate | Criterion | Where | Budget |
|---|---|---|---|
| G1a | Apple's `launchd` is process 1 and starts one of Apple's daemons | QEMU | three or four sessions; **passed in one** (2026-12-06, 23:01) |
| G1b | the same | the Pi 5 | none in ADR 0012 (three proposed on 2026-12-07); **passed in two** (2026-12-07, 07:59): a root of 616 MiB, read from the card behind the kernel |
| G1c | a frame of Apple's interface on HDMI, drawn by the processor | the Pi 5 | **six sessions** (set by the author on 2026-12-07: `PineBoard` is the goal); asks for the driver of the card (SDHCI) |
| G2a | a program of ours clears the screen through Mesa | the Pi 5 | within the six sessions of gate 2, passed by the third |
| G2b | CoreAnimation draws through a Metal device of ours over Mesa | the Pi 5 | six sessions, G2a being passed by the third (set on 2026-12-07) |

## Deliberately deferred

- SMP (`cpus=1` first; PSCI + GIC SGIs later).
- High memory above 4 GB (the first boot caps the kernel window below the BCM2712
  peripheral hole).
- RP1 (USB, Ethernet, 40-pin GPIO).
- GPU acceleration after gate 1, through Mesa
  ([the study](docs/research/2026-12-06-gpu-through-mesa.md)).

## Non-goals

- Apple ID, iCloud, the App Store, activation servers.
- Distributing Apple firmware or userland.
