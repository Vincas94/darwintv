#ifndef DARWINTV_ADT_H
#define DARWINTV_ADT_H

#include <stdint.h>

/*
 * Walker for the Apple device tree the payload carries (tools/adt/adt.py):
 *   node  { u32 nprops, u32 nchildren, prop props[nprops], node children [...] }
 *   prop  { char name[32], u32 length, u8 value[length], padding to 4 bytes }
 * Each node's first property is "name".
 */

/* Value of a property, or 0. path is "/chosen" or "/cpus/cpu0". */
uint8_t *adt_prop(uint8_t *adt, const char *path, const char *name, int *len);
/* Writes a little-endian u64 property in place; returns 1 on success. */
int adt_put_u64(uint8_t *adt, const char *path, const char *name, uint64_t value);
/* Writes a little-endian u32 property in place; returns 1 on success. */
int adt_put_u32(uint8_t *adt, const char *path, const char *name, uint32_t value);

#endif /* DARWINTV_ADT_H */
