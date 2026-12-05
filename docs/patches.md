# XNU patch plan

The repository does not fork XNU. `scripts/fetch-xnu.sh` checks out `xnu-8796.141.3`, and
`scripts/apply-patches.sh` applies `patches/*.patch` in order. Each patch is one logical change.

## Applied series: build (0001–0013)

What it takes to compile and link the published `xnu-8796.141.3` with Xcode 27.2 and no KDK, in
Apple's in-tree `BCM2837` configuration. None of it is Pi 5 work. `scripts/build-xnu.sh` applies
the series and builds; the result is `RELEASE_ARM64_BCM2837`, 9.6 MB, no undefined symbol
(`docs/building-xnu.md`).

| # | Patch | What it does |
|---|---|---|
| 0001 | drop a clang flag Xcode 27 no longer has | `-enable-trivial-auto-var-init-zero-…` out of the kernel's C flags |
| 0002 | disable the warnings clang 21 adds to | `-Wno-*` for the diagnostics this compiler raises on the published code |
| 0003 | ignore `-Wformat` where a printf format reaches `os_log` | `-Wno-format` on those translation units |
| 0004 | declare uio stack buffers with `UIO_STACKBUF` | 12 files of `bsd/` and `security/mac_vfs_subr.c`: the macro the current headers expect |
| 0005 | give the two `reserved10` placeholders separate names | `struct pmap` of `arm64`: the second field shadowed the first |
| 0006 | add the `kernelContent` field of `IORPC` | at the end of the struct, in both copies of the header: the `iig` of DriverKit 440 writes it in the 17 kernel halves it generates. `IOUserServer.cpp` does not (see below) |
| 0007 | ignore `-Wnontrivial-memcall` for `OSDictionary` | `libkern/conf/Makefile.template`: clang 21 checks a `bcopy` as it does `memmove` |
| 0008 | select the arm64 sources the published tree has | `config/MASTER.arm64.bcm2837`: `nos_arm_asm` and `nos_arm_pmap`, not the `ARM_EXTRAS_BASE` objects |
| 0009 | build without Apple's SART, UAT and AMCC | stand-in headers, the AMCC lines removed |
| 0010 | stand in for the unpublished per-SoC tunables | an empty `APPLY_TUNABLES` |
| 0011 | a performance controller with no counters | `kpc.c` built without the counter accessors |
| 0012 | what a SoC does for the kernel, for a core that has none | `osfmk/arm64/kernelsupport.c`: `ml_enable_monitor` is a no-op, the PoC cleanup is a no-op, `pmap_cs_configuration` is 0, no I/O filter write |
| 0013 | export only what the published kernel defines | 35 symbols out of `config/Private.arm64.exports`: nothing in the tree defines them |

Two of these change behaviour and are written down so that they are not forgotten:

- **0006.** `IORPC.kernelContent` is added for `iig`, but `IOUserServer.cpp` still does not set it,
  so a DriverKit call would read a null pointer. No DriverKit driver is in the plan for the Pi 5;
  do not add one without finishing the DriverKit 440 backport.
- **0013.** A kext that needs one of the 35 removed symbols will not link against this kernel.
  The list is in the patch.

## Board series (planned, from 0014)

Numbers 0001–0013 are taken by the build series above. The order follows what the UART can show:
the kernel banner (M1b) needs only 0014–0016, since the console is polled and takes no interrupt;
the timer and the scheduler come next. File names will change.

| # | Patch | Files | Depends on | Purpose |
|---|---|---|---|---|
| 0014 | BCM2712 board config | `makedefs/MakeInc.def`, `config/MASTER.arm64.bcm2712`, `pexpert/pexpert/arm64/BCM2712.h` | 0013 | Based on Apple's `BCM2837`/`MASTER.arm64.bcm2837`; `-mcpu=cortex-a76`, 16K pages, non-PAC. No `.MacOSX` suffix: the board configurations compile for the embedded platform |
| 0015 | BCM2837-style guards | `osfmk/kern/startup.c`, `iokit/Kernel/IOStartIOKit.cpp`, `osfmk/arm64/start.s`, `pexpert/arm/pe_serial.c` | 0014 | Mirror only the guards the Pi 5 needs (no trust cache, no RTC, timer, serial) |
| 0016 | PL011 console | `pexpert/arm/pe_serial.c`, `pexpert/arm/pl011.h` | 0014 | Debug console, base address from the ADT |
| 0017 | GICv2 | `pexpert/arm/pe_gicv2.c`, `pexpert/arm/protos.h`, config | 0014 | GICD/GICC, timer **INTID 27 (DT PPI 11)**, SPI attach |
| 0018 | Timer wiring | `osfmk/arm/arm_timer.c` and the FIQ path | 0017 | Architectural timer to rtclock |
| 0019 | Platform expert | `iokit/Kernel/arm/BCM2712PlatformExpert.cpp`, `iokit/KernelConfigTables.cpp`, `iokit/conf/files.arm64` | 0014 | Match `brcm,bcm2712`, publish CPU/device nubs |
| 0020 | Non-Apple arm64 at run time | what the boot shows: no PPL/KTRR/CTRR on the core | 0014 | Build and boot on A76. The build half is 0008–0012 |
| 0021 | mockfs + static userland | `bsd/miscfs/mockfs/*`, build config | 0019 | First `launchd`/shell from RAM |
| 0022 | SDHCI | new `bsd/dev/arm64`/IOKit driver, ADT node | 0017 | microSD block device |
| 0023 | HFS+ | config + Apple's open-source HFS+ | 0022 | tvOS root mount |
| 0024 | Display | `MiniIOSurface`, `MiniIOMobileFramebuffer` (adapted) | 0019 | `backboardd`/`PineBoard` display |
| 0025 | HID | `IOHIDFamily` + UART-injected events | 0024 | Input for bring-up |
| 0026 | Security stubs | permissive AMFI/sandbox, `AppleKeyStore` stub | 0021 | Userland daemons start |

## Backport reference

The newer `tansanrao/xnu` branch **`xnu-on-pi`** (head `0c7ff382`) has a BCM2712 port. Its 23
port commits sit on `xnu-12377.121.6`, one kernel generation past our pin (the "merge base
`xnu-8796.101.5`, 33 ahead / 2 behind" of GitHub's compare view counts the 10 release snapshots
in between), it uses **4 KiB** pages, and it uses an **IOKit** GIC driver. Treat it as a reference
for files and hardware sequencing, not as a cherry-pick source. See
[ADR 0009](decisions/0009-bcm2712-backport.md).

## Interrupt path

Start with the pexpert **GICv2** path from the Pi 4 work (`pe_gicv2.c`) for the timer and console.
The IOKit `BCM2712InterruptController.cpp` from `xnu-on-pi` is the alternative for full
SPI/userland support; record the choice in an ADR when SDHCI/display IRQs land.

## Rules

- One logical change per patch; no mixed refactors.
- Export with `git -C third_party/xnu format-patch -1 --stdout > patches/NNNN-name.patch`.
- Name `NNNN-short-description.patch`.
- `scripts/apply-patches.sh` must apply the whole series to a fresh checkout.
- Patches derived from XNU are APSL-2.0; keep Apple's notices.
- Do not add a 175 MB XNU tree to git.
- Keep a `.patch` byte-exact. A unified diff has blank context lines made of one space, and no
  editor or hook may strip them: `.pre-commit-config.yaml` keeps `trailing-whitespace` and
  `end-of-file-fixer` out of `patches/`. Export, never retype.
- If a patch changes a documented fact, update `docs/facts.md`.

## Validation

```sh
scripts/fetch-xnu.sh
scripts/apply-patches.sh
scripts/build-xnu.sh            # macOS and Xcode only: the series has to compile too
```

CI's `XNU patches` workflow applies the series on Linux. Nothing compiles it there: a build is a
macOS job, which does not exist yet (`docs/building-xnu.md`).
