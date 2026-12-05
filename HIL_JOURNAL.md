# HIL journal — DarwinTV on a real Raspberry Pi 5

Running log of the hardware-in-the-loop bring-up. Newest experiment last.
Every entry is: commit → symptom (UART) → diagnosis → result. Facts promoted to
`docs/facts.md` are marked **A** and cite their serial log.

**Latest milestone reached:** none yet on hardware. Off the board, the loader's
XNU handoff is done and checked under QEMU (commit `71ec6ec`, corrected in
`b92eaaa`), the Pi 5 network-boot set with a test stub is built, and
`xnu-8796.141.3` builds on the host without the KDK (`e00e46f`). The bench is
waiting for the NasPi card to be put back before the `BOOT_ORDER` change.

**Bench:** see `docs/hardware/test-rig.md`; tools in `hil_tools/` (`README.md`).

## State of the DUT

| Item | Value | Since |
|---|---|---|
| EEPROM bootloader | `086b83e3`, 2026/05/26 16:01:25, `BUILD_TIMESTAMP=1779807685` | factory/previous owner |
| EEPROM config | `BOOT_UART=1`, `POWER_OFF_ON_HALT=0`, `BOOT_ORDER=0xf461` | target: `0xf12` |
| SD card | **removed** by Anthony on 2026-12-05 to protect the NasPi OS | 2026-12-05 |
| Power | off since 16:32:01, by the plug; no power action until the card is back | 2026-12-05 |

## Experiments

### 2026-12-05 — Phase 0: harness bring-up (upstream `625d968`, branch `hil/pi5-bringup`)

**PiKVM identity.** `~/.ssh/known_hosts` (Anthony's global file) holds three
keys for `192.168.1.152` (lines 177–179) that no longer match the host. Not
touched. Identity established independently: ARP MAC `dc:a6:32:73:81:d3` (the
documented eth0 MAC `…:d2` + 1, same Pi 4), PiKVM API `/api/info` answering
`pikvm`, `kvmd 4.213-1`, kernel `6.12.105-1-rpi`. Host key pinned
(`SHA256:/1Dl2SnNgNBHfZfi+ciCXkeFsCTH9fSq2Eq2cQBP5Jw`) in the bench-private
`~/.ssh/darwintv_hil_known_hosts`; the tools use `-F none` so the global SSH
config is never consulted.

**PiKVM provisioning** (`hil setup`): `eth0` static `192.168.77.1/24`
(`ConfigureWithoutCarrier=yes`, no gateway, no DNS), `darwintv-netboot.service`
(dnsmasq 2.93: DHCP `192.168.77.10–50` + TFTP `/srv/tftp`, `port=0`, bound to
`eth0` only), TFTP root on the read-only root filesystem. Result: **PASS**, and
**PASS again after a full PiKVM reboot** (key, address, service and `ro` root
all survived). The original `eth0.network` is kept as
`eth0.network.darwintv.orig`; it differed slightly from the notes
(`DNSSEC=no`, `ClientIdentifier=mac`, `RouteMetric=10` under `[DHCP]`).

**Host reference.** `./scripts/bootstrap.sh`, `make check`, `make loader` for
`pi5` / `qemu-raspi4b` / `qemu-virt`, `make qemu` (raspi4b banner): all pass on
the Mac. No `aarch64-linux-gnu-gcc` on macOS: `hil_tools/cross/bin/` wraps the
Android NDK clang 19 + lld 19 (`--target=aarch64-none-elf`). lld rejects the
GNU-only `--no-warn-rwx-segments` of the upstream Makefile and clang refuses a
link-only `--ld-path` under `-Werror -c`: both are handled in the wrapper, the
Makefile is unchanged. `make fetch-dtb` fails: the upstream blob pin
(`30c8179…`) no longer matches `raspberrypi/firmware` master (`8a2e69fd…`).

**E1 — 16:24, "SD boot reference"** (expecting `NasPi login:` at +27 s).
`hil run --timeout 80`: capture ready, cycle (3 s off), power-on 16:24:22.
UART: `RPi: BOOTSYS` at boot +3.14 s, `RPi: BOOTLOADER` at +6.27 s, then
`Boot mode: SD (01) order f4` → `Failed to open device: 'sdcard' (cmd 371a0010
status 1fff0001)` → `Boot mode: USB-MSD (04) order f` → `USB MSD stopped.
Timeout: 25 seconds` → `RESTART`, looping. HDMI: bootloader diagnostic screen.
Diagnosis: first read as "card detected (`SD_OC: 0`) but silent". **Wrong.**
Anthony: the NasPi SD card had been removed between the bench notes and this
run. The diagnostic screen says it plainly: `SD: card not detected`.

**E2 — 16:29, same cycle after 74 s off** (the board had been off ≥ 15 min
before E1 as well). Identical failure, same timings (+3.19 s, +6.32 s).
Result: the "too short power cut" hypothesis is dead; no hardware fault.
Useful by-products, now facts A: the full boot log with no boot medium
(`logs/uart_20261205-162854.log`, `logs/screen_20261205-162854.jpg`).

**Tool bugs found by E1/E2, fixed in `hil_tools/`:**
log lines written without newline; remote `READY` taken for an ssh diagnostic;
relative log paths from `hil run`; `hil-uart` killed with SIGTERM left its
remote `pyserial` process holding the port (now: 0.5 s abort polling + a 2 s
heartbeat on the remote side, so a closed session is noticed even with a silent
UART); `hil setup --reboot` gave up on the first slow SSH after boot.

### 2026-12-05, 16:35–19:05 — host work while the DUT is off

The Pi 5 was powered off at 16:32:01 and stays off until Anthony says the
NasPi card is back in place. Nothing below touched the plug.

**E3 — QEMU, "loader → handoff → stub".** Command (the NDK wrappers are
needed on a Mac for the loader build inside it):

    CROSS_COMPILE="$PWD/hil_tools/cross/bin/aarch64-linux-gnu-" \
    make qemu BOARD=qemu-virt-dtb \
        QEMU_EXTRA="-initrd build/test-payload-qemu-virt-dtb.bin"

The `virt` machine boots a raw image the way the Pi firmware does (image at
a fixed address, device tree in `x0`). Loader: `fdt: model linux,dummy-virt`,
`fdt: memory 0x40000000+0x80000000`, `kernel: 0x4020000`, `entry:
0x40204000`, `mem: 0x7fe00000`, `ram end: 0xc0000000`, `adt: 0x40208000`,
`args: 0x4020c000`. Stub: `el: 1`, `x0: 0x4020c000`, `x1`–`x3: 0`,
`sctlr: 0x30d00800`, `dramBase 0x4020000`, `dramSize 0x7fe00000`,
`timebase 0x3b9aca0` (62.5 MHz, the QEMU counter). Result: **PASS**. This
is a toolchain and logic check, not a hardware fact.

**E4 — QEMU, same chain, loader of `71ec6ec` against a stub that checks
XNU's own rule.** Read from `osfmk/arm64/start.s` (xnu-8796.141.3), not
guessed: XNU moves `virtBase` and `physBase` to the address its Mach-O
header really is at, then maps its image with `VA = virtBase + (PA -
physBase)` using whole L2 blocks (32 MiB at 16 KiB pages), the block index
taken from the virtual address and the physical side masked to the block.
Two consequences the first stub could not see, because it runs wherever it
is put:

- `boot_args.virtBase` has to name the page below the image. The loader
  gave the header's address: the stub, now checking `virtBase + (entryPA -
  physBase)` against its link address, says `xnu layout: WRONG by 0x4000`
  on the loader of `71ec6ec`.
- The kernel cannot be loaded at `0x02000000`. XNU's link base
  (`0xfffffff007000000`) is 16 MiB into a 32 MiB block, so the physical
  base must be as well: `0x03000000`. xnu-on-pi gets away with
  `0x02000000` only because it runs 4 KiB pages (2 MiB blocks).

After the fix (stub linked at XNU's `ARM64_LINK_ADDR`, base `0x43000000`
under QEMU): `virtBase: 0xfffffff007000000`, `physBase: 0x43000000`,
`mapped` = `linked` = `0xfffffff007004000`, **`xnu layout: ok`**. The
loader now refuses a base that does not sit in its block like the link
address, and the packer takes `virt_base` from the kernel's own header.
Result: **PASS** (logic), still to be confirmed with a real kernel.

**E5 — host, "xnu-8796.141.3 + `patches/` → kernel", with Xcode and no
KDK.** Command:

    scripts/build-xnu.sh -j10

Result: `third_party/xnu/BUILD/obj/RELEASE_ARM64_BCM2837/mach.release.bcm2837`,
9,605,976 bytes, **0 undefined symbol**, 5813 defined, `LC_BUILD_VERSION`
platform iOS, sdk 27.2, ld 27106.1. Header at `0xfffffff007004000` (the link
address `start.s` expects), entry `0xfffffff00715d488`. 91.8 s for the full
build on an M4, with Xcode 27.2 (clang 21.0.0). Packed for a later QEMU run:
`build/xnu-probe/payload.bin`, 9,608,808 bytes, 10 segments, `phys_base
0x03000000`, command line `debug=0xc serial=1 cpus=1 keepsyms=1 -noprogress`.
Result: **BUILT**. It is Apple's `BCM2837` configuration, the Pi 3's SoC: a
toolchain proof, not a Pi 5 kernel, and nothing has booted it.

**Findings of the afternoon:**

- `make qemu BOARD=qemu-virt-dtb` ran the `raspi4b` machine: the runner
  takes its board as an argument and the Makefile did not pass it. The
  command above is what works since `45f0eb2`; the loader commit `71ec6ec`
  describes an older form of it.
- The bench unit is a **4 GB** Pi 5 rev 1.1 (`c04171`; `total-size:
  32Gbit`). The 8 GB / `d04171` recorded upstream is another unit.
- `xnu-on-pi` is 23 commits on top of `xnu-12377.121.6`. "33 ahead of our
  pin" counts the 10 release snapshots in between. Corrected in
  `docs/facts.md`, noted under ADR 0009.
- `make fetch-dtb` was broken by a stale blob pin. It now fetches from a
  pinned `raspberrypi/firmware` commit (`f0657da`). The firmware DTB has a
  640 MiB `memory@0` placeholder and no `/chosen`: only the running
  firmware can answer Q4.
- The pre-commit `check-yaml` hook rejected `mkdocs.yml` on an upstream
  line (mkdocs-material's `!!python/name:` tag). It now checks syntax only;
  a broken YAML file is still rejected (`7955598`).
- `xcrun`, without `SDKROOT`, names a CommandLineTools SDK that is not
  installed on this Mac. Every XNU build command passes `SDKROOT=macosx`.
- **The KDK is not needed to build the kernel.** `availability.pl` is
  published (apple-oss-distributions/AvailabilityVersions),
  `libfirehose_kernel.a` compiles from the published libdispatch against the
  tree's exported headers, `libcc_kext.a` is Xcode's own
  `libclang_rt.cc_kext.a`, and the private headers of `Kernel.framework` can
  be an empty directory (`scripts/xnu/deps.sh`).
- Xcode 27 does not ship `ctfconvert` or `ctfmerge`: the kernel is built
  with `DO_CTFMERGE=0` and carries no CTF.
- XNU's default target `all` needs `env python` and `kextsymboltool`. Only
  `build` works here: the kernel links, the kext symbol sets are not made.
- `PLATFORM=MacOSX` breaks the `BCM2837` configuration. The board
  configurations compile for the embedded platform only, and the kernel is
  then named `mach.<config>.<machine>`; the script adds `kernel.*` as a link.
- clang 21 targets `apple-m1` for `-arch arm64 -mkernel` when no `-mcpu` is
  given, and `MACHINE_FLAGS_ARM64_BCM2837` gives none. A BCM2712
  configuration has to say `-mcpu=cortex-a76` itself.
- 13 patches (`0001`–`0013`) are needed to compile and link the published
  tree. Two of them are behaviour, not build: `IORPC.kernelContent` is added
  for the `iig` of DriverKit 440 but `IOUserServer.cpp` does not set it
  (0006), and 35 exports of `config/Private.arm64.exports` are defined by
  nothing in the tree and are removed (0013). `docs/patches.md` has the list.
- The pre-commit whitespace hooks rewrote the 13 `.patch` files in place: a
  blank context line of a unified diff is one space long. Restored from git;
  `trailing-whitespace` and `end-of-file-fixer` now skip `patches/`.

**Commits on `hil/pi5-bringup` so far:** `cabec0e` harness, `e71bbcd`
loader reads the firmware device tree, `71ec6ec` loader hands off to XNU,
`7955598` and `a06e9ba` hook and nav, `a860586` ignore rule, `f0657da` DTB
pin, `45f0eb2` Pi 5 handoff stub and `make qemu`, `25cdd06` facts of the
bench, `2feadc1` status, `ca0118f` EEPROM gate (`hil eeprom`), `0e7583d`
which EEPROM configuration applies where, `b92eaaa` handoff fix (E4),
`b822dae` UART markers, `15edf87` journal and status, `08c8aad` base of the
`xnu-on-pi5` branch, `8f14db7` whitespace hooks out of `patches/`, `e00e46f`
XNU build without the KDK (E5).

**Ready for the board:** `build/netboot/darwintv/` = `kernel8.img` (loader,
20,252 bytes), `config.txt` (`arm_64bit=1`, `kernel_address=0x200000`,
`ramfsfile=payload.bin` at `0x08000000`), `bcm2712-rpi-5-b.dtb` (firmware
`d38af811`, blob `8a2e69fd`), `payload.bin` (the stub at `phys_base
0x03000000`, 6,316 bytes). The TFTP root of the PiKVM is `/srv/tftp` with
no prefix: only `BOOT_ORDER` is to change in the EEPROM, so nothing else
from `configs/pi5/eeprom-netboot.conf` applies (no `TFTP_IP`, no
`TFTP_PREFIX_STR`).

**Planned sequence for the `BOOT_ORDER` change** (the one EEPROM write):

1. Anthony confirms the card is in. Power on under capture, let NasPi boot
   to `login:`, never cut power while it runs.
2. Read only, `./hil_tools/hil eeprom check`: what `rpi-eeprom-update` says
   (up to date or not, current and latest build timestamps), the current
   configuration, whether an update is pending, whether `rpi-eeprom-ab` is
   there. It prints the one-line change planned.
3. The tool writes only if the bootloader is **up to date** with the build
   timestamp measured on the UART (`1779807685`, `086b83e3`). A newer
   release in the package would be a firmware update, which is not
   authorized: it refuses, and the question goes to Anthony.
4. Take the card's own DTB (`hil-deploy --fetch-firmware`), compare it with
   the firmware one, push the set with `hil-deploy`.
5. `./hil_tools/hil eeprom apply --yes`: `BOOT_ORDER=0xf12` is the only line
   that changes. On a Pi 5 the configuration lives inside the EEPROM image,
   so this reflashes the image: at once if `rpi-eeprom-ab` is installed,
   else from `recovery.bin` at the next reboot. Never cut the power during
   it.
6. UART capture running, `sudo reboot` (needed in the `recovery.bin` case).
   The board stays powered whatever happens on the screen. It reboots,
   tries the network first: DHCP and TFTP from the PiKVM, loader banner,
   stub output.
7. The stub does not touch the card. Power off from the plug, then tell
   Anthony the board is off and the card can come out.

## Dead ends (do not retry)

| Idea | Why not |
|---|---|
| Boot the Pi 5 with `BOOT_ORDER=0xf461` and no SD card | That order never tries the network; it loops SD → USB-MSD → restart. |
| Apply `BOOT_ORDER` without an OS on the Pi 5 | `rpi-eeprom-config` needs a running Linux; `rpiboot`/OTG need cables that are not connected. |
| `rpi-eeprom-config -a boot.conf` with no image argument | It flashes the *latest* EEPROM image of the installed package: a firmware update if that package is newer than `086b83e3`. Pass the image of the installed release, or check first. |
| Put `pieeprom.bin`, `recovery.bin`, `boot.conf` on the TFTP root | The bootloader would rewrite its EEPROM from them. Pi 5 firmware and armstub live in the EEPROM; the TFTP tree needs only `config.txt`, the loader and the DTB. |
| `make fetch-dtb` | Was broken: upstream blob pin stale on 2026-12-05 (`8a2e69fd…` ≠ `30c8179…`). Fixed in `f0657da` (pinned commit); compare the firmware DTB with the card's own when the card is back. |
| Commit `mkdocs.yml` with the stock `check-yaml` hook | The hook cannot build mkdocs-material's `!!python/name:` tag (line 39, upstream). Hook set to syntax-only in `7955598`. |
| `make qemu BOARD=<board>` before `45f0eb2` | The `BOARD` value was dropped: every board ran the `raspi4b` machine. |
| Read `SD_OC: 0` as "card present" | Printed with the slot empty (E1, E2). The HDMI diagnostic's `SD: card not detected` is the reliable line. |
| `scripts/build-xnu.sh XNU_TARGET=all` | XNU's default target needs `env python` and `kextsymboltool`, which Xcode 27 does not ship. `build` links the kernel and nothing else. |
| `PLATFORM=MacOSX` for a board configuration | `config/MASTER.arm64.bcm2837` compiles only for the embedded platform. The script passes `PLATFORM=iPhoneOS`. |
| Commit a `.patch` through the stock whitespace hooks | `trailing-whitespace` and `end-of-file-fixer` rewrite the blank context lines (one space) of every diff in the series. Skipped for `patches/` since `8f14db7`. |
| Look for `ctfconvert` with `xcrun -f` | Not in Xcode 27. Build with `DO_CTFMERGE=0`; the kernel has no CTF. |

## Open questions raised on the bench

- Q: exact entry state of a `kernel=` image on this Pi 5 (EL2, `x0` = DTB)? →
  M1a prints `dtb:` and `cntfrq`; the loader's own EL check covers EL3 too.
- Q: which files does the Pi 5 bootloader fetch over TFTP, and does it fall
  back from the `<serial>/` prefix to the root? → dnsmasq log of the first
  network boot (upstream Q7/Q8/Q30).
- Q: does the firmware write `linux,initrd-start` as two cells after
  loading `ramfsfile`? → the loader's `payload:` line: address of the
  `ramfsaddr` means it read `/chosen`; if the stub still runs, the fixed
  address is right too.
- Q: is the card's own `bcm2712-rpi-5-b.dtb` (kernel 6.18.60) different
  from the firmware one served for the first test (6.18.66)? →
  `hil-deploy --fetch-firmware`, then `cmp`.
