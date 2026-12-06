#include "board.h"
#include "boot.h"
#include "fdt.h"
#include "payload.h"
#include "pl011.h"

#include <stdint.h>

void fault_report(uint64_t esr, uint64_t elr, uint64_t far, uint64_t spsr)
{
	pl011_puts(PL011_BASE, "\nFAULT\n");
	pl011_puts(PL011_BASE, "esr:  ");
	pl011_put_hex(PL011_BASE, esr);
	pl011_puts(PL011_BASE, "\nelr:  ");
	pl011_put_hex(PL011_BASE, elr);
	pl011_puts(PL011_BASE, "\nfar:  ");
	pl011_put_hex(PL011_BASE, far);
	pl011_puts(PL011_BASE, "\nspsr: ");
	pl011_put_hex(PL011_BASE, spsr);
	pl011_puts(PL011_BASE, "\n");

	for (;;) {
		__asm__ volatile("wfe");
	}
}

void loader_main(uint64_t dtb)
{
	struct payload_info info;
	struct fdt fdt;
	struct fdt_region initrd;
	const void *payload = (const void *)(uintptr_t)PAYLOAD_ADDR;
	int fdt_ok;
	uint64_t cntfrq;
	uint64_t ctr;
	uint64_t mmfr1;
	uint64_t isar0;
	uint64_t pfr0;

	__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(cntfrq));
	/* Cache Type Register: the smallest I-cache and D-cache line of this core, as
	 * log2 of its size in 4-byte words, bits [19:16] and [3:0]. The kernel takes
	 * the line sizes from its board header; this is what the core says. */
	__asm__ volatile("mrs %0, ctr_el0" : "=r"(ctr));
	/* AArch64 Memory Model Feature Register 1: PAN, Privileged Access Never, is
	 * bits [23:20] (0: not implemented; 1: PAN; 2: PAN and the S1E1R and S1E1W
	 * instructions). The kernel port declares PAN for its board rather than
	 * reading this; this is what the core says. Fields as in Linux
	 * arch/arm64/tools/sysreg. */
	__asm__ volatile("mrs %0, id_aa64mmfr1_el1" : "=r"(mmfr1));
	/* AArch64 Instruction Set Attribute Register 0: RNDR, the architected random
	 * number generator, is bits [63:60] (1: implemented); the LSE atomics are
	 * [23:20] (2: implemented) and CRC32 is [19:16] (1: implemented). The loader's
	 * seed for the kernel's random numbers is no entropy source; this is what the
	 * core has. */
	__asm__ volatile("mrs %0, id_aa64isar0_el1" : "=r"(isar0));
	/* AArch64 Processor Feature Register 0: the exception levels of this core,
	 * EL3 to EL0 in bits [15:12] to [3:0] (1: implemented), and its floating
	 * point and AdvSIMD in bits [19:16] and [23:20]. The loader dropped to EL1
	 * without asking it; this is what the core says. */
	__asm__ volatile("mrs %0, id_aa64pfr0_el1" : "=r"(pfr0));

	pl011_init(PL011_BASE);

	pl011_puts(PL011_BASE, "\n");
	pl011_puts(PL011_BASE, "DarwinTV loader\n");
	pl011_puts(PL011_BASE, "board:   " BOARD_NAME "\n");
	pl011_puts(PL011_BASE, "load:    ");
	pl011_put_hex(PL011_BASE, (uintptr_t)LOAD_ADDR);
	pl011_puts(PL011_BASE, "\n");
	pl011_puts(PL011_BASE, "uart:    ");
	pl011_put_hex(PL011_BASE, (uintptr_t)PL011_BASE);
	pl011_puts(PL011_BASE, "\n");
	pl011_puts(PL011_BASE, "dtb:     ");
	pl011_put_hex(PL011_BASE, (uintptr_t)dtb);
	pl011_puts(PL011_BASE, "\ncntfrq:  ");
	pl011_put_hex(PL011_BASE, cntfrq);
	pl011_puts(PL011_BASE, "\nctr:     ");
	pl011_put_hex(PL011_BASE, ctr);
	pl011_puts(PL011_BASE, "\nmmfr1:   ");
	pl011_put_hex(PL011_BASE, mmfr1);
	pl011_puts(PL011_BASE, "\nisar0:   ");
	pl011_put_hex(PL011_BASE, isar0);
	pl011_puts(PL011_BASE, "\npfr0:    ");
	pl011_put_hex(PL011_BASE, pfr0);
	pl011_puts(PL011_BASE, "\n");

	/* The firmware fills /memory and /reserved-memory at boot: report what it says. */
	fdt_ok = fdt_open(&fdt, (const void *)(uintptr_t)dtb, FDT_MAX_SIZE);
	if (fdt_ok) {
		fdt_report(&fdt);
		if (fdt_initrd(&fdt, &initrd)) {
			/* The firmware loaded the payload as a ramdisk and said where. */
			payload = (const void *)(uintptr_t)initrd.start;
		}
	} else {
		pl011_puts(PL011_BASE, "fdt:     no flattened device tree at ");
		pl011_put_hex(PL011_BASE, (uintptr_t)dtb);
		pl011_puts(PL011_BASE, "\n");
	}

	if (payload_validate(payload, PAYLOAD_MAX_SIZE, &info)) {
		payload_print(&info);
		boot_handoff(fdt_ok ? &fdt : 0, dtb, &info);
	} else {
		pl011_puts(PL011_BASE, "no valid payload at ");
		pl011_put_hex(PL011_BASE, (uintptr_t)payload);
		pl011_puts(PL011_BASE, "\n");
	}

	for (;;) {
		__asm__ volatile("wfe");
	}
}
