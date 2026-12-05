# HIL journal — DarwinTV on a real Raspberry Pi 5

Running log of the hardware-in-the-loop bring-up. Newest experiment last.
Every entry is: commit → symptom (UART) → diagnosis → result. Facts promoted to
`docs/facts.md` are marked **A** and cite their serial log.

**Latest milestone reached:** none yet on hardware (Phase 0 in progress:
bench harness operational, BOOT_ORDER change pending).

**Bench:** see `docs/hardware/test-rig.md`; tools in `hil_tools/` (`README.md`).

## State of the DUT

| Item | Value | Since |
|---|---|---|
| EEPROM bootloader | `086b83e3`, 2026/05/26 16:01:25, `BUILD_TIMESTAMP=1779807685` | factory/previous owner |
| EEPROM config | `BOOT_UART=1`, `POWER_OFF_ON_HALT=0`, `BOOT_ORDER=0xf461` | target: `0xf12` |
| SD card | **removed** by Anthony on 2026-12-05 to protect the NasPi OS | 2026-12-05 |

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

## Dead ends (do not retry)

| Idea | Why not |
|---|---|
| Boot the Pi 5 with `BOOT_ORDER=0xf461` and no SD card | That order never tries the network; it loops SD → USB-MSD → restart. |
| Apply `BOOT_ORDER` without an OS on the Pi 5 | `rpi-eeprom-config` needs a running Linux; `rpiboot`/OTG need cables that are not connected. |
| `rpi-eeprom-config -a boot.conf` with no image argument | It flashes the *latest* EEPROM image of the installed package: a firmware update if that package is newer than `086b83e3`. Pass the image of the installed release, or check first. |
| Put `pieeprom.bin`, `recovery.bin`, `boot.conf` on the TFTP root | The bootloader would rewrite its EEPROM from them. Pi 5 firmware and armstub live in the EEPROM; the TFTP tree needs only `config.txt`, the loader and the DTB. |
| `make fetch-dtb` | Upstream blob pin is stale on 2026-12-05 (`8a2e69fd…` ≠ `30c8179…`). Take the DTB from the Pi 5 SD card (`hil-deploy --fetch-firmware`). |

## Open questions raised on the bench

- Q: exact entry state of a `kernel=` image on this Pi 5 (EL2, `x0` = DTB)? →
  M1a prints `dtb:` and `cntfrq`; the loader's own EL check covers EL3 too.
- Q: which files does the Pi 5 bootloader fetch over TFTP, and does it fall
  back from the `<serial>/` prefix to the root? → dnsmasq log of the first
  network boot (upstream Q7/Q8/Q30).
