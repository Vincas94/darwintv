# Canonical facts

This is the single place to check a hardware or platform claim. Every row has a source and a
confidence level (`A`/`B`/`C`, defined in `STATUS.md`). If you learn a new fact, add it here and
mark the confidence; do not leave it only in a chat or a code comment.

## Raspberry Pi 5 / BCM2712

| Fact | Value | Source | Confidence |
|---|---|---|---|
| SoC | Broadcom BCM2712 | BCM2712 DTS `compatible = "brcm,bcm2712"` | A |
| Board revision | `d04171` = Raspberry Pi 5 rev 1.1, 8 GB, Sony UK. This is the unit recorded first, not the bench unit below | Raspberry Pi revision-codes documentation | A (user-provided code + official table) |
| CPU | 4× Cortex-A76, ARMv8.2-A, 2.4 GHz | BCM2712 DTS `cpu@0..3`, `arm,cortex-a76`; Raspberry Pi docs | A |
| 16K translation granule | supported by A76; Pi 5 Linux uses `kernel_2712.img` with 16K pages | Raspberry Pi `config.txt` docs (Pi 5 defaults to `kernel_2712.img`, 16K page-size); ARM A76 TRM | A (CPU/firmware), B (XNU use) |
| Interrupt controller | ARM GIC-400 (GICv2): GICD `0x10_7fff9000`, GICC `0x10_7fffa000` | BCM2712 DTS `interrupt-controller@7fff9000`, `compatible = "arm,gic-400"` | A (DTS), C (silicon revision) |
| Debug UART | UART10, PL011, `0x10_7d001000`, IRQ SPI 121 | BCM2712 DTS `uart0: serial@7d001000`; `uart10` alias in the Pi 5 board DTS; Linux earlycon `0x107d001000` | A |
| UART reference clock | 9.216 MHz | BCM2712 DTS `clk_uart { clock-frequency = <9216000>; }` | A (DTS), B (actual firmware clock) |
| UART maximum baud | 576000 (9.216 MHz / 16, PL011 16× oversampling) | PL011 TRM formula + DTS clock | B (needs a hardware loopback check) |
| UART default | 115200 8N1, no RTS/CTS on the 3-pin debug connector | Raspberry Pi UART docs; debug connector spec | A |
| microSD controller | SDHCI `sdio1`: `host` `0x10_00fff000` (0x260), `cfg` `0x10_00fff400` (0x200), GIC SPI 273, active-high level (INTID 305); clock `clk_emmc2`, fixed 200 MHz; no `resets` property; enabled, alias `mmc0` | Firmware DTB `d38af811` blob `8a2e69fd`, decompiled: `mmc@fff000`, `clk-emmc2`; `bcm2712.dtsi:36-41` and `:209-219` at `c9052a63`; Pi 5 board DTS comment "SDIO1 is used to drive the SD card" (`bcm2712-rpi-5-b.dts:341-355`) | A |
| Wi-Fi | `sdio2`, `0x10_01100000`, IRQ SPI 274 | BCM2712 DTS + Pi 5 board DTS (`sdio2` drives WLAN) | A |
| Bluetooth | `uarta`, `0x10_7d50c000`, IRQ SPI 276 | BCM2712 DTS `serial@7d50c000`; Pi 5 board DTS `uarta` = BT | A |
| RP1 | PCI device `1de4:0001` on `pcie2`; its peripherals are at RP1 `0xc0_40000000`, 0x410000 bytes, which is PCIe address `0x0`, CPU `0x1f_00000000` once the window is programmed; driver `drivers/mfd/rp1.c`, built in | DTB:1122-1131; `bcm2712-rpi-5-b.dts:164-191`; `R/drivers/mfd/rp1.c:365-367`; `bcm2712_defconfig:872` | A |
| HDMI | HDMI0/1 `hdmi` register block, first of nine ranges: `0x10_7c701400` / `0x10_7c706400` | BCM2712 DTS `hdmi@7ef00700` / `hdmi@7ef05700` | A |
| Firmware mailbox | `0x10_7c013880` | BCM2712 DTS `mailbox@7c013880` | A |
| microSD driver | `drivers/mmc/host/sdhci-brcmstb.c` binds `brcm,bcm2712-sdhci` (match at :510) with `match_priv_2712` (:479-484); `sdhci-of-dwcmshc.c` binds only RP1's two disabled controllers | `R/drivers/mmc/host/sdhci-brcmstb.c:479-510`; `R/drivers/mmc/host/sdhci-of-dwcmshc.c:1365-1366` | A |
| microSD `cfg` writes | `SDIO_CFG_CQ_CAPABILITY` (0x4c) = `(3 << 12)` plus 200 at init; `SDIO_CFG_MAX_50MHZ_MODE` (0x1ac) bit 0 cleared and bit 31 set at init when SDR50, SDR104 or an eMMC HS mode is wanted; `SDIO_CFG_SD_PIN_SEL` (0x44) at every `set_clock`; `SDIO_CFG_CTRL` (0x00) bit 31 set when the slot is polled | `R/drivers/mmc/host/sdhci-brcmstb.c:261-297`, `:156-190` | A |
| microSD card detect | `cd-gpios = <&gio_aon 5 GPIO_ACTIVE_LOW>`, pin "SD_CDET_N"; the board DTS deletes `interrupt-controller` from `gio_aon`; Linux then polls the line and rescans every second | DTB:352, 612-628; `bcm2712-rpi-5-b.dts:507-513`, `:632`; `R/drivers/mmc/core/slot-gpio.c:105-138`; `R/drivers/mmc/core/core.c:2348-2349` | A (tree and code), B (that `gpiod_to_irq` fails on this block) |
| microSD power and IO voltage | vcc-sd on AON GPIO 4, active high, 3.3 V; vdd-sd-io on AON GPIO 3: high is 1.8 V, low is 3.3 V, settling 5000 us; both `regulator-boot-on` | DTB:2713-2735; `bcm2712-rpi-5-b.dts:41-62` | A |
| Always-on GPIO block | `gio_aon`: `0x10_7d517c00`, 0x40, `brcm,brcmstb-gpio`, `brcm,gpio-bank-widths = <17 6>`, `brcm,gpio-direct`; per bank of 0x20 bytes: output-disable +0x00, data +0x04, direction +0x08 | DTB:612-628; `R/drivers/gpio/gpio-brcmstb.c:16-37` | A |
| PCIe 2 root complex | `pcie2`: `0x10_00120000` (0x9310), `brcm,bcm2712-pcie`, domain 2, 4 lanes, generation 2; SPI 233 and 234, active-high level; INTA to INTD on SPI 229 to 232; resets `rescal` and `bridge` (line 44); `msi-parent = <&mip0>`; no `clocks`, no power switch; enabled | DTB:1096-1120; `bcm2712.dtsi:591-630`; `bcm2712-rpi-5-b.dts:131-135` | A |
| PCIe 2 address windows | outbound: PCIe `0x0` to CPU `0x1f_00000000` for 0xffff_fffc bytes, PCIe `0x4_00000000` to CPU `0x1c_00000000` for 12 GiB; inbound: PCIe `0x0` to CPU `0x1f_00000000` for 4 MiB, PCIe `0x10_00000000` to CPU `0x0` for 64 GiB, PCIe `0xff_fffff000` to CPU `0x10_00130000` for 4 KiB | DTB:1115-1116; `bcm2712.dtsi:615-627` | A |
| PCIe reset controllers | RESCAL: `0x10_00119500` (0x10), `brcm,bcm7216-pcie-sata-rescal`, START +0x00 bit 0, STATUS +0x08 bit 0; SW_INIT: `0x10_01504318` (0x30), `brcm,brcmstb-reset`, banks of 0x18 bytes, line 44 is bank 1 bit 12 | DTB:328-333, 357-362; `R/drivers/reset/reset-brcmstb-rescal.c:11-15`; `R/drivers/reset/reset-brcmstb.c:22-32` | A |
| PCIe host driver | `drivers/pci/controller/pcie-brcmstb.c` binds `brcm,bcm2712-pcie` (:2316); the link is released from `brcm_pcie_add_bus` once a child bus exists (:1893-1930); "An access to our HW w/o link-up will cause a CPU Abort" (:919) | `R/drivers/pci/controller/pcie-brcmstb.c:919`, `:1772-1868`, `:1893-1930` | A |
| MSI-X controller | `mip0`: `0x10_00130000` (0xc0), `brcm,bcm2712-mip`; `msi-ranges = <&gicv2 GIC_SPI 128 IRQ_TYPE_EDGE_RISING 64>`; `brcm,msi-offset = <0>`; message address `0xff_fffff000`; at init all lines unmasked for the host, masked for the VPU, edge-triggered | DTB:2419-2426; `R/drivers/irqchip/irq-bcm2712-mip.c:17-28`, `:174-185` | A |
| RP1 interrupts | 61 lines (`RP1_INT_END`); each is enabled and acknowledged at BAR1 + `0x108000`; they are MSI-X vectors of the RP1 function, so RP1 interrupt n is GIC SPI 128 + n, edge-triggered | `R/include/dt-bindings/mfd/rp1.h:106-167`; `R/drivers/mfd/rp1.c:52-65`, `:166-215`; `R/drivers/irqchip/irq-bcm2712-mip.c:54-132` | A (count and registers), B (the SPI number: it rests on the allocation order) |
| RP1 peripherals enabled | GPIO `0xd0000`, `0xe0000`, `0xf0000` (0xc000 each; interrupts 0, 1, 2); Ethernet `0x100000` (0x4000; interrupt 6; PHY at address 1 reset by RP1 GPIO 32); USB0 `0x200000`, USB1 `0x300000` (0x100000 each; interrupts 31, 36); mailbox `0x8000` (58); clocks `0x18000`; PIO `0x178000` (50, 51); DMA `0x188000` (40); ADC `0xc8000` | DTB:1133-1150, 1611-1633, 2193-2218, 2248-2335 | A |
| RP1 UARTs, SPI, I2C, PWM, I2S, SDHCI | present in the device tree and disabled: UART0 to UART5, SPI0 to SPI8, I2C0 to I2C6, two PWM, three I2S, two SDHCI at `0x180000` and `0x184000` | DTB:1152-1609, 2259-2286 | A |
| RP1 firmware | `raspberrypi,rp1-firmware` is a mailbox client (channel 0) of a firmware that already runs on RP1; the Linux tree has no loader for it, and the RP1 driver only checks that it has run (BAR1 longer than 0x10000, chip id `0x20001927`) | DTB:2810-2815; `R/drivers/firmware/rp1-fw.c:19-48`; `R/drivers/mfd/rp1.c:274-278`, `:309-317` | A |
| RAM map | placeholder in the Linux DTS; firmware fills `/memory` | Pi 5 board DTS `memory@0` comment; firmware behavior | C (actual ranges) |
| Firmware load address | `0x200000` for 64-bit kernels; `kernel_address` can override | Raspberry Pi `config.txt` docs | A (docs), C (Pi 5 firmware revision) |
| Entry state | EL2 via TF-A BL31, `x0` = firmware DTB. Whether the kernel then runs Secure or Non-secure is not known: it decides which view of the GIC-400 the driver of patch 0021 programs | Raspberry Pi boot docs; TF-A RPi5 port | B (needs a serial dump), C (the security state, Q33) |
| Timer interrupt | GIC **INTID 27** (DT PPI 11), level-low; virtual timer | BCM2712 DTS `timer` node (`GIC_PPI 11`); GIC PPI mapping. Under QEMU the kernel takes it as INTID 27 (patch 0021) | A (mapping), B (virtual timer use on the Pi 5) |
| Timer frequency | `CNTFRQ_EL0`; the DTS gives a 54 MHz `clk_osc` but no timer frequency | BCM2712 DTS clocks; loader must read `CNTFRQ_EL0` | C |
| Cache line size | Cortex-A76: 64-byte lines, which the kernel hard-codes for `BCM2712` (`MMU_CLINE 6`, `MMU_I_CLINE 6`, patch 0015). QEMU's `cortex-a76` answers `CTR_EL0 = 0x8444c004`. The bench unit's own register is not read yet | ARM Cortex-A76 TRM; loader line `ctr:` under QEMU 11.1.0 | A (CPU), C (the Pi 5's `CTR_EL0`, Q32) |
| Network boot | implemented in the EEPROM second-stage bootloader; `BOOT_ORDER` mode `0x2` | Raspberry Pi EEPROM/network-boot docs | A (docs), C (exact TFTP file flow) |

In the rows that cite `R/`, it is a path of `raspberrypi/linux` at commit `c9052a63` (`rpi-6.18.y`), the commit that built the firmware's device tree; `DTB:n` is line n of that tree decompiled. The study behind them is [the research note of 2026-12-06](research/2026-12-06-pi5-storage-pcie-rp1.md).

## The bench unit (measured 2026-12-05 and 2026-12-06)

Anthony's Pi 5 on the HIL bench, as its own bootloader reports it. The captures are not in git
(`logs/`); the lines are quoted in `HIL_JOURNAL.md` (experiments E1 and E2, and the entry of
2026-12-05 23:20 to 2026-12-06 06:45: the EEPROM change, the network boot, the first XNU boot).

| Fact | Value | Source | Confidence |
|---|---|---|---|
| Board | Raspberry Pi 5 rev 1.1, 4 GB, Sony UK: `boardrev c04171`, `Initialising SDRAM rank 2 total-size: 32Gbit`, `DDR 4267 Mbps dual-rank:1` | bootloader UART (`logs/uart_20261205-162854.log`); the revision-code table gives `c04171` = Pi 5, 1.1, 4 GB | A |
| Serial | `89e778fd` (the bootloader's `serial` field) | same capture | A |
| EEPROM bootloader | `086b83e3`, 2026/05/26 16:01:25, `BUILD_TIMESTAMP=1779807685`, `MFG_VER: 1`, `EEPROM ID 0xef4015` | same capture | A |
| EEPROM config | `BOOT_UART=1`, `POWER_OFF_ON_HALT=0`, `BOOT_ORDER=0xf461`; the bootloader itself prints `POWER_OFF_ON_HALT: 0 WAIT_FOR_POWER_BUTTON 0` | `BOOT_ORDER` from the owner, read before this session; the UART line for `POWER_OFF_ON_HALT` | B until `rpi-eeprom-config` is captured |
| Boot order as observed | no SD card, no USB disk: `Boot mode: SD (01) order f4` → `USB-MSD (04) order f` → `RESTART (0f) order 0`, `Restart N max -1`. One loop takes 26 s, of which `USB MSD stopped. Timeout: 25 seconds` | same capture | A |
| Card detect | `SD_OC: 0` is printed with the slot empty. The HDMI diagnostic says `SD: card not detected`: that is the line to trust | same capture, `logs/screen_20261205-162854.jpg`, card removed by the owner | A |
| Cold-boot timing | from power on by the smart plug: `RPi: BOOTSYS` at +3.1 s and `RPi: BOOTLOADER` at +6.3 s (two runs: 3.14/6.27 s and 3.19/6.32 s) | `HIL_JOURNAL.md` E1 and E2 | A |
| UART at 115200 | the bootloader log is decoded cleanly at 115200 8N1 through the PiKVM's FT232R on the 3-pin debug connector | same captures | A (115200 only; Q1 stays open for the faster rates) |
| HDMI sinks | `DISP0: HPD=0 EDID=none #0 DISP1: HDMI HPD=1 EDID=ok #2`: the HDMI capture is on the connector the firmware calls DISP1 | HDMI diagnostic snapshot, `HIL_JOURNAL.md` E2 | A |
| Firmware base DTB | `raspberrypi/firmware` `d38af811`: `memory@0` has `reg = <0 0 0 0x28000000>`, a 640 MiB placeholder; `uart10: serial@7d001000` with `interrupts = <0 0x79 4>`; `timer` PPI 13/14/11/10; `gicv2: interrupt-controller@7fff9000` (`arm,gic-400`; `0x7fff9000+0x1000`, `0x7fffa000+0x2000`, `0x7fffc000+0x2000`, `0x7fffe000+0x2000`); `/chosen` with `bootargs` and `stdout-path`; `/reserved-memory` with `atf@0` (0x80000, `no-map`), a 64 MiB `linux,cma` pool and two disabled `nvram` nodes; no `/memreserve/` entry | `make fetch-dtb`; `dtc -I dtb -O dts` of the blob `8a2e69fd`, 2026-12-06 | A |
| EEPROM config after the change (2026-12-05, 23:33) | `BOOT_ORDER=0xf12` in the upper slot, `0xf461` in the lower one; every boot prints `AB: P:B C:1` and `Boot mode: NETWORK (02) order f1` | written with the image of the installed release (`pieeprom-2026-05-26.bin`, `BUILD_TIMESTAMP 1779807685`), not a firmware update; `HIL_JOURNAL.md`, entry of 2026-12-05 23:20; `logs/uart_20261206-044604.log` | A |
| Release the NAS OS would flash | `rpi-eeprom-update` 28.36: `CURRENT 1779807685`, `LATEST 1793393754`: the installed package is newer than the bootloader, so `rpi-eeprom-update -a` would flash a release | read on the Pi 5 by SSH, 2026-12-05; the test of `hil_tools/hilkit/eeprom.py` keeps the output | A |
| Network boot | the bootloader is a PXE client: without the PXE vendor option in the DHCP offer it never sends `REQUEST` and prints `NETBOOT init failed`. With it: DHCP at +15.8 s, then `89e778fd/config.txt`, `config.txt`, `pieeprom.sig`, `bcm2712-rpi-5-b.dtb`, `kernel8.img` and `payload.bin` over TFTP; 10,269,552 bytes in 2.94 s | `HIL_JOURNAL.md`, entry of 2026-12-05 23:20; `logs/uart_20261206-044604.log` | A |
| Kernel load address without an armstub | the firmware prints `Kernel relocated to 0x80000`: `kernel_address=0x200000` is not applied, so the loader is linked at `0x80000` on the stock path | `logs/uart_20261205-235955.log` (00:00:12, `DarwinTV: wrong load address; update EEPROM`), 25 captures of the night | A |
| Timer frequency | `cntfrq: 0x337f980`: 54 MHz | loader line, `logs/uart_20261206-044604.log` | A |
| Cache line and ID registers | `ctr: 0x9444c004` (64-byte lines); `mmfr1: 0x0000000010212122` (`ID_AA64MMFR1_EL1`, PAN [23:20] = 1); `isar0: 0x0000100010211120` (`ID_AA64ISAR0_EL1`: RNDR [63:60] = 0, no architected random generator; LSE [23:20] = 2; CRC32 [19:16] = 1); `pfr0: 0x1100000010111112` (`ID_AA64PFR0_EL1`: EL3 and EL2 implemented) | same | A |
| Memory as the firmware describes it | `/memory`: `0x0+0x3f400000` and `0x40000000+0xc0000000`; reserved `0x0+0x80000` and `0x3fd23240+0x37` | loader `fdt:` lines, same capture | A |
| Memory the kernel is given | one window: `mem 0x3c400000`, `ram end 0x3f400000`; `vm_page_bootstrap: 60779 free pages`. The upper bank of 3 GiB at `0x40000000` is not handed over (Q37) | loader and kernel lines, same capture | A |
| GIC as the kernel finds it | `BCM2712: GICv2 distributor 0x107fff9000, CPU interface 0x107fffa000: up to 320 interrupts, 4 CPU interfaces, security extensions 1` | kernel line, same capture | A |
| FP/SIMD at the kernel's entry | `osfmk/arm64/start.s:763` writes `CPACR_EL1` with no `isb`; the kernel printed nothing in nine boots on this board. With the loader enabling FP/SIMD first (`CPACR_EL1 = 0x300000`, then `isb`) the same kernel boots | `HIL_JOURNAL.md`, entry of 2026-12-05 23:20; the trap itself was not captured | B |
| A boot with XNU over the network | `kernel8.img` loaded at boot +17.8 s, loader banner at +21.7 s, `Darwin Kernel Version 22.6.0` at +27.089 s, panic at +27.457 s | `logs/uart_20261206-044604.log` (04:46:46) | A |
| First userland process on the Pi 5 | first boot (04:46): `BSD root: md0`, `load_init_program`, then `dtv-init: process 1 is running, pid pid 1 exited -- exit reason namespace 2 subcode 0xa`, and `panic: initproc failed to start`. Cause: SIGBUS from the stack pointer's alignment (the rows "Stack alignment check" and "Initial stack of a process" under XNU interfaces), closed on 2026-12-06 09:41 by the entry point of `tools/init` | `logs/uart_20261206-044604.log`, `logs/uart_20261206-094031.log` | A |
| A shell on the Pi 5 (2026-12-06, 09:43) | from a 16 MiB FAT RAM disk over the network: `Darwin Kernel Version 22.6.0` at boot +40.055 s, `launchd: process 1, pid 1; 4 programs` at +40.317 s, fork (5 children), exec with `argv` and `envp`, a pipe, three threads, `launchd: 0 of 4 programs failed`, then `dtv# `. The kernel goes from its banner to process 1 in 0.26 s | `logs/uart_20261206-094209.log`; `HIL_JOURNAL.md`, entry of 09:20 | A |
| The same, bare (`dtv-init`) | `dtv-init: process 1 is running, pid 1` at boot +27.10 s, then one line every 2.003 s: `poll(2)` waits as on QEMU | `logs/uart_20261206-094031.log` | A |
| Payload over TFTP | 10,269,552 bytes in 2.96 s (3.47 MB/s), 27,014,000 bytes in 7.80 s (3.46 MB/s); the time in the loader grows with the payload: 5.4 s for 10 MB, 13.6 s for 27 MB, a CRC32 computed byte by byte with the caches off (`payload_crc()`, `bootloader/src/payload.c`): about 0.48 s per MB | the same two captures; the source | A (times), B (the share of the CRC: read from the source, not profiled) |
| Serial input of the bench | the TX of the PiKVM's FT232R reaches the RX pin of the Pi 5: `hil-uart --send` writes on the port the capture holds, and `dtv-fork` and `dtv-echo` typed at the prompt ran on the board; the line of the DUT comes 200 ms after the write | `logs/uart_20261206-100251.log`, `logs/uart_20261206-100557.log`; `HIL_JOURNAL.md`, entry of 09:45 | A |
| Console input on BCM2712 | the boot argument `serial=3` makes the kernel's console read the PL011 it writes to: the text typed at the prompt is echoed on the same line and read by the shell of `tools/init` | the same captures; `pexpert/arm/pe_serial.c` as patch 0014 leaves it | A (the Pi 5), A (mechanism, source) |
| Boot of the NAS OS with the DHCP + TFTP service uninstalled | `Boot mode: NETWORK (02) order f1`, the network attempt fails, then the SD card: `NasPi login:` at boot +141.7 s | `logs/uart_20261206-063921.log` (06:39–06:42) | A |
| A boot from the DarwinTV card (2026-12-06, 09:09) | the network attempt fails, then the card: `Read config.txt bytes 675` at boot +51.6 s, the loader at +52.8 s, `Darwin Kernel Version 22.6.0` at +58.1 s, the panic of Q36 at +58.5 s | `logs/uart_20261206-090934.log`; the files and their SHA-256 in `HIL_JOURNAL.md`, entry of 08:10 | A |
| Memory as the firmware describes it, from the card | `/memory`: the first bank is `0x0+0x3f800000` (`0x3f400000` over the network); reserved `0x0+0x80000`, `0x3fd233a0+0x37`, `0x0+0x0`: the small reservation moves with the boot mode | loader `fdt:` lines, same capture | A |

## Apple TV / tvOS target

| Fact | Value | Source | Confidence |
|---|---|---|---|
| Target device | Apple TV HD, `AppleTV5,3`, board `j42dap` | Apple Wiki / `ipsw.me` device database | A |
| SoC | Apple A8 (t7000), ARMv8.0, arm64, no PAC | `ipsw.me` board data (`t7000`) + ARMv8.0 architecture | A (SoC), B (no PAC in userland) |
| Target OS | tvOS 16.6, build `20M73` | Apple Wiki firmware index; IPSW filename | A |
| IPSW | `AppleTV5,3_16.6_20M73_Restore.ipsw`, 3,887,550,686 bytes; SHA1 `51da650aa4858042c0a6d7bb85674e304114a3d0`; SHA256 `dc1bac6533e61f92cf98a2b29507088d385d823e9764ab0bffc7a02b08b6cdc4` | Apple CDN; ZIP central directory; `ipsw.me` | A |
| `OS` entry | `096-56462-077.dmg`, 3,612,754,508 bytes, LZFSE/UDIF | ZIP central directory; `BuildManifest.plist` role `OS` | A |
| Restore ramdisk | `096-56444-077.dmg`, 79,691,803 bytes | `BuildManifest.plist` role `RestoreRamDisk` | A |
| Additional image | `096-56456-077.dmg`, 116,163,007 bytes + `.mtree`/`.root_hash`/`.trustcache` | ZIP central directory | A (existence), C (role) |
| Device tree | `Firmware/all_flash/DeviceTree.j42dap.im4p`, 16,437 bytes | ZIP central directory | A |
| Kernelcache | `kernelcache.release.j42d`, 18,961,716 bytes, IM4P `krnl` | ZIP central directory; IM4P header | A (entry), B (encrypted/personalized) |
| XNU generation | `xnu-8796.141.3` (Darwin 22.6.0) | iOS 16.6 open-source tag; tvOS 16.6 is the same generation (inferred) | B |
| UI process | `PineBoard` / `HeadBoard`, with `backboardd` | NewOSXBook tvOS 9 analysis; Apple TV platform docs | B |
| UI resolution | 1920×1080 for Apple TV HD; 4K for 4K models | Apple TV HD specs | B |
| Userland arch | arm64 (non-PAC) because A8 is ARMv8.0 | A8 architecture; `dyld` cache archive still to verify | B |

## XNU interfaces

| Fact | Value | Source | Confidence |
|---|---|---|---|
| `boot_args` | Revision 2 / Version 2, `BOOT_LINE_LENGTH` 608 | `pexpert/pexpert/arm64/boot.h` | A |
| ADT format | `{u32 nprops, u32 nchildren, props, children}`, property name 32 bytes, length + value | `pexpert/gen/device_tree.c`; `tools/adt/adt.py` | A |
| RAM-disk root | `/chosen/memory-map` property `RAMDisk` = `<physical base, size>` creates `/dev/md0`; `rd=md0` roots on it | `iokit/bsddev/IOKitBSDInit.cpp`; `bsd/kern/bsd_init.c` | A |
| 16K pages | `__ARM_16K_PG__` selects `ARM_PGSHIFT 14` | `osfmk/arm64/proc_reg.h`; `osfmk/mach/arm/vm_param.h` | A |
| Bootstrap image map | `start.s` maps the kernel image with whole L2 blocks (32 MiB at 16 KiB pages): the block index comes from the virtual base and the physical side is masked to the block. The physical base must therefore sit in its block exactly as the link base does. The link base `0xfffffff007000000` is 16 MiB into a block, so the kernel is loaded at `0x03000000`, not `0x02000000` | `osfmk/arm64/start.s`: `create_l2_block_entries`, `create_bootstrap_mapping`, xnu-8796.141.3 | A (source), B (not yet run with a real kernel) |
| `boot_args.virtBase` | names the page below the Mach-O header: `start.s` takes the address its header really is at and adds `header − physBase` to both bases | `osfmk/arm64/start.s:551-574`; same layout as the xnu-on-pi loader (`Loader.swift`) | A |
| `boot_args.deviceTreeP` | a **kernel virtual** address: XNU keeps the pointer as it is given (`PE_init_platform` copies it to `PE_state.deviceTreeHead`) and still reads the tree after `arm_vm_init` has dropped the identity map. The loader hands it over as `virtBase + (ADT physical address - physBase)`. With a physical address the kernel prints nothing | `pexpert/arm/pe_init.c:404`; `osfmk/arm64/arm_vm_init.c:1277, 1571, 2156`; QEMU boot of the BCM2712 kernel, 2026-12-05 | A |
| Non-PAC build | board header omits `CPU_HAS_APPLE_PAC`; kernel is built arm64, not arm64e. `HAS_APPLE_PAC` is only set by `CPU_HAS_APPLE_PAC && __arm64e__` | `pexpert/pexpert/arm64/apple_arm64_common.h`; `BCM2837.h`/`BCM2712.h` omit it | A (mechanism), B (Pi 5 target) |
| Kernel build host | XNU requires macOS/Xcode/Apple clang; not buildable on Linux | Apple XNU build docs | A |
| Kernel file name | On the embedded platform (`PLATFORM=iPhoneOS`) the kernel is `mach.<kernel>.<machine>`; `kernel.<kernel>.<machine>` is the macOS name | `makedefs/MakeInc.def`, `KERNEL_FILE_NAME`; the build of 2026-12-05 | A |
| Platform of the `BCM2837` configuration | `config/MASTER.arm64.bcm2837` compiles only for the embedded platform: `PLATFORM=MacOSX` fails | the build of 2026-12-05 (`scripts/build-xnu.sh`) | A |
| First panic of a kernel without kexts | no platform driver. IOKit's built-in table matches `IOPanicPlatform` to every `IOPlatformExpertDevice` at score 0: `Unable to find driver for this platform: "<compatible of the root>". @IOPlatformExpert.cpp:2319`. Apple's platform experts are kexts | `iokit/KernelConfigTables.cpp`, `iokit/Kernel/IOPlatformExpert.cpp`; QEMU boot of 2026-12-05 | A |
| Console output of a RELEASE kernel | `no_printf_str` (in `BSD_RELEASE`) turns `printf()` into `_consume_printf_args()`: a stock RELEASE kernel prints nothing of its own, not even the version. `kprintf()` prints nothing in RELEASE either (`disable_kprintf_output` is cleared only for DEBUG and DEVELOPMENT). The `BCM2712` configuration leaves `no_printf_str` out | `osfmk/kern/printf.c`; `pexpert/arm/pe_kprintf.c:23, 46-52`; a breakpoint on `console_write` under QEMU; patch 0015 | A |
| Crypto module | nothing in the published tree calls `register_crypto_functions()`: a kernel without kexts keeps `g_crypto_funcs` NULL, and `kmem_crypto_init()` dereferences it first. Patch 0017 makes the four random entry points fall back to `read_frandom()` and leaves the table NULL | `libkern/crypto/register_crypto.c`, `corecrypto_rand.c`; QEMU boot attempt 3 of 2026-12-05 | A |
| Random numbers without the crypto module | `read_random()` and `crypto_random_uniform()` draw from the corecrypto HMAC DRBG behind `early_random()` (patch 0017), not from the module's generator. `cc_rand_generate()` keeps answering "no crypto" | patch 0017 | A (source), B (how long the generator is good for: see the gaps in `docs/patches.md`) |
| Zones of a kalloc size class | `kalloc_type_apply_policy()` can hand a size class 32 zones where `kalloc_type_create_zones_fixed()` has a `zone_t[32]` that also receives the shared zone: the published kernel panics in `kalloc_init` ("zone 0 isn't in the zone_array"). Patch 0016 caps a size class at 31 zones | `osfmk/kern/kalloc.c`; gdb-stub measurement under QEMU (size class 1: 7 + 25) | A |
| SoC base | XNU takes the base of the SoC from the second 64-bit word of the `ranges` property of `/arm-io`, and adds each node's `reg` offset to it. A base of 0 means "no SoC", and no console is found | `pexpert/arm/pe_identify_machine.c:60, 178-192` | A |
| Console selection | with `PL011_UART` defined by the board (patch 0014), the console is the first node whose `compatible` is `arm,pl011`; the baud divisor is the firmware's | patch 0014; QEMU boots of 2026-12-05 | A (QEMU), B (Pi 5) |
| Interrupt controller discovery | `pe_arm_map_interrupt_controller()` maps `gPicBase` from the node with `interrupt-controller = "master"`, and `gTimerBase` from the node with `device_type = "timer"`. A `timer` node without `reg` made it map the Distributor a second time: `SecureDTGetProperty()` leaves its outputs alone when the property is missing. For `BCM2712` the timer is not mapped (patch 0021) | `pexpert/arm/pe_identify_machine.c:521-560`; `pexpert/gen/device_tree.c`; patch 0021 | A |
| Platform expert of a kernel without kexts | `BCM2712PlatformExpert` (patch 0019): an `IODTPlatformExpert`, matched in the kernel's config table by the root `compatible`, `brcm,bcm2712` and `linux,dummy-virt`. Its `start()` calls `ml_set_max_cpus()`: the boot waits for that call in `kperf_init_early()`, which Apple's SMP driver makes. Without it the boot hangs after "keepsyms boot arg specified" | `iokit/Kernel/arm/BCM2712PlatformExpert.cpp`; `osfmk/kperf/kperf.c:86`; QEMU boot of 2026-12-05 | A |
| Kernel PRNG without the crypto module | `read_random()` and `write_random()` go through `prng_funcs`, which only `register_and_init_prng()` fills and nothing in the published tree calls. With patch 0020 the early HMAC DRBG is the generator for the whole life of the kernel. Its seed is the 256 bytes of `/chosen/random-seed`, which the loader builds from `CNTVCT_EL0` and an xorshift: no proper entropy source. Only callers of `write_random()` reseed it | `osfmk/prng/prng_random.c`; `bootloader/src/boot.c` (`random_seed`) | A |
| Interrupt entry | `fleh_irq` → `sleh_irq` → the handler stored by `ml_install_interrupt_handler(nub, source, target, handler, refCon)`, called as `handler(target, refCon, nub, source)`. With no handler installed, an IRQ is a call through NULL | `osfmk/arm64/locore.s`; `osfmk/arm64/sleh.c:1863`; `osfmk/arm64/machine_routines.c:797-817` | A |
| Timer interrupt path of this port | `pexpert/arm/pe_gicv2.c` (patch 0021), called from `pe_arm_init_interrupts()`. The controller is the node with `interrupt-controller = "master"`: `pe_arm_map_interrupt_controller()` maps the Distributor, the driver the CPU interface. The interrupt is read from the `timer` node: `<1 11 …>` is PPI 11, INTID 27. It is taken as an **IRQ**: Group 0 with `FIQEn` 0, or Group 1 in a Non-secure view, for which the same register writes serve. Only the boot CPU, only the timer; every other interrupt is disabled. Verified under QEMU: one IRQ before the first panic (QEMU's own exception trace), and deadlines programmed through the debugger fire 10.02 ms and 20.02 ms later | patch 0021; `build/e7/int.log`; `HIL_JOURNAL.md` E7 | A (QEMU), B (the Non-secure case: derived from ARM IHI 0048B.b, not run) |
| Console from an interrupt handler | `printf()` with interrupts masked panics: "Console I/O from interrupt-disabled context". `kprintf()` prints nothing in this kernel | `osfmk/console/serial_console.c:168`; QEMU run of 2026-12-05 | A |
| pthread without its kext | `pthread_init()` in `bsd_init` panics: "pthread kernel extension not loaded (function table is NULL)" | `bsd/kern/bsd_init.c:731`, `bsd/pthread/pthread_shims.c:318`; QEMU boot | A |
| pthread kernel component in the image | patch 0022 links Apple's published libpthread kernel half (`libpthread-514.100.2`, commit `a6c70ca0`) into the kernel for `BCM2837` and `BCM2712`, and calls `pthread_start()` at start-up. The version is chosen by date and by what compiles against this tree; that it is the pthread of iOS 16.6 is not established | `scripts/xnu/deps.sh`; `bsd/pthread/pthread_static.c` | A (mechanism), C (the version) |
| Static executables | a RELEASE kernel refuses them: `parse_machfile()` returns `LOAD_FAILURE`, except for x86_64. Patch 0028 lets one through under the boot-arg `allow_static_exec` | `bsd/kern/mach_loader.c` | A |
| The first process | `load_init_program()` execs `/sbin/launchd` and nothing else; this release has no `init=` boot-arg. With mockfs the path is the one file of the root device, so that file is the init program | `bsd/kern/kern_exec.c`; `tools/init/init.c` | A |
| RAM-disk root | `rd=md0` makes `/dev/md0`, the `RAMDisk` of `/chosen/memory-map`, the root; `bsd_init()` leaves it unsealed. `IOSecureBSDRoot()` dereferenced a NULL platform expert until patch 0025. The root is mounted and never authenticated | `iokit/bsddev/IOKitBSDInit.cpp`; QEMU boots | A |
| AMFI | `amfi_interface_register()` has no in-tree caller. Patch 0029 registers an interface with no entitlements: a program without any runs, whatever signed it; a program with any is refused | `libkern/amfi/amfi.c`; `bsd/kern/amfi_static.c` | A |
| PAN | Cortex-A76 implements Privileged Access Never, and QEMU's model enforces it: until the board declares `__ARM_PAN_AVAILABLE__`, the first `copyinstr()` of a syscall faults for good (ESR `0x9600000f`, ELR `_bcopyinstr+16`). Patch 0030 declares it for `BCM2712` | QEMU `-d int`; `pexpert/pexpert/arm64/board_config.h` | A (QEMU), C (the Pi 5's `ID_AA64MMFR1_EL1.PAN`, Q34) |
| IOKit matching on BCM2712 | never completes: the waits for a matched platform expert time out, 30 s each, twice per boot, although the class exists (patch 0019) | QEMU boots of 2026-12-06 | A (the symptom), C (the cause, Q35) |
| mockfs on a 64-bit kernel | its memory-backed shortcut takes 32 bits of a 64-bit address, in 4 KiB pages. Patch 0027 builds it only for a 32-bit kernel with 4 KiB pages; elsewhere the file's pages come through the buffer cache | `bsd/miscfs/mockfs/mockfs_vfsops.c`; `bsd/dev/memdev.c:458` | A |
| Stack alignment check | `SCTLR_EL1_DEFAULT`, written at the kernel's start, sets `SA0` and `SA`: an access relative to a stack pointer that is not a multiple of 16 is an SP alignment fault. From user mode `handle_sp_align()` raises `EXC_BAD_ACCESS` with `EXC_ARM_SP_ALIGN`, which becomes SIGBUS; the exit reason is then `OS_REASON_SIGNAL` (namespace 2) with the signal's number (10). QEMU makes no such check | `osfmk/arm64/proc_reg.h:646-652`, `osfmk/arm64/start.s:744`, `osfmk/arm64/sleh.c:753,1211`, `bsd/uxkern/ux_exception.c:68-72`, `bsd/sys/reason.h:89`; the Pi 5 boots of 2026-12-06 04:46 and 09:41 | A |
| Initial stack of a process | `exec_copyout_strings()` leaves `sp` at `argc`, a multiple of eight bytes and no more, so it can be eight bytes off a multiple of 16. A static executable must align it at its entry, as a crt0 does: `tools/init/dtv_start.S` does, `init.c` included since 2026-12-06 | `bsd/kern/kern_exec.c:5426-5472`; `tools/init/dtv_start.S`; the same two boots | A |

## Prior art and the pinned tree

| Fact | Value | Source | Confidence |
|---|---|---|---|
| Apple XNU ships BCM2837 support | `pexpert/pexpert/arm64/BCM2837.h`, `config/MASTER.arm64.bcm2837`, `MACHINE_FLAGS_ARM64_BCM2837`; guards in `start.s`, `startup.c`, `IOStartIOKit.cpp`, `pe_serial.c` | `apple-oss-distributions/xnu` tag `xnu-8796.141.3` | A |
| `tansanrao/xnu` `xnu-on-pi` branch | BCM2712 port: `MASTER.arm64.bcm2712`, `BCM2712.h`, `BCM2712PlatformExpert.cpp`, `BCM2712InterruptController.cpp`, `BCM2712Serial.cpp`, `BCM2712CPU.cpp`, `machine_routines_bcm2712.c`; head `0c7ff382` (2026-09-05) | GitHub branch tree and compare API | A (files), B (behavior) |
| `xnu-on-pi` base | the fork's history is a linear chain of single-parent release snapshots: `1031c58` is `xnu-10002.1.13`, …, `ac9718f` is `xnu-12377.121.6` (10 of them after `aca3bea`). The port is 23 commits on top of `ac9718f`: `ca29a30` (2026-09-02) to `0c7ff38` (2026-09-05) | GitHub compare API, commit list of `xnu-8796.101.5...xnu-on-pi`; `docs/research/2026-12-05-xnu-on-pi-reference.md` | A |
| `xnu-on-pi` divergence | GitHub reports "33 ahead / 2 behind `xnu-8796.141.3`, merge base `aca3bea`". The 33 are the 10 snapshots plus the 23 port commits, so the port is one kernel generation (8796 → 12377) away from our pin, not 33 commits. Its file list is capped at 300 entries | same; `xnu-8796.141.3...xnu-on-pi` | A |
| `xnu-on-pi` page size | 4 KiB granule; its `BCM2712.h` says not to define `__ARM_16K_PG__` | branch `pexpert/pexpert/arm64/BCM2712.h` | A |
| `xnu-on-pi` interrupt controller | IOKit `BCM2712InterruptController.cpp`, not `pexpert/arm/pe_gicv2.c` | branch tree | A |
| `xnu-on-pi5` branch | older RPi4 branch (`RPI4.h`, `pe_gicv2.c`, `MASTER.arm64.rpi4.MacOSX`); not the BCM2712 port. Same snapshot chain as `xnu-on-pi`: 6 RPI4 commits (2026-07-23/24, "RPI4: add GICv2 and architectural timer support" among them) on `xnu-12377.121.6`; GitHub shows "16 ahead" of `xnu-8796.101.5` because of the 10 snapshots | branch tree and compare API | A |
| What the published tree lacks | 13 patches make `xnu-8796.141.3` compile and link with Xcode 27.2: sources Apple never published (SART, UAT, AMCC, the per-SoC tunables, the performance counters), one clang flag that no longer exists, the warnings clang 21 raises, `IORPC.kernelContent` for DriverKit 440, and 35 exports that nothing defines | `patches/0001`–`0013`; `docs/patches.md` | A |


## Host tooling and pins

| Fact | Value | Source | Confidence |
|---|---|---|---|
| XNU pin | `xnu-8796.141.3` | `scripts/fetch-xnu.sh`; Apple open-source tag | A |
| tvOS IPSW pin | `AppleTV5,3_16.6_20M73` | `docs/tvos.md`; Apple CDN | A |
| Python | 3.11+ | `pyproject.toml` | A |
| QEMU reference | `raspi4b` (GIC-400/PL011) and `virt,gic-version=2` | `docs/testing.md`; QEMU docs | B |
| Cross compiler | `aarch64-linux-gnu-gcc` | `bootloader/Makefile`, CI | A |
| Cross compiler on a Mac | Android NDK clang and lld 19.0.1 through the shims in `hil_tools/cross/bin/` (`--target=aarch64-none-elf`) | `make loader BOARD=pi5` with `CROSS_COMPILE`; `hil_tools/README.md` | A |
| QEMU on the bench host | 11.1.0. `-M raspi4b` passes ATAGs at `0x100`, not a device tree. On `-M virt` a raw `-kernel` image loads at RAM base + `0x80000`; its device tree is written with `virt,dumpdtb=` and handed back with `-dtb` | `scripts/run-qemu.sh`, board `qemu-virt-dtb`; the loader's own `dtb:` line | A |
| Firmware DTB pin | `raspberrypi/firmware` commit `d38af811` (2026-12-03), blob `8a2e69fd91eb54b5f742a4e0fef22975812cf37f`, the 6.18.66 firmware | `scripts/fetch-dtb.sh` | A |
| Bench host toolchain | Apple M4, 10 logical CPUs, darwin 27.0.0; Xcode 27.2 (27B52), clang 21.0.0 (clang-2100.4.1.1), ld 27106.1, GNU make 3.81. No KDK; `ctfconvert` and `ctfmerge` are not in Xcode | `sysctl -n machdep.cpu.brand_string`; `xcodebuild -version`; `scripts/build-xnu.sh` | A |
| KDK stand-ins | `availability.pl`: apple-oss-distributions/AvailabilityVersions `5d9baee345b3bc72b26c71adc65f94f2d5e9ced2`. `libfirehose_kernel.a`: compiled from libdispatch `ca80d30399cf4854d3b970076f83dde4a6e74e78` against the tree's exported headers. `libcc_kext.a`: a link to Xcode's `libclang_rt.cc_kext.a`. Private headers of `Kernel.framework`: an empty directory | `scripts/xnu/deps.sh` | A |
| XNU build without the KDK | `scripts/build-xnu.sh`: `xnu-8796.141.3` + `patches/0001`–`0013` → `RELEASE_ARM64_BCM2837`, 9,605,976 bytes, 0 undefined symbol, 5813 defined; 91.8 s at `-j10` on the bench host. No CTF in the kernel (`DO_CTFMERGE=0`); target `build` only, because `all` needs `env python` and `kextsymboltool` | build of 2026-12-05, commit `e00e46f` | A |
| clang target without `-mcpu` | `-arch arm64 -mkernel` with no `-mcpu` targets `apple-m1` (`__ARM_ARCH_8_5__`); `MACHINE_FLAGS_ARM64_BCM2837` carries no `-mcpu` | `makedefs/MakeInc.def`; `xcrun clang -###` through XNU's make | A |
| QEMU `virt` timer and cache line | `CNTFRQ_EL0` = 62.5 MHz (`0x3b9aca0`); with `-cpu cortex-a76`, `CTR_EL0` = `0x8444c004` | loader lines `cntfrq:` and `ctr:` under QEMU 11.1.0 | A |
| BCM2712 kernel | `scripts/build-xnu.sh -j10 MACHINE_CONFIGS=BCM2712`: 10,167,072 bytes with `patches/0001`–`0030`, no undefined symbol, entry `0xfffffff007191488`. Under QEMU `virt` it mounts a RAM disk as root and runs `tools/init/dtv-init` as process 1, which prints and ticks. The kernel of the first two steps (10,133,008 bytes, 21 patches) stops at the pthread panic | builds and boots of 2026-12-05 and 2026-12-06; commits `6b711cd`, `76ee13a`, `f6c97f2` | A (QEMU), not run on a Pi 5 |
| QEMU `virt` interrupt controller | `-M virt,gic-version=2`: GICD `0x08000000`, GICC `0x08010000`, 288 interrupts, 4 CPU interfaces, no Security Extensions. The kernel's own line at boot reports it | the kernel's `BCM2712: GICv2 ...` line; `scripts/run-qemu.sh` | A |
| QEMU monitor and the GIC | an HMP `xp` of a Distributor register crashes QEMU 11.1.0 (`gic_dist_readb`). Read these registers through the kernel or the gdb stub | two crash reports of 2026-12-05, 22:15 and 22:26 | B (seen twice by the step-2 run, not reproduced since) |

## The rules for adding a fact

1. Put the **value**, **source**, and **confidence** in the table.
2. If it is `C`, also add it to `docs/open-questions.md` with a way to test it.
3. If a hardware test changes a `C` to `A`, update the row and the open question in the same commit.
4. Do not write "the Pi 5 does X" in a doc without a row here or a link to one.


## Source links

- BCM2712 DTS: <https://github.com/raspberrypi/linux/blob/rpi-6.6.y/arch/arm64/boot/dts/broadcom/bcm2712.dtsi>
- Raspberry Pi 5 board DTS: <https://github.com/raspberrypi/linux/blob/rpi-6.6.y/arch/arm64/boot/dts/broadcom/bcm2712-rpi-5-b.dts>
- RP1: <https://www.raspberrypi.com/documentation/computers/io-controllers/rp1.html>
- The same two trees at the commit that built the firmware's device tree (`c9052a63`): <https://github.com/raspberrypi/linux/blob/c9052a63bb0e133439573d6eb78cfa98c36f19bf/arch/arm64/boot/dts/broadcom/bcm2712.dtsi> and <https://github.com/raspberrypi/linux/blob/c9052a63bb0e133439573d6eb78cfa98c36f19bf/arch/arm64/boot/dts/broadcom/bcm2712-rpi-5-b.dts>;
- The microSD slot, PCIe and RP1, with line numbers at that commit: [the research note of 2026-12-06](research/2026-12-06-pi5-storage-pcie-rp1.md)
- UART/debug connector: <https://www.raspberrypi.com/documentation/computers/configuration.html#configure-uarts>
- PL011 TRM: <https://developer.arm.com/documentation/ddi0183/g/>
- `boot_args`: <https://github.com/apple-oss-distributions/xnu/blob/xnu-8796.141.3/pexpert/pexpert/arm64/boot.h>
- ADT parser: <https://github.com/apple-oss-distributions/xnu/blob/xnu-8796.141.3/pexpert/gen/device_tree.c>
- `RAMDisk`/`rd=md0`: <https://github.com/apple-oss-distributions/xnu/blob/xnu-8796.141.3/iokit/bsddev/IOKitBSDInit.cpp> and <https://github.com/apple-oss-distributions/xnu/blob/xnu-8796.141.3/bsd/kern/bsd_init.c>
- 16K pages: <https://github.com/apple-oss-distributions/xnu/blob/xnu-8796.141.3/osfmk/arm64/proc_reg.h>
- Apple TV firmware index: <https://theapplewiki.com/wiki/Firmware/Apple_TV/16.x>
- `ipsw.me` device data: <https://api.ipsw.me/v4/device/AppleTV5,3?type=ipsw>
- Pi 5 network boot / EEPROM: <https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#raspberry-pi-bootloader-configuration>
- `config.txt`: <https://www.raspberrypi.com/documentation/computers/config_txt.html>
- Revision codes: <https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#raspberry-pi-revision-codes>
- 16K Pi 5 kernel: <https://www.raspberrypi.com/documentation/computers/config_txt.html#kernel>
- BCM2712 prior art: <https://github.com/tansanrao/xnu/tree/xnu-on-pi>
- BCM2837 board support: <https://github.com/apple-oss-distributions/xnu/tree/xnu-8796.141.3/pexpert/pexpert/arm64>

## Project format facts

| Fact | Value | Source | Confidence |
|---|---|---|---|
| Payload magic/version | `DTVPLD01`, version 1 | `tools/payload/payload.py`, `bootloader/include/payload.h` | A |
| Payload header | 128 bytes, CRC32 over the file with the CRC field zeroed | `tools/payload/payload.py` | A |
| Payload segment entry | 40 bytes: file offset/size, vmaddr/vmsize, reserved | same | A |
