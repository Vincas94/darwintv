#ifndef DARWINTV_FDT_H
#define DARWINTV_FDT_H

#include <stdint.h>

/*
 * Minimal reader for the flattened device tree handed over by the firmware
 * (x0 on entry). Only what the loader needs: /memory, /reserved-memory, the
 * memory reservation block and a few identifying properties. Big-endian
 * fields are read byte by byte, so the blob may sit at any address.
 */

#define FDT_MAX_SIZE 0x00800000u
#define FDT_MAX_BANKS 16
/* The page XNU manages on these boards, and the unit of a withheld range. */
#define FDT_PAGE_16K 0x4000u
/* Ranges the kernel withholds: as many as /chosen/reserved-ranges of the ADT
 * holds, as pairs of u64 (bootloader/src/boot.c). */
#define FDT_MAX_WITHHELD 8
/* No withheld range may start within this distance above the end of boot_args:
 * XNU's first allocations are made there, in one piece up from that address
 * (pmap_data.c takes its page-indexed tables from it without a gap). */
#define FDT_WITHHELD_CLEARANCE 0x04000000u

struct fdt_region {
	uint64_t start;
	uint64_t size;
};

/* What became of the upper bank (fdt_withheld). */
#define FDT_WITHHELD_NONE 0	  /* today's window: no bank rises above it */
#define FDT_WITHHELD_WIDENED 1	  /* end is the top of the highest bank */
#define FDT_WITHHELD_NEAR_IMAGE 2 /* refused: a range starts too close to the image */
#define FDT_WITHHELD_TOO_MANY 3	  /* refused: more ranges than the property holds */

struct fdt_withheld {
	/* End of the window the kernel is given: today's (fdt_ram_limit) unless
	 * status is FDT_WITHHELD_WIDENED. */
	uint64_t end;
	/* The ranges, sorted by start; the first one when status is
	 * FDT_WITHHELD_NEAR_IMAGE. */
	struct fdt_region ranges[FDT_MAX_WITHHELD];
	int count;
	int status;
};

struct fdt {
	/* The address of the blob, as an integer: the tree may sit at address 0
	 * (QEMU puts it there with an ELF kernel), and C has no arithmetic on a
	 * null pointer. */
	uintptr_t base;
	uint32_t size;
	uint32_t off_struct;
	uint32_t off_strings;
};

struct fdt_prop {
	const uint8_t *data;
	int len;
};

int fdt_open(struct fdt *fdt, const void *blob, uint32_t max_size);
int fdt_root(const struct fdt *fdt);
const char *fdt_name(const struct fdt *fdt, int node);
int fdt_child(const struct fdt *fdt, int parent, const char *name);
int fdt_path(const struct fdt *fdt, const char *path);
/* Children of a node: *cursor = 0 starts, then each call returns a node or -1. */
int fdt_children(const struct fdt *fdt, int parent, uint32_t *cursor);
int fdt_prop(const struct fdt *fdt, int node, const char *name, struct fdt_prop *prop);
/*
 * Effective #address-cells or #size-cells of a node, for the reg of its
 * children: the node's own property, else the nearest ancestor's, else dflt.
 */
uint32_t fdt_cells(const struct fdt *fdt, int node, const char *name, uint32_t dflt);
/* Decodes a reg-style property; returns the number of regions stored. */
int fdt_regions(const struct fdt *fdt, int node, const char *name, struct fdt_region *out, int max,
		uint32_t address_cells, uint32_t size_cells);
/* /chosen/linux,initrd-start..-end: where a ramdisk was loaded, if any. */
int fdt_initrd(const struct fdt *fdt, struct fdt_region *out);
/* The memory reservation block that precedes the structure block. */
int fdt_reserved(const struct fdt *fdt, struct fdt_region *out, int max);
/*
 * End of the RAM the kernel may use: the /memory bank that holds base, capped
 * by base + window and cut at the first region the firmware reserved above
 * base. fdt may be 0: the window is then all there is. No output.
 */
uint64_t fdt_ram_limit(const struct fdt *fdt, uint64_t base, uint64_t window);
/* The banks of the /memory nodes, then the /reserved-memory children that
 * have a reg property, as fdt_report and fdt_ram_limit read them. */
int fdt_memory_banks(const struct fdt *fdt, struct fdt_region *out, int max);
int fdt_reserved_regions(const struct fdt *fdt, struct fdt_region *out, int max);
/*
 * The window of a kernel that withholds the RAM it must not use (Q37), and
 * the ranges it withholds. The window goes to the top of the highest /memory
 * bank that rises above base, capped by base + window; image_end is the end
 * of boot_args, the first byte XNU allocates from. The ranges are what the
 * window holds that is no /memory bank, and the reserved regions and the
 * memory reservations inside it, each clipped to the window and rounded out
 * to a 16 KiB page, merged and sorted. A range that starts less than
 * FDT_WITHHELD_CLEARANCE above image_end is refused, as are more than
 * FDT_MAX_WITHHELD ranges: the window is then today's, as when fdt is 0, has
 * no root, or no bank above the one of base. No output.
 */
void fdt_withheld(const struct fdt *fdt, uint64_t base, uint64_t window, uint64_t image_end,
		  struct fdt_withheld *out);
/* Prints the ranges of a widened window, one "fdt:     withheld 0xstart+0xsize"
 * line each, then their count and their pages; or the line of a refusal. */
void fdt_withheld_report(const struct fdt_withheld *withheld);
/* Prints model, the cells in use, memory banks, reserved regions and
 * reservations on the UART, then what the kernel needs from the firmware:
 * /psci, the cpu nodes and the interrupt of the console. A node or a property
 * the tree lacks is printed as "absent". */
void fdt_report(const struct fdt *fdt);

#endif /* DARWINTV_FDT_H */
