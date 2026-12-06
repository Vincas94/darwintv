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

## Applied series: board (0014–0021)

The BCM2712 port as it stands, in two steps. The first (0014–0018) goes from a kernel that builds
to one that prints its banner; the second (0019–0021) goes from the banner to `bsd_init`, with
the timer's interrupt delivered by the GIC. Each of 0016 to 0021 answered a panic or a hang,
measured under QEMU.

| # | Patch | What it does |
|---|---|---|
| 0014 | a polled PL011 console that takes its address from the device tree | `pexpert/arm/pe_serial.c` and a new `pexpert/pexpert/arm/pl011.h`, compiled when a board defines `PL011_UART`: the console is the first node whose `compatible` is `arm,pl011`, its `reg` an offset into the SoC; 8N1 with the FIFOs, the baud divisor inherited from the firmware; polled, no interrupt |
| 0015 | the BCM2712 machine configuration | `makedefs/MakeInc.def` (`-mcpu=cortex-a76`), `osfmk/arm64/proc_reg.h` (64-byte cache lines), a new `pexpert/pexpert/arm64/BCM2712.h` (`__ARM_16K_PG__`, `PL011_UART`, `NO_MONITOR`), `board_config.h` (`MAX_CPUS 4`), and a new `config/MASTER.arm64.bcm2712`: the options of `MASTER.arm64.bcm2837` without `no_printf_str` |
| 0016 | keep the zones of a size class within the array | `osfmk/kern/kalloc.c`: a size class gets at most 31 zones; the published code asserts it and writes past the array otherwise |
| 0017 | corecrypto random without a crypto module | `libkern/crypto/corecrypto_rand.c`: the four random entry points fall back to `read_frandom()` when no table is registered |
| 0018 | skip the trust cache runtime and the RTC wait | the two `BCM2837` guards of `osfmk/kern/startup.c` and `iokit/Kernel/IOStartIOKit.cpp` take `BCM2712` too |
| 0019 | a platform expert in the kernel | `iokit/Kernel/arm/BCM2712PlatformExpert.cpp`, an `IODTPlatformExpert`, with its entry in `iokit/KernelConfigTables.cpp`: matched by the root `compatible`, `brcm,bcm2712` and `linux,dummy-virt`. Its `start()` announces the CPU count with `ml_set_max_cpus()` |
| 0020 | the early DRBG stays the generator | `osfmk/prng/prng_random.c`: `read_random()` and `write_random()` use it when no PRNG was installed, with interrupts masked around it |
| 0021 | GICv2 brings the timer's interrupt to `rtclock_intr()` | `pexpert/arm/pe_gicv2.c`, called from `pe_arm_init_interrupts()`: the controller and the interrupt come from the device tree; one handler for every IRQ of the boot CPU |

What these change, beyond making the kernel boot:

- **0015.** The RELEASE kernel keeps the strings of `printf()` (about 45 KB). A stock RELEASE
  kernel prints nothing of its own; `kprintf()` stays silent either way.
- **0015.** The cache line size, the CPU count and the cluster count are hard-coded for the SoC
  (`MMU_CLINE 6`, `MAX_CPUS 4`, `MAX_CPU_CLUSTERS 1`); only the addresses come from the device
  tree.
- **0016.** The types of a size class beyond its 31 zones get no zone of their own: one hardening
  of kalloc types is weaker on this kernel than its policy asks.
- **0017, 0020.** The kernel's random numbers come from the corecrypto HMAC DRBG behind
  `early_random()`, never from the crypto module's generator, and `cc_rand_generate()` answers
  "no crypto". That generator is never fed the entropy the kernel collects, except by callers of
  `write_random()`; its seed is what the loader puts in `/chosen/random-seed`, and the loader
  builds those bytes from the counter and an xorshift. Its only lock is interrupt masking, which
  holds for one CPU. A kernel that needs more than that needs a PRNG of its own.
- **0018.** No trust cache, so nothing can be code-signed; no wait for an RTC, so the calendar
  starts without one.
- **0019.** One class for two machines, the Pi 5 and QEMU `virt`: nothing it does differs, the
  addresses being in the tree. It announces as many CPUs as the tree has, so it is right only
  with `cpus=1`.
- **0021.** Only the boot CPU's interface is brought up and only the timer is enabled; every
  interrupt a firmware left enabled is disabled, and its pending and active state cleared. The
  timer is taken as an IRQ, not a FIQ (note of 2026-12-05 under ADR 0009). An interrupt the
  handler does not expect is acknowledged and counted, not disabled.

Left alone on purpose: the `start.s` block that routes the Pi 3's timer. It is Pi 3 hardware
init, and the BCM2712 takes its timer as a GIC interrupt.

Result under QEMU (`docs/building-xnu.md`): the banner, then `bsd_init`, then

```text
panic(cpu 0 caller 0xfffffff007591130): pthread kernel extension not loaded (function table is NULL). @pthread_shims.c:318
```

## Board series (planned, from 0022)

| # | Patch | Files | Depends on | Purpose |
|---|---|---|---|---|
| 0022 | pthread kernel component | `bsd/kern/pthread_shims.c`, a start-up hook; the kernel half of Apple's published libpthread | 0021 | `pthread_init()` panics without it, and process creation dereferences its table |
| 0023 | Interrupts for drivers | an `IOInterruptController` over the same GIC | 0021 | SPIs for the UART, SDHCI, display; the choice ADR 0009 defers |
| 0024 | Secondary CPUs | an `IOCPU` provider, PSCI through TF-A | 0022 | `cpus=` above 1. `random_cpu_init()` refuses a second CPU while the early DRBG is the generator |
| 0025 | Entropy | a PRNG in the kernel, fed by the board | 0020 | Replaces the permanent early DRBG |
| 0026 | mockfs + static userland | `bsd/miscfs/mockfs/*`, build config | 0022 | First `launchd`/shell from RAM |
| 0027 | SDHCI | new `bsd/dev/arm64`/IOKit driver, ADT node | 0023 | microSD block device |
| 0028 | HFS+ | config + Apple's open-source HFS+ | 0027 | tvOS root mount |
| 0029 | Display | `MiniIOSurface`, `MiniIOMobileFramebuffer` (adapted) | 0026 | `backboardd`/`PineBoard` display |
| 0030 | HID | `IOHIDFamily` + UART-injected events | 0029 | Input for bring-up |
| 0031 | Security stubs | permissive AMFI/sandbox, `AppleKeyStore` stub | 0026 | Userland daemons start |

This plan changes with what each boot shows; the dependency order is the part to keep. What a
boot shows about the core itself (no PPL on this core, for instance) is fixed as it appears.

## Backport reference

The newer `tansanrao/xnu` branch **`xnu-on-pi`** (head `0c7ff382`) has a BCM2712 port. Its 23
port commits sit on `xnu-12377.121.6`, one kernel generation past our pin (the "merge base
`xnu-8796.101.5`, 33 ahead / 2 behind" of GitHub's compare view counts the 10 release snapshots
in between), it uses **4 KiB** pages, and it uses an **IOKit** GIC driver. Treat it as a reference
for files and hardware sequencing, not as a cherry-pick source. See
[ADR 0009](decisions/0009-bcm2712-backport.md).

## Interrupt path

The pexpert **GICv2** path exists (patch 0021): the timer's interrupt, for the boot CPU. The
IOKit `BCM2712InterruptController.cpp` from `xnu-on-pi` is what drivers need for SPIs and for a
second CPU; it would attach at the same point. Record that choice in an ADR when the UART, SDHCI
or display IRQs land.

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
