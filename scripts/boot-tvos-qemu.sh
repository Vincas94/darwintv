#!/usr/bin/env bash
# boot-tvos-qemu.sh: boot a payload on a root image under QEMU, the RAM of the guest backed by a
# file.
#
#   scripts/boot-tvos-qemu.sh ROOT.img PAYLOAD NAME [TIMEOUT_S]
#
# QEMU's loader device takes no file over 2 GiB, and a copy by it would double the memory of the
# host.  Here the root is laid once in a sparse file of 4 GiB that backs the whole RAM of the
# guest: the root is at 0x90000000 of the guest, which is 0x50000000 of the file, the RAM of the
# virt machine starting at 0x40000000.  Nothing of it reaches the swap of the host.  The device
# tree carries the range under /reserved-memory for the loader (patch 0039), and the payload
# names the RAM disk (scripts/build-tvos-qemu.sh, whose root size must be the size of the image).
#
# The serial line goes to NAME.log in the work directory (TVOS_WORK, or $TMPDIR/darwintv-tvos).
# QEMU never exits by itself: it is killed four seconds after a panic, or at the timeout, and the
# lines that matter are printed.  The root image must be exactly 0x9C400000 bytes unless the
# payload was packed otherwise.
#
# Needs qemu-system-aarch64 and dtc.

set -euo pipefail

usage() {
	echo "usage: $0 ROOT.img PAYLOAD NAME [TIMEOUT_S]" >&2
	exit 2
}
[ $# -ge 3 ] && [ $# -le 4 ] || usage
rootimg=$1
payload=$2
name=$3
timeout=${4:-60}
root=$(cd "$(dirname "$0")/.." && pwd)
work=${TVOS_WORK:-${TMPDIR:-/tmp}/darwintv-tvos}
ram=$work/ram.img
log=$work/$name.log
mkdir -p "$work"
rootimg=$(cd "$(dirname "$rootimg")" && pwd)/$(basename "$rootimg")
payload=$(cd "$(dirname "$payload")" && pwd)/$(basename "$payload")

size=$(stat -f %z "$rootimg")
if [ $((0x90000000 + size)) -gt $((0x140000000)) ]; then
	echo "$0: $rootimg ends above 0x140000000 ($size bytes)" >&2
	exit 1
fi
echo "root: $(printf '%#x' "$size") bytes, at 0x90000000..$(printf '%#x' "$((0x90000000 + size))")"

# The RAM of the guest: 4 GiB, sparse, written again before every boot, for the guest writes
# its RAM into it.  The root goes at 0x50000000: forty blocks of 32 MiB.
rm -f "$ram"
dd if=/dev/zero of="$ram" bs=1 count=0 seek=4294967296 2>/dev/null
dd if="$rootimg" of="$ram" bs=33554432 seek=40 conv=notrunc 2>/dev/null

# The device tree of the machine, with the range of the root for the loader.
make -C "$root/bootloader" BOARD=qemu-virt-dtb >"$work/loader-build.log" 2>&1
build=$root/bootloader/build/qemu-virt-dtb
qemu-system-aarch64 -M "virt,gic-version=2,dumpdtb=$work/machine.dtb" -m 4G -display none >/dev/null
dtc -I dtb -O dts -o "$work/machine.dts" "$work/machine.dtb" 2>/dev/null
awk -v cells="0x00 0x90000000 0x00 $(printf '0x%x' "$size")" '
	/^\treserved-memory \{$/ { inside = 1 }
	{ print }
	inside && /^\t\tranges;$/ {
		print "\t\tramdisk@90000000 {"
		print "\t\t\treg = <" cells ">;"
		print "\t\t};"
		inside = 0
	}' "$work/machine.dts" > "$work/ramdisk.dts"
dtc -I dts -O dtb -o "$work/ramdisk.dtb" "$work/ramdisk.dts" 2>/dev/null

rm -f "$log"
start=$(date +%s)
qemu-system-aarch64 -M virt,gic-version=2 -cpu cortex-a76 -smp 4 -m 4G \
	-object "memory-backend-file,id=mem,size=4G,mem-path=$ram,share=on" -machine memory-backend=mem \
	-kernel "$build/loader8.img" -initrd "$payload" -dtb "$work/ramdisk.dtb" \
	-serial "file:$log" -display none -monitor none </dev/null >"$work/$name.qemu.out" 2>&1 &
qpid=$!
for ((i = 0; i < timeout; i++)); do
	if LC_ALL=C grep -a -q 'panic(cpu' "$log" 2>/dev/null; then
		sleep 4
		break
	fi
	if ! kill -0 "$qpid" 2>/dev/null; then
		break
	fi
	sleep 1
done
kill "$qpid" 2>/dev/null || true
wait "$qpid" 2>/dev/null || true

if [ ! -s "$log" ]; then
	echo "no serial line: $(head -3 "$work/$name.qemu.out")" >&2
	exit 1
fi
echo "== $name: $(wc -l <"$log" | tr -d ' ') serial lines, $(( $(date +%s) - start )) s under QEMU: $log"
LC_ALL=C grep -a -E 'Darwin Kernel|withheld|reserved ranges|memory device|BSD root|mounted|load_init|amfi:|Successfully spawned|service state: running|crashed|panic\(' "$log" |
	cut -c1-240 | tail -40
