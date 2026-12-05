#ifndef DARWINTV_BOOT_H
#define DARWINTV_BOOT_H

#include <stdint.h>

struct fdt;
struct payload_info;

/* Copies the kernel, patches the ADT, builds boot_args and jumps to XNU. */
void boot_handoff(const struct fdt *fdt, uint64_t dtb, const struct payload_info *info)
    __attribute__((noreturn));

#endif /* DARWINTV_BOOT_H */
