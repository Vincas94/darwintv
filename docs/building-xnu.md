# Building XNU

!!! note "Status"
    Built in this repository on 2026-12-05: `xnu-8796.141.3` plus `patches/` compiles, with Xcode
    alone and no KDK, into Apple's in-tree `BCM2837` configuration. The `BCM2712` configuration, a
    boot of any kind, and a CI job are not done: those steps below are a plan. `STATUS.md` says
    where things stand.

## Why macOS

Apple's XNU build requires Xcode, Apple clang, the macOS SDK and Apple's build tools. It does not
build on Linux. The practical options are:

1. **A Mac** — what the bench uses; a full build takes about 92 s on an M4.
2. **GitHub Actions macOS runner** — free for public repositories; not set up here yet.
3. **A macOS VM** — check Apple's licensing; not recommended as the primary path.

The one thing the open build cannot give is the KDK. `scripts/build-xnu.sh` replaces what the
kernel needs from it (Step 2).

## Pin

```text
xnu-8796.141.3
```

This is the iOS 16.6 generation and the closest open-source match for tvOS 16.6. See
`docs/decisions/0003-target-appletv5-3-tvos-16.md`.

## Step 1 — fetch and patch

```sh
scripts/fetch-xnu.sh          # third_party/xnu at the pinned tag
scripts/apply-patches.sh      # patches/ in order
```

`third_party/xnu` is gitignored. Patches are APSL-2.0; keep Apple's notices.

## Step 2 — build (verified)

```sh
scripts/build-xnu.sh -j8                                  # RELEASE ARM64 BCM2837
scripts/build-xnu.sh -j8 MACHINE_CONFIGS=BCM2712          # another machine config
scripts/build-xnu.sh --deps-only                          # only the dependencies
# third_party/xnu/BUILD/obj/RELEASE_ARM64_BCM2837/kernel.release.bcm2837
```

The script applies `patches/` itself, so it works from a fresh checkout. It needs Xcode, git and
perl, installs nothing and writes nothing outside the repository. `third_party/xnu-deps/`
(gitignored) holds what it fetches and builds; the logs are in `third_party/xnu-deps/logs/`.
`-h` lists the options; make variables can be given as `NAME=VALUE`.

What stands in for the KDK (`scripts/xnu/deps.sh`):

| The KDK has | Here |
|---|---|
| `availability.pl` | `apple-oss-distributions/AvailabilityVersions`, pinned commit |
| `libfirehose_kernel.a` and its private header | compiled from `libdispatch`'s `firehose_buffer.c`, pinned commit, against the kernel tree's exported headers |
| `libcc_kext.a` | a link to Xcode's own `libclang_rt.cc_kext.a` |
| `Kernel.framework` private headers | an SDK overlay of links to the iPhoneOS SDK (plus the macOS SDK's `Kernel` and `DriverKit` frameworks for `iig`), with an empty directory where the private headers go |

Limits, all observed on the bench Mac (Xcode 27.2, clang 21):

- The kernel carries no CTF: `ctfconvert` and `ctfmerge` are not in Xcode.
- `patches/0001` to `0013` are what makes the published tree compile and link. They stand in for
  sources Apple never published (SART, UAT, the per-SoC tunables, the performance counters) and
  drop from the export list the 35 symbols nothing defines: a kext that needs one of them will
  not link against this kernel.
- The board configurations compile only for the embedded platform (`PLATFORM=iPhoneOS`), so the
  kernel is named `mach.<config>.<machine>`; the script adds `kernel.<config>.<machine>` as a link.
- `XNU_TARGET=all` (XNU's default, which also builds the kext symbol sets of `config/`) does not
  work: it needs tools Xcode 27 does not ship. The script builds the `build` target only.
- `DEVELOPMENT` and `DEBUG` have not been tried.

## Step 3 — the BCM2712 configuration (plan)

**Base it on Apple's in-tree BCM2837 port, not on a third-party RPi4 header.** The pinned tag
already has:

- `pexpert/pexpert/arm64/BCM2837.h`
- `config/MASTER.arm64.bcm2837`
- `MACHINE_FLAGS_ARM64_BCM2837` and `SUPPORTED_ARM64_MACHINE_CONFIGS` in `makedefs/MakeInc.def`
- `#ifdef BCM2837` guards in `osfmk/arm64/start.s`, `osfmk/kern/startup.c`,
  `iokit/Kernel/IOStartIOKit.cpp` and `pexpert/arm/pe_serial.c`

That is the only in-tree example of XNU on a non-Apple SoC. BCM2837 leaves the 4 KiB granule and
carries no `-mcpu`, so clang targets `apple-m1`. For BCM2712:

- `makedefs/MakeInc.def`: `SUPPORTED_ARM64_MACHINE_CONFIGS` += `BCM2712`;
  `MACHINE_FLAGS_ARM64_BCM2712` with `-mcpu=cortex-a76`
- `pexpert/pexpert/arm64/BCM2712.h`: `__ARM_16K_PG__` (16 KiB pages), `PL011_UART`,
  `ARM_ARCH_TIMER`, `NO_MONITOR`
- `config/MASTER.arm64.bcm2712`, derived from `MASTER.arm64.bcm2837`
- `pexpert/arm/pe_serial.c`: a PL011 console whose base address comes from the ADT
- a platform expert, then the GIC-400 and the timer
- the kernel must be loaded at a base that sits in a 32 MiB block as its link base does
  (`0x03000000`; `docs/facts.md`, "Bootstrap image map")

Validate each step under QEMU before the board: `make qemu BOARD=qemu-virt-dtb
QEMU_EXTRA="-initrd <payload>"` boots the loader and its payload on the `virt` machine (Cortex-A76,
GICv2, PL011), with an ADT for that machine.

### The newer BCM2712 reference branch

`tansanrao/xnu` branch **`xnu-on-pi`** (head `0c7ff382`, 2026-09-05) already contains a BCM2712
port. It is a **backport reference**, not a base:

- the fork's history is a chain of release snapshots and the port's 23 commits sit on
  `xnu-12377.121.6`, one kernel generation past our `xnu-8796.141.3` tag. (GitHub's "merge base
  `xnu-8796.101.5`, 33 ahead / 2 behind" counts the 10 snapshots in between.);
- it uses a **4 KiB** granule and an **IOKit** GIC driver;
- we keep **16 KiB** pages for tvOS and start with the pexpert GICv2 path.

The older `xnu-on-pi5` branch (RPI4, with `pexpert/arm/pe_gicv2.c`) is on the same snapshots. See
[ADR 0009](decisions/0009-bcm2712-backport.md). Do not cherry-pick either wholesale.

### BCM2837 guards to evaluate

| Guard | Pi 5 need |
|---|---|
| `startup.c`: skip trust-cache init | likely yes (no trust cache) |
| `IOStartIOKit.cpp`: no RTC wait | likely yes (no RTC) |
| `start.s`: timer routing before MMU | adapt to BCM2712/GIC |
| `pe_serial.c`: mini UART | no — Pi 5 has a PL011 |

## Step 4 — pack a payload

The loader expects a `payload.bin`:

```text
header (128 B: magic, version, totals, entry, virt/phys base, mem size,
        ADT/cmdline offsets, nsegs, CRC32)
segment table (nsegs × 40 B)
ADT (aligned 16)
command line (aligned 16, NUL-terminated)
segment data (aligned 16)
```

`tools/payload` is implemented and tested, and packs the built kernel as it is:

```sh
scripts/mkpayload.sh path/to/kernel.release.bcm2837
# or:
python -m tools.payload pack --kernel ... --out build/payload.bin
python -m tools.payload info build/payload.bin
```

The packer takes `virt_base` from the kernel's own Mach-O header and the entry from
`LC_UNIXTHREAD`. The loader validates the magic/CRC, prints the payload, copies the segments to
`phys_base + 16 KiB` (`0x03004000` with the default `--phys-base 0x03000000`), patches the ADT,
builds `boot_args` behind it and jumps. Checked under QEMU with a stub that applies XNU's own
mapping rule, not yet with XNU.

## Step 5 — boot

- QEMU `virt` first (`BOARD=qemu-virt-dtb`).
- Pi 5 via TFTP (`docs/network-boot.md`); on the bench, the `hil_tools/` loop.
- Boot args: `debug=0xc serial=1 cpus=1 keepsyms=1 -noprogress`.
- Success: XNU banner, platform expert, `bsd_init`, then a root or a panic with a useful log.

## CI on a macOS runner (plan)

1. Add a workflow that fetches `xnu-8796.141.3`, applies `patches/`, and runs
   `scripts/build-xnu.sh`.
2. Run it manually (`workflow_dispatch`) or on a tag.
3. Upload the kernel as an artifact.

The workflow is intentionally not committed yet: `.github/workflows/xnu.yml` only validates that
the patch series applies on Linux, and a failing workflow is worse than no workflow.

## Build-time tips

- Cache `BUILD/obj` between CI runs; an incremental build takes about 7 s.
- Build only the kernel, not the whole SDK.
- Keep host-tool changes out of the XNU rebuild path.
- Always pass an SDK (`SDKROOT=macosx` or the overlay): without one, `xcrun` on the bench Mac
  names a CommandLineTools SDK that is not installed.

## Known unknowns

- Whether `DEVELOPMENT` or `DEBUG` builds with the same patch series.
- Whether the first patch series needs the `iokitcpp`/`libkerncpp` pieces exactly as the phone
  ports use them.
- Whether XNU's `arm_vm_init` accepts the Pi 5 memory map without a high-memory patch.
