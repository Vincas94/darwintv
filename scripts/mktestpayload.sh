#!/usr/bin/env bash
set -euo pipefail

# Builds build/test-payload.bin: a tiny program that prints the state the
# bootloader handed control in, packed exactly like an XNU kernel. Load it
# under QEMU with:
#   make qemu BOARD=qemu-virt-dtb QEMU_EXTRA="-initrd build/test-payload.bin"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}"
OUT="$ROOT/build/testpayload"
# Payload virt_base (tools/payload/payload.py): the stub is linked there and
# the bootloader runs it from phys_base + 16 KiB with the MMU off.
VIRT_BASE=0xfffffff006000000
# The QEMU virt machine has its RAM at 0x40000000: the kernel window starts
# 32 MiB above it, like the Pi 5 layout (loader below, kernel above).
PHYS_BASE=0x40200000

CFLAGS=(-std=c11 -O2 -g -Wall -Wextra -Werror -ffreestanding -fno-stack-protector
	-fno-pic -fno-pie -mgeneral-regs-only -mstrict-align -DBOARD_QEMU_VIRT_DTB
	-I"$ROOT/bootloader/include")

mkdir -p "$OUT"
"${CROSS_COMPILE}gcc" "${CFLAGS[@]}" -c "$ROOT/bootloader/test/stub.S" -o "$OUT/stub_start.o"
"${CROSS_COMPILE}gcc" "${CFLAGS[@]}" -c "$ROOT/bootloader/test/stub.c" -o "$OUT/stub_main.o"
"${CROSS_COMPILE}gcc" "${CFLAGS[@]}" -c "$ROOT/bootloader/src/adt.c" -o "$OUT/adt.o"
"${CROSS_COMPILE}gcc" "${CFLAGS[@]}" -c "$ROOT/bootloader/src/pl011.c" -o "$OUT/pl011.o"
"${CROSS_COMPILE}gcc" -T "$ROOT/bootloader/test/linker.ld" -nostdlib -nostartfiles \
	-Wl,--build-id=none -Wl,--defsym=VIRT_BASE="$VIRT_BASE" \
	"$OUT/stub_start.o" "$OUT/stub_main.o" "$OUT/adt.o" "$OUT/pl011.o" -o "$OUT/stub.elf"
"${CROSS_COMPILE}objcopy" -O binary "$OUT/stub.elf" "$OUT/stub.bin"

cd "$ROOT"
PYTHONPATH="$ROOT" python3 - "$OUT" "$VIRT_BASE" <<'PY'
import pathlib
import sys

from tools.payload.macho import wrap_flat

out, virt_base = pathlib.Path(sys.argv[1]), int(sys.argv[2], 16)
flat = (out / "stub.bin").read_bytes()
(out / "stub.macho").write_bytes(wrap_flat(flat, vmaddr=virt_base, entry=virt_base))
print(f"stub.bin {len(flat)} bytes at 0x{virt_base:x}")
PY
PYTHONPATH="$ROOT" python3 -m tools.payload pack --kernel "$OUT/stub.macho" \
	--phys-base "$PHYS_BASE" --out "$ROOT/build/test-payload.bin"
