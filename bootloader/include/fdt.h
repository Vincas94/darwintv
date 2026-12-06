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

struct fdt_region {
	uint64_t start;
	uint64_t size;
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
/* Prints model, the cells in use, memory banks, reserved regions and
 * reservations on the UART, then what the kernel needs from the firmware:
 * /psci, the cpu nodes and the interrupt of the console. A node or a property
 * the tree lacks is printed as "absent". */
void fdt_report(const struct fdt *fdt);

#endif /* DARWINTV_FDT_H */
