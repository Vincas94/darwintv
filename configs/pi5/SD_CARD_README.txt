DarwinTV — SD card of the HIL bench (Raspberry Pi 5)
Prepared on 2026-12-06 from the darwintv repository, branch hil/pi5-bringup.
payload.bin replaced on 2026-12-07 for gate G1b; the root of tvOS written to TVOS
the same day for gate G1c (HIL_JOURNAL.md).

Layout (MBR)
  p1  FAT32  BOOT   this volume: what the firmware boots
  p2  HFS+   TVOS   a root of tvOS 16.6, complete (case-sensitive, journaled): 7.2 GiB
                    of files, 203,907 entries.  The root of gate G1c: the kernel reads
                    it from the card once it has the driver of the card, which the
                    payload of this card has not: it still boots the RAM root of G1b.

BOOT
  kernel8.img              the DarwinTV loader, built for 0x80000 (the stock path)
  payload.bin              what the firmware loads as its ramdisk, at 0x06000000:
                           651 MiB.  The BCM2712 kernel, prelinked with Apple's HFS+
                           and AppleFSCompressionTypeZlib kexts (37 MB), then, behind
                           it, an image of a root of tvOS 16.6 (616 MiB, 607 used):
                           scripts/mktvosroot-g1b.sh
  bcm2712-rpi-5-b.dtb      the firmware device tree (raspberrypi/firmware, d38af811)
  config.txt               the firmware configuration (configs/pi5/config-sdcard.txt)
  cmdline.txt              for a Linux kernel only; unused here

  payloads/                the payloads of the first XNU boot on a Pi 5, kept
    payload.step4b.bin     XNU to process 1 (what payload.bin was until 2026-12-07)
    payload.step4.bin      XNU with a FAT RAM disk: shell, launchd, test programs
    stub-payload.bin       the handoff stub (checks the loader's work)
    probe-payload.bin      the stub plus a read-only probe of the firmware's state

  vc-firmware/             the VideoCore firmware of the same commit (start4.elf
                           and fixup4.dat), NOT at the root: copied there, it is
                           loaded and the boot changes. Not tested by us.

What boots
  The EEPROM tries the network first (BOOT_ORDER=0xf12). With the DHCP + TFTP
  service of the PiKVM installed, the TFTP root wins: uninstall it for this card
  (the service uninstalled, the network attempt fails and this card boots, roughly
  45 s after power on; 2026-12-06). TFTP could not carry this payload anyway: the
  firmware ends a read 30 s after its request, about 100 MB (2026-12-07).

Expected on the UART with this card (115200 8N1)
  Loading 'payload.bin' to 0x6000000 offset 0x0 ... Read payload.bin bytes 682967040
  DarwinTV loader ... Darwin Kernel Version 22.6.0 ...
  com.apple.xpc.launchd|... <Notice>: hello
  then the jobs of launchd.  Measured twice on 2026-12-07: hello at boot +96.5 s;
  notifyd, configd, logd, remoted, mediaserverd and distnoted.xpc.daemon running
  at +106.8 s; notifyd, distnoted.xpc.daemon and timed still up after 330 s.
  The payload is read in 29.5 s.  HIL_JOURNAL.md, the entry of 07:59.

This card replaces the NAS card in the Pi 5. Never run rpi-eeprom-update on
that board: the installed package is newer than the bootloader.
