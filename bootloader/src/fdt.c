#include "fdt.h"

#include "board.h"
#include "pl011.h"

#include <stdint.h>

#define FDT_MAGIC 0xd00dfeedu
#define FDT_BEGIN_NODE 0x1u
#define FDT_END_NODE 0x2u
#define FDT_PROP 0x3u
#define FDT_NOP 0x4u
#define FDT_END 0x9u

#define FDT_HEADER_SIZE 40u
#define FDT_NAME_MAX 256
/* Cursor value of an exhausted children walk. */
#define FDT_DONE UINT32_MAX

static int fits(const struct fdt *fdt, uint32_t offset, uint32_t length)
{
	return offset <= fdt->size && length <= fdt->size - offset;
}

static uint32_t get32(const struct fdt *fdt, uint32_t offset)
{
	const uint8_t *p = fdt->blob + offset;

	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) |
	       (uint32_t)p[3];
}

static uint32_t prop_offset(const struct fdt *fdt, const struct fdt_prop *prop)
{
	return (uint32_t)(prop->data - fdt->blob);
}

/* Big-endian cells at offset, at most two (64 bits). */
static uint64_t read_cells(const struct fdt *fdt, uint32_t offset, uint32_t cells)
{
	uint64_t value = 0;
	uint32_t i;

	for (i = 0; i < cells; i++) {
		value = (value << 32) | get32(fdt, offset + 4u * i);
	}
	return value;
}

static int string_equal(const char *a, const char *b)
{
	while (*a != '\0' && *a == *b) {
		a++;
		b++;
	}
	return *a == *b;
}

/* Offset of the token that follows the node name, or 0 if malformed. */
static uint32_t node_body(const struct fdt *fdt, uint32_t node)
{
	uint32_t off = node + 4u;

	while (off < fdt->size && fdt->blob[off] != 0) {
		off++;
	}
	if (off >= fdt->size) {
		return 0;
	}
	return (off + 4u) & ~3u; /* past the NUL, aligned to 4 bytes */
}

/* Offset of the token that follows the NOP/PROP token at off, or 0. */
static uint32_t skip_token(const struct fdt *fdt, uint32_t off)
{
	uint32_t len;

	if (!fits(fdt, off, 4)) {
		return 0;
	}
	off += 4u;
	switch (get32(fdt, off - 4u)) {
	case FDT_NOP:
		return off;
	case FDT_PROP:
		if (!fits(fdt, off, 8)) {
			return 0;
		}
		len = get32(fdt, off);
		off += 8u;
		if (!fits(fdt, off, len)) {
			return 0;
		}
		return off + ((len + 3u) & ~3u);
	default:
		return 0;
	}
}

int fdt_open(struct fdt *fdt, const void *blob, uint32_t max_size)
{
	fdt->blob = (const uint8_t *)blob;
	fdt->size = 0;
	if (max_size < FDT_HEADER_SIZE || get32(fdt, 0) != FDT_MAGIC) {
		return 0;
	}
	fdt->size = get32(fdt, 4);
	fdt->off_struct = get32(fdt, 8);
	fdt->off_strings = get32(fdt, 12);
	if (fdt->size < FDT_HEADER_SIZE || fdt->size > max_size || fdt->off_struct > fdt->size ||
	    fdt->off_strings > fdt->size) {
		return 0;
	}
	return 1;
}

int fdt_root(const struct fdt *fdt)
{
	if (!fits(fdt, fdt->off_struct, 4) || get32(fdt, fdt->off_struct) != FDT_BEGIN_NODE) {
		return -1;
	}
	return (int)fdt->off_struct;
}

const char *fdt_name(const struct fdt *fdt, int node)
{
	uint32_t off = (uint32_t)node + 4u;
	uint32_t end = off;

	if (node < 0) {
		return "";
	}
	while (end < fdt->size && fdt->blob[end] != 0 && end - off < FDT_NAME_MAX) {
		end++;
	}
	if (end >= fdt->size || end - off >= FDT_NAME_MAX) {
		return "";
	}
	return (const char *)(fdt->blob + off);
}

int fdt_children(const struct fdt *fdt, int parent, uint32_t *cursor)
{
	uint32_t off;
	uint32_t depth;
	uint32_t child;
	uint32_t token;

	if (*cursor == FDT_DONE) {
		return -1;
	}
	off = *cursor != 0 ? *cursor : node_body(fdt, (uint32_t)parent);
	while (off != 0 && fits(fdt, off, 4)) {
		token = get32(fdt, off);
		if (token == FDT_BEGIN_NODE) {
			child = off;
			off = node_body(fdt, off);
			/* Skip the subtree, then hand the child out. */
			depth = 0;
			while (off != 0 && fits(fdt, off, 4)) {
				token = get32(fdt, off);
				if (token == FDT_BEGIN_NODE) {
					depth++;
					off = node_body(fdt, off);
				} else if (token == FDT_END_NODE) {
					off += 4u;
					if (depth == 0) {
						break;
					}
					depth--;
				} else if (token == FDT_END) {
					off = 0;
				} else {
					off = skip_token(fdt, off);
				}
			}
			*cursor = off != 0 ? off : FDT_DONE;
			return (int)child;
		}
		if (token == FDT_END_NODE || token == FDT_END) {
			break;
		}
		off = skip_token(fdt, off);
	}
	*cursor = FDT_DONE;
	return -1;
}

int fdt_child(const struct fdt *fdt, int parent, const char *name)
{
	uint32_t cursor = 0;
	int node;

	while ((node = fdt_children(fdt, parent, &cursor)) >= 0) {
		if (string_equal(fdt_name(fdt, node), name)) {
			return node;
		}
	}
	return -1;
}

int fdt_path(const struct fdt *fdt, const char *path)
{
	char name[FDT_NAME_MAX];
	int node = fdt_root(fdt);

	while (node >= 0 && *path != '\0') {
		unsigned int i = 0;

		if (*path != '/') {
			return -1;
		}
		path++;
		while (path[i] != '\0' && path[i] != '/' && i < sizeof(name) - 1u) {
			name[i] = path[i];
			i++;
		}
		if (path[i] != '\0' && path[i] != '/') {
			return -1;
		}
		name[i] = '\0';
		if (i == 0) {
			break; /* trailing slash */
		}
		node = fdt_child(fdt, node, name);
		path += i;
	}
	return node;
}

/* NUL-terminated string in the strings block, or 0. */
static const char *string_at(const struct fdt *fdt, uint32_t offset)
{
	const uint8_t *end = fdt->blob + fdt->size;
	const uint8_t *p = fdt->blob + fdt->off_strings + offset;

	if (offset > fdt->size || fdt->off_strings + offset > fdt->size) {
		return 0;
	}
	while (p < end && *p != 0) {
		p++;
	}
	return p < end ? (const char *)(fdt->blob + fdt->off_strings + offset) : 0;
}

int fdt_prop(const struct fdt *fdt, int node, const char *name, struct fdt_prop *prop)
{
	uint32_t off;
	uint32_t depth = 0;
	uint32_t token;

	if (node < 0) {
		return 0;
	}
	off = node_body(fdt, (uint32_t)node);
	while (off != 0 && fits(fdt, off, 4)) {
		token = get32(fdt, off);
		if (token == FDT_END) {
			return 0;
		}
		if (token == FDT_END_NODE) {
			if (depth == 0) {
				return 0;
			}
			depth--;
		} else if (token == FDT_BEGIN_NODE) {
			depth++;
		} else if (token == FDT_PROP && depth == 0) {
			const char *pname;
			uint32_t len;

			if (!fits(fdt, off + 4u, 8u)) {
				return 0;
			}
			len = get32(fdt, off + 4u);
			pname = string_at(fdt, get32(fdt, off + 8u));
			if (pname == 0 || !fits(fdt, off + 12u, len)) {
				return 0;
			}
			if (string_equal(pname, name)) {
				prop->data = fdt->blob + off + 12u;
				prop->len = (int)len;
				return 1;
			}
		}
		off = skip_token(fdt, off);
	}
	return 0;
}

uint32_t fdt_cells(const struct fdt *fdt, int node, const char *name, uint32_t dflt)
{
	struct fdt_prop prop;

	if (fdt_prop(fdt, node, name, &prop) == 0 || prop.len != 4) {
		return dflt;
	}
	return get32(fdt, prop_offset(fdt, &prop));
}

int fdt_regions(const struct fdt *fdt, int node, const char *name, struct fdt_region *out, int max,
		uint32_t address_cells, uint32_t size_cells)
{
	struct fdt_prop prop;
	uint32_t base;
	uint32_t stride;
	uint32_t off;
	int count = 0;

	if (fdt_prop(fdt, node, name, &prop) == 0 || address_cells < 1u || address_cells > 2u ||
	    size_cells < 1u || size_cells > 2u) {
		return 0;
	}
	base = prop_offset(fdt, &prop);
	stride = 4u * (address_cells + size_cells);
	for (off = 0; off + stride <= (uint32_t)prop.len && count < max; off += stride) {
		uint64_t address = read_cells(fdt, base + off, address_cells);
		uint64_t size = read_cells(fdt, base + off + 4u * address_cells, size_cells);

		out[count].start = address;
		out[count].size = size;
		count++;
	}
	return count;
}

int fdt_initrd(const struct fdt *fdt, struct fdt_region *out)
{
	struct fdt_prop start;
	struct fdt_prop end;
	uint32_t cells;
	int node = fdt_path(fdt, "/chosen");

	if (node < 0) {
		return 0;
	}
	cells = fdt_cells(fdt, fdt_root(fdt), "#address-cells", 2);
	if (cells < 1u || cells > 2u || fdt_prop(fdt, node, "linux,initrd-start", &start) == 0 ||
	    fdt_prop(fdt, node, "linux,initrd-end", &end) == 0 ||
	    (uint32_t)start.len != 4u * cells || (uint32_t)end.len != 4u * cells) {
		return 0;
	}
	out->start = read_cells(fdt, prop_offset(fdt, &start), cells);
	out->size = read_cells(fdt, prop_offset(fdt, &end), cells) - out->start;
	return out->size > 0 && out->size < FDT_MAX_SIZE;
}

int fdt_reserved(const struct fdt *fdt, struct fdt_region *out, int max)
{
	uint32_t off = get32(fdt, 16);
	int count = 0;

	while (fits(fdt, off, 16) && count < max) {
		uint64_t address = ((uint64_t)get32(fdt, off) << 32) | get32(fdt, off + 4u);
		uint64_t size = ((uint64_t)get32(fdt, off + 8u) << 32) | get32(fdt, off + 12u);

		if (address == 0 && size == 0) {
			break;
		}
		out[count].start = address;
		out[count].size = size;
		count++;
		off += 16u;
	}
	return count;
}

/* Prints "label: 0xstart+0xsize" lines; the first one gets the label. */
static void report_regions(const char *label, const struct fdt_region *regions, int count)
{
	int i;

	for (i = 0; i < count; i++) {
		pl011_puts(PL011_BASE, i == 0 ? label : "         ");
		pl011_put_hex(PL011_BASE, (uintptr_t)regions[i].start);
		pl011_puts(PL011_BASE, "+");
		pl011_put_hex(PL011_BASE, (uintptr_t)regions[i].size);
		pl011_puts(PL011_BASE, "\n");
	}
}

static void report_string(const char *label, const struct fdt_prop *prop)
{
	char text[129];
	int i;

	for (i = 0; i < prop->len && i < (int)sizeof(text) - 1; i++) {
		text[i] = (char)prop->data[i];
	}
	text[i] = '\0';
	pl011_puts(PL011_BASE, label);
	pl011_puts(PL011_BASE, text);
	pl011_puts(PL011_BASE, "\n");
}

void fdt_report(const struct fdt *fdt)
{
	struct fdt_region regions[FDT_MAX_BANKS];
	struct fdt_prop prop;
	uint32_t address_cells;
	uint32_t size_cells;
	uint32_t cursor = 0;
	int root = fdt_root(fdt);
	int node;
	int child;
	int count;

	if (root < 0) {
		pl011_puts(PL011_BASE, "fdt:     no root node\n");
		return;
	}
	if (fdt_prop(fdt, root, "model", &prop) != 0) {
		report_string("fdt:     model ", &prop);
	}
	address_cells = fdt_cells(fdt, root, "#address-cells", 2);
	size_cells = fdt_cells(fdt, root, "#size-cells", 1);

	/* The memory node is the root child whose device_type is "memory". */
	while ((node = fdt_children(fdt, root, &cursor)) >= 0) {
		if (fdt_prop(fdt, node, "device_type", &prop) == 0 || prop.len != 7 ||
		    string_equal((const char *)prop.data, "memory") == 0) {
			continue;
		}
		count = fdt_regions(fdt, node, "reg", regions, FDT_MAX_BANKS,
				    fdt_cells(fdt, node, "#address-cells", address_cells),
				    fdt_cells(fdt, node, "#size-cells", size_cells));
		report_regions("fdt:     memory ", regions, count);
	}

	/* Every /reserved-memory child with a reg property is off limits. */
	node = fdt_path(fdt, "/reserved-memory");
	if (node >= 0) {
		cursor = 0;
		while ((child = fdt_children(fdt, node, &cursor)) >= 0) {
			count = fdt_regions(fdt, child, "reg", regions, FDT_MAX_BANKS,
					    fdt_cells(fdt, node, "#address-cells", address_cells),
					    fdt_cells(fdt, node, "#size-cells", size_cells));
			report_regions("fdt:     reserved ", regions, count);
		}
	}

	count = fdt_reserved(fdt, regions, FDT_MAX_BANKS);
	report_regions("fdt:     memreserve ", regions, count);

	child = fdt_path(fdt, "/chosen");
	if (child >= 0 && fdt_prop(fdt, child, "bootargs", &prop) != 0) {
		report_string("fdt:     bootargs ", &prop);
	}
}
