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

## Applied series: board (0014–0034)

The BCM2712 port as it stands, in four steps. The first (0014–0018) goes from a kernel that builds
to one that prints its banner; the second (0019–0021) goes from the banner to `bsd_init`, with
the timer's interrupt delivered by the GIC; the third (0022–0030) goes from there to a first
userland process, started from a RAM disk; the fourth (0031–0034) completes IOKit matching and
gives the RAM disk a file system with many files. Each patch from 0016 on answered a panic, a hang
or a wait, measured under QEMU.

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
| 0022 | the kernel half of libpthread in the kernel image | `bsd/pthread/pthread_static.c` calls `pthread_start()` at start-up for the boards without kexts; `scripts/xnu/deps.sh` builds it from Apple's published libpthread, at `libpthread-514.100.2` |
| 0023 | no TCP Fast Open without the crypto module | `bsd/netinet/tcp_subr.c`: without the module there is no key, so Fast Open stays off |
| 0024 | mockfs builds for the boards without kexts | `config/MASTER` (`MOCKFS` under `nos_arm_pmap`) and three build fixes |
| 0025 | a RAM-disk root when no platform expert has matched | `iokit/bsddev/IOKitBSDInit.cpp`: `IOSecureBSDRoot()` no longer dereferences a NULL platform expert; the memory device `rd=` names is mounted, logged as not authenticated until 0032; any other root is a panic |
| 0026 | SHA-256 from the kernel's own corecrypto | `libkern/crypto/corecrypto_sha2.c`: the three `SHA256_*` functions use `ccsha256_di()` when no table is registered |
| 0027 | no memory-backed shortcut on a 64-bit kernel | `bsd/miscfs/mockfs/mockfs_vfsops.c`: the shortcut was written for a 32-bit kernel with 4 KiB pages |
| 0028 | a static executable under `allow_static_exec` | `bsd/kern/mach_loader.c`: a RELEASE kernel refuses static executables; that boot-arg lets one through |
| 0029 | an AMFI interface for the boards without its kext | `bsd/kern/amfi_static.c`: no entitlement, ever; a program that carries any is refused at exec |
| 0030 | the core of BCM2712 enforces PAN | `pexpert/pexpert/arm64/board_config.h` declares `__ARM_PAN_AVAILABLE__`, so `copyio()` clears PAN around its copies |
| 0031 | the keys a resource root has matched, without the kexts | `iokit/Kernel/IOService.cpp`: `doServiceMatch()` takes the property keys of IOResources when no personality matches, so a wait on `IOResourceMatched` is answered |
| 0032 | the expert of BCM2712 registers itself | `iokit/Kernel/IOPlatformExpert.cpp`: on BCM2712, `start()` calls `registerService()` |
| 0033 | the kernel's own MD5 without the crypto module | `libkern/crypto/md5.c` (new), `corecrypto_md5.c`, `crypto_internal.h`: `MD5Init`, `MD5Update` and `MD5Final` work when no table is registered |
| 0034 | the MS-DOS file system in the kernel image | Apple's msdosfs.kext sources (`msdosfs-529.80.4`) in `bsd/msdosfs/`, wrappers in `bsd/miscfs/msdosfs/`, tried before mockfs at root |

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
- **0018.** No trust cache, so nothing is trusted by signature; no wait for an RTC, so the
  calendar starts without one.
- **0019.** One class for two machines, the Pi 5 and QEMU `virt`: nothing it does differs, the
  addresses being in the tree. It announces as many CPUs as the tree has, so it is right only
  with `cpus=1`.
- **0021.** Only the boot CPU's interface is brought up and only the timer is enabled; every
  interrupt a firmware left enabled is disabled, and its pending and active state cleared. The
  timer is taken as an IRQ, not a FIQ (note of 2026-12-05 under ADR 0009). An interrupt the
  handler does not expect is acknowledged and counted, not disabled.

- **0022.** The pthread function table is linked into the kernel image, from a libpthread chosen
  by date and by what compiles against this tree (`libpthread-514.100.2`); whether it is the
  pthread of iOS 16.6 is not established.
- **0023.** `net.inet.tcp.fastopen` stays a plain integer: set by root on a kernel without the
  crypto module, the next Fast Open cookie panics.
- **0025.** The RAM disk of `rd=md0` is never authenticated: it is what the loader copied, checked
  by a CRC32.
- **0026.** SHA-384 and SHA-512 still need the crypto module.
- **0028.** Under `allow_static_exec` the kernel runs any well-formed arm64 static executable.
- **0029.** The largest relaxation of the series. A program without entitlements runs whatever
  signed it: no MAC policy is registered for the signature, so no trust is looked up. Before the
  patch the kernel crashed at the same place; nothing validated signatures then either. A program
  with any entitlement is refused; the trust-cache and CoreEntitlements entry points stay NULL, so
  a path that needs one panics.
- **0030.** PAN stays enforced; the kernel reaches a process's memory only from `copyio()`. The
  Cortex-A76 has it, and QEMU's model enforces it; the Pi 5's own `ID_AA64MMFR1_EL1.PAN` has not
  been read.
- **0031.** Not guarded by a board: the code is in every kernel built from the tree, and runs
  when the catalogue has no personality for a resource root, which is every pass of it in a
  kernel that boots without the kexts.
- **0032.** Since it the root is mounted unauthenticated without the line that said so at the
  mount: the expert says it once, when it registers. Nothing checks the root device.
- **0033.** MD5 is not a signature here: the digest gives an MS-DOS volume its UUID
  (`msdosfs_generate_volume_uuid()`) and feeds the transforms of `ah_core.c`. SHA-1, SHA-384 and
  SHA-512 still need the crypto module.
- **0034.** A FAT volume keeps no permissions, so every file of it has mode 0755 and owner 99:99
  (`msdosfs_getattr()`): any file is executable, by anyone. The root is read-only, as every root
  is (`vfs_rootmountalloc_internal()`), and nothing of the volume is verified. The image needs a
  `/dev` directory, where devfs mounts: without it nothing opens `/dev/console`.

Left alone on purpose: the `start.s` block that routes the Pi 3's timer. It is Pi 3 hardware
init, and the BCM2712 takes its timer as a GIC interrupt.

Not left alone on the bench: the same file enables FP/SIMD with one write to `CPACR_EL1` and no
context synchronization event after it (`osfmk/arm64/start.s:763`), and on the Pi 5 the kernel of
`patches/0001`–`0030` printed nothing in nine boots. The loader enables FP/SIMD before the jump
since `bcf4ffc`; 0035 gives the kernel an `isb` of its own, which only the bench can validate
(`docs/facts.md`, "FP/SIMD at the kernel's entry").

Result under QEMU (`docs/building-xnu.md`), QEMU 11.1.0, the `virt` machine with `-cpu cortex-a76`:

```text
BCM2712: the platform expert is registered; nothing answers SecureRootName, so no root device is authenticated
BSD root: md0, major 1, minor 0
load_init_program: attempting to load /sbin/launchd
launchd: 0 of 4 programs failed; adopting what is left
dtv-sh: the programs of the image, one to a line; a word without a slash
dtv#
```

The RAM disk is `tools/init/rootfs.img`, a FAT volume made by `tools/init/mkrootfs.sh`. The
`/sbin/launchd` of the image runs four test programs (`fork`, `exec` of a second program, a pipe,
three threads) and then starts `/bin/dtv-sh`, the shell of the serial console. Process 1 starts at
0.48 s, and the prompt is up at 0.55 s; before 0031 and 0032 process 1 came at 60.3 s. A RAM disk
that holds the bare executable `tools/init/dtv-init` still boots, through mockfs, with process 1
at 0.41 s. Console input is no longer a patch: it is the boot argument `serial=3`.

## Board series (planned, from 0035)

| # | Patch | Depends on | Purpose | Ported from |
|---|---|---|---|---|
| 0035 | a context synchronization event after the FP/SIMD enable | — | `osfmk/arm64/start.s` writes `CPACR_EL1` and goes on; the Cortex-A76 of the bench did not apply the write before the next instruction, and the kernel printed nothing in nine boots. Cannot be validated under QEMU, which applies the write at once: the bench decides | — (xnu-on-pi enables FP/SIMD in its own loader too, `loader/start.S`, and has no kernel-side fix) |
| 0036 | a PRNG of the kernel's own | 0020 | The early DRBG is the permanent generator since 0020, and `random_cpu_init()` panics on a secondary CPU while no PRNG is installed | ios-sweet 0014; Inokinoki 0021  |
| 0037 | Interrupts for drivers | 0021 | An `IOInterruptController` over the same GIC: SPIs for the UART, SDHCI, display; the choice ADR 0009 defers | Inokinoki 0040 (`BCM2711GIC.cpp`); xnu-on-pi, read: keep the timer and the IPIs in the pexpert handler, add the receive interrupt of the PL011, never write `GICD_IGROUPR` |
| 0038 | Secondary CPUs | 0036, 0037 | An `IOCPU` for BCM2712 (the kernel links the generic ones of `IOCPU.cpp`), PSCI `CPU_ON`, IPIs; `cpus=` above 1 | ios-sweet 0018, 0065, 0078; Inokinoki 0023 (the boot CPU as an `IOCPU`); xnu-on-pi, read: PSCI `CPU_ON` through a trampoline of the loader, the boot CPU registered first |
| 0039 | SHA-1 and SHA-384/512 without the crypto module | 0026, 0033 | `corecrypto_sha1.c` and `corecrypto_sha2.c` still read the table the module never registers | ios-sweet 0032, 0033; Inokinoki 0028, 0029  |
| 0040 | Apple's user-side libpthread | 0022 | Threads were exercised through the kernel's ABI alone; Apple's libpthread needs headers the public SDK lacks | ios-sweet 0019  |
| 0041 | a writable root | 0034 | The RAM-disk root is read-only and FAT gives every file one mode | ios-sweet 0029 (unsealed root), 0031 (`rootrw=1`), 0052 (atomic renames) |
| 0042 | entropy from the board | 0036 | A PRNG fed by the board, in place of the seed the loader builds | xnu-on-pi `b80a4ff`, read: the RNG200 protocol, an `entropy-source` node and the kernel reader |
| 0043 | SDHCI | 0037 | microSD block device; no QEMU model, hardware only | Inokinoki 0038 (`bcm2837_sd.c`: the controller of the Pi 3 and 4, not the Pi 5's)  |
| 0044 | HFS+ | 0043 | tvOS root mount; `bsd/hfs` is not in the published tree | ios-sweet 0026; Inokinoki 0035  |
| 0045 | launchd and the shared cache | 0034, 0036, 0044, 0048, 0049 | Apple's userland from a tvOS IPSW, on the HFS+ root of 0044, with the entitlements of 0048 and the policy of 0049 first | ios-sweet 0029, 0031, 0052 for the root; 0059 and 0061 for the identity and the display size |
| 0046 | Display | 0045 | `MiniIOSurface`, `MiniIOMobileFramebuffer` (adapted) | ios-sweet 0046, 0056; Inokinoki 0047 to 0049  |
| 0047 | HID | 0046 | `IOHIDFamily` + UART-injected events | ios-sweet 0058  |
| 0048 | AMFI with entitlements, and AppleKeyStore | 0029 | ios-sweet 0035, 0036 and 0038 replace our 0029, which refuses every entitlement: Apple's launchd needs some | ios-sweet 0035, 0036, 0038, 0040, 0045 (AppleKeyStore and watchdog stand-ins) |
| 0049 | a sandbox policy | 0048 | Apple's userland expects one where our kernel has none | ios-sweet 0050, 0064 (the permissive policy and `PRIV_WORK_INTERVAL`) |
| 0050 | the upper bank of memory | — | Q37: the kernel has 964 MiB of the board's 4 GB; how xnu-on-pi describes the banks of a Pi 5 is read, then written | — (xnu-on-pi gives its kernel one contiguous range too: the upper bank is not managed there either) |
| 0051 | crash reports with a reason | 0045 | Apple's daemons die with a reason that the serial line must show: the bench has no other channel | ios-sweet 0043, 0044, 0066 |
| 0052 | AES without the crypto module | — | `g_crypto_funcs` is still NULL on ours; their kernel died in `tcp_init` and on `lo0` without it | ios-sweet 0020 |
| 0053 | a clean restart | 0019 | `PSCI_SYSTEM_RESET` in the `haltRestart` of our expert: the only restart path the reference has for BCM2712, and a clean reboot for the bench | xnu-on-pi, read |

The column "Ported from" names the patch of `ios-sweet` (MIT) or of `Inokinoki/xnu-bcm2711-hackintosh"`
(Apache-2.0, on our tag) that answers the row, or what is read in `xnu-on-pi` and written again
([ADR 0010](decisions/0010-port-from-the-ecosystem.md)); `—` means that none was found.
The notes of 2026-12-06 under `docs/research/` describe each one.

Console input is not in the table: the boot argument `serial=3` starts the kernel's own reader of
the UART (`docs/facts.md`, "Console input on BCM2712").

This plan changes with what each boot shows; the dependency order is the part to keep. What a
boot shows about the core itself (no PPL on this core, for instance) is fixed as it appears.

The microSD slot is on the SoC, not behind RP1: `sdio1` at `0x10_00fff000` on SPI 273, bound in
Linux by `sdhci-brcmstb.c`. So 0043 needs driver interrupts (0037) and nothing from PCIe. RP1
(USB, Ethernet, the 40-pin header) is a device of the third PCIe root complex and is not in the
table; its map is [the research note of 2026-12-06](research/2026-12-06-pi5-storage-pcie-rp1.md).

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
second CPU; it would attach at the same point (patch 0037 in the table). Record that choice in an
ADR when the UART, SDHCI or display IRQs land.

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
