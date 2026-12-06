/*
 * Host driver for the loader's device tree reader (bootloader/src/fdt.c).
 *
 * The reader is compiled unchanged; only the four UART functions it prints
 * with are replaced by stubs that write to stdout, in the format of pl011.c.
 * tests/test_loader_fdt.py builds this with the host compiler and drives it
 * with synthetic flattened device trees: no hardware, QEMU, dtc or bench.
 *
 *   loader_fdt_host <tree.dtb> report
 *   loader_fdt_host <tree.dtb> limit <base> <window>     hexadecimal, as 0x...
 *   loader_fdt_host <tree.dtb> cells <path> <property>   effective cells, or 99
 *   loader_fdt_host <tree.dtb> initrd
 *   loader_fdt_host <tree.dtb> withheld <base> <window> <image-end>
 *   loader_fdt_host <tree.dtb> withheld-unreadable <base> <window> <image-end>
 *
 * withheld computes the window of the upper bank and the ranges the kernel
 * withholds (fdt_withheld), prints the end and the status, then the lines
 * the loader prints. withheld-unreadable hands the reader a struct fdt with
 * the blob at address 0 and nothing to read there: the host cannot map page
 * zero, so this is as close as a test comes to a tree at that address.
 *
 * The tree is read into a buffer of exactly its size, so a sanitizer build
 * reports any read past the blob.
 */

#include "fdt.h"
#include "pl011.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

/* What `cells` prints when no node declares the property. */
#define NO_CELLS 99u

static int string_is(const char *a, const char *b)
{
	while (*a != '\0' && *a == *b) {
		a++;
		b++;
	}
	return *a == *b;
}

static uint64_t hex(const char *text)
{
	return strtoull(text, 0, 16);
}

static uint8_t *load(const char *path, uint32_t *size)
{
	FILE *file = fopen(path, "rb");
	uint8_t *blob;
	long length;

	if (file == 0 || fseek(file, 0, SEEK_END) != 0 || (length = ftell(file)) < 0 ||
	    (unsigned long)length > FDT_MAX_SIZE || fseek(file, 0, SEEK_SET) != 0) {
		return 0;
	}
	blob = malloc(length != 0 ? (size_t)length : 1u);
	if (blob == 0) {
		return 0;
	}
	if (fread(blob, 1, (size_t)length, file) != (size_t)length) {
		free(blob);
		return 0;
	}
	fclose(file);
	*size = (uint32_t)length;
	return blob;
}

static void put_number(uint32_t value)
{
	char digits[10];
	int n = 0;

	do {
		digits[n++] = (char)('0' + value % 10u);
		value /= 10u;
	} while (value != 0);
	while (n > 0) {
		pl011_putc(0, digits[--n]);
	}
}

/* The UART of pl011.c, on stdout. */
void pl011_putc(uintptr_t base, char c)
{
	(void)base;
	putchar(c);
}

void pl011_puts(uintptr_t base, const char *s)
{
	(void)base;
	while (*s != '\0') {
		if (*s == '\n') {
			putchar('\r');
		}
		putchar(*s++);
	}
}

void pl011_put_hex(uintptr_t base, uintptr_t value)
{
	unsigned int i;

	pl011_puts(base, "0x");
	for (i = 0; i < sizeof(uintptr_t) * 2; i++) {
		unsigned int shift = (unsigned int)(sizeof(uintptr_t) * 8 - 4 - i * 4);

		pl011_putc(base, "0123456789abcdef"[(value >> shift) & 0xfu]);
	}
}

void pl011_put_hex32(uintptr_t base, uint32_t value)
{
	unsigned int i;

	pl011_puts(base, "0x");
	for (i = 0; i < 8; i++) {
		pl011_putc(base, "0123456789abcdef"[(value >> (28u - i * 4u)) & 0xfu]);
	}
}

static void report_limit(const struct fdt *fdt, const char *base, const char *window)
{
	uint64_t limit = fdt_ram_limit(fdt, hex(base), hex(window));

	pl011_puts(0, "ram limit: ");
	pl011_put_hex(0, (uintptr_t)limit);
	pl011_puts(0, "\n");
}

static void report_withheld(const struct fdt *fdt, char **args)
{
	struct fdt_withheld withheld;

	fdt_withheld(fdt, hex(args[0]), hex(args[1]), hex(args[2]), &withheld);
	pl011_puts(0, "withheld end: ");
	pl011_put_hex(0, (uintptr_t)withheld.end);
	pl011_puts(0, "\nwithheld status: ");
	put_number((uint32_t)withheld.status);
	pl011_putc(0, '\n');
	fdt_withheld_report(&withheld);
}

int main(int argc, char **argv)
{
	struct fdt_region region;
	struct fdt fdt;
	struct fdt unreadable = {0, 0, 0, 0};
	uint32_t size = 0;
	uint8_t *blob;
	int ok;

	if (argc < 3) {
		return 2;
	}
	blob = load(argv[1], &size);
	ok = blob != 0 && fdt_open(&fdt, blob, size);

	if (argc == 3 && string_is(argv[2], "report")) {
		if (ok) {
			fdt_report(&fdt);
		} else {
			pl011_puts(0, "no tree\n");
		}
	} else if (argc == 5 && string_is(argv[2], "limit")) {
		report_limit(ok ? &fdt : 0, argv[3], argv[4]);
	} else if (argc == 5 && string_is(argv[2], "cells")) {
		uint32_t cells =
		    ok ? fdt_cells(&fdt, fdt_path(&fdt, argv[3]), argv[4], NO_CELLS) : NO_CELLS;

		pl011_puts(0, "cells: ");
		put_number(cells);
		pl011_puts(0, "\n");
	} else if (argc == 3 && string_is(argv[2], "initrd")) {
		if (ok && fdt_initrd(&fdt, &region)) {
			pl011_puts(0, "initrd: ");
			pl011_put_hex(0, (uintptr_t)region.start);
			pl011_puts(0, "+");
			pl011_put_hex(0, (uintptr_t)region.size);
			pl011_puts(0, "\n");
		} else {
			pl011_puts(0, "initrd: none\n");
		}
	} else if (argc == 6 && string_is(argv[2], "withheld")) {
		report_withheld(ok ? &fdt : 0, argv + 3);
	} else if (argc == 6 && string_is(argv[2], "withheld-unreadable")) {
		report_withheld(&unreadable, argv + 3);
	} else {
		return 2;
	}
	free(blob);
	return 0;
}
