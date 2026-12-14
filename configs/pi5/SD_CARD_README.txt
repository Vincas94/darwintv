DarwinTV — SD card of the HIL bench (Raspberry Pi 5)
Prepared on 2026-12-06 from the darwintv repository, branch hil/pi5-bringup.

Layout (MBR)
  p1  FAT32  BOOT   this volume: what the firmware boots
  p2  HFS+   TVOS   the root of tvOS, to be filled (case-sensitive, journaled)

BOOT
  kernel8.img              the DarwinTV loader, built for 0x80000 (the stock path)
  payload.bin              what the loader boots: the BCM2712 kernel with its first
                           process (the payload of the first XNU boot on a Pi 5)
  bcm2712-rpi-5-b.dtb      the firmware device tree (raspberrypi/firmware, d38af811)
  config.txt               the firmware configuration
  cmdline.txt              for a Linux kernel only; unused here

  payloads/                other payloads, to be copied over payload.bin
    payload.step4b.bin     the same as payload.bin: XNU to process 1
    payload.step4.bin      XNU with a FAT RAM disk: shell, launchd, test programs
    stub-payload.bin       the handoff stub (checks the loader's work)
    probe-payload.bin      the stub plus a read-only probe of the firmware's state

  vc-firmware/             the VideoCore firmware of the same commit (start4.elf
                           and fixup4.dat; bootcode4.bin is not in that
                           repository), NOT at the root: copied there, it is
                           loaded and the boot changes (a mailbox framebuffer,
                           less memory for the kernel). Not tested by us.

What boots
  The EEPROM tries the network first (BOOT_ORDER=0xf12). With the DHCP + TFTP
  service of the PiKVM installed, the TFTP root wins. Without it, the network
  attempt fails and this card boots: roughly 45 s after power on (one
  measurement, 2026-12-06).

Expected on the UART with this card (115200 8N1)
  DarwinTV loader ... Darwin Kernel Version 22.6.0 ...
  dtv-init: process 1 is running, pid ...
  panic: initproc failed to start      (process 1 dies of a SIGBUS: Q36)

This card replaces the NAS card in the Pi 5. Never run rpi-eeprom-update on
that board: the installed package is newer than the bootloader.
