#!/usr/bin/env bash
# tvosroot-mount-shim.sh: the boot task of launchd answered on a root of tvOS (Q70).
#
#   scripts/tvosroot-mount-shim.sh [--program FILE] [--check | --remove] MOUNTPOINT_OF_THE_ROOT
#
# On a root that is a block device, launchd runs its boot tasks, and `/sbin/mount -P 1` as
# pid 3 exits non-zero: the kernel panics (docs/facts.md, "The disk of DarwinTV and its
# driver").  A program of ours answers it, installed where Apple's mount stands:
#
#   sbin/mount   answers 0 to -P alone, and gives every other call to Apple's mount
#
# Apple's mount is renamed mount.real, so that --remove puts it back.  Apple's fsck, the
# first boot task, passes by itself and stays.  tvOS 16.6 has no shell (/bin holds df and ps
# alone), so the answer is a program, a static executable built by `make -C tools/init shim`,
# not a script.
#
# launchd reads the identifier of the signature of a boot task and stops the machine when it
# is not Apple's: the program is signed ad hoc as `com.apple.mount` by the build.
#
# The idea is that of the OnePlus Pad 2 Pro port of macOS
# (yzddmr6/onepluspad-2pro-macos, image/system-template.sh, BSD-2-Clause-Patent): two shell
# scripts that answer 0.  Read and rewritten; nothing of it is copied.
#
# The root is a copy of tvOS mounted on this Mac: the SD card of the bench, or an image.
# Only sbin/mount is touched.  Nothing is written elsewhere, and no state of tvOS is.
#
#   --program FILE  the program to install (default: tools/init/dtv-shim-mount, beside this
#                   script)
#   --check         print the state of the root and change nothing: exit 0 when in place,
#                   1 when absent, 2 when a conflict
#   --remove        put Apple's file back
#   (none)          install the program
#
# macOS only (plutil).  Exit 2 on a refusal: a root that is not tvOS, a file that is neither
# Apple's nor ours.

set -euo pipefail

usage() {
	echo "usage: $0 [--program FILE] [--check | --remove] MOUNTPOINT_OF_THE_ROOT" >&2
	exit 2
}

here=$(cd "$(dirname "$0")" && pwd)
program=$here/../tools/init/dtv-shim-mount
mode=install

while [ $# -gt 0 ]; do
	case "$1" in
	--program)
		[ $# -ge 2 ] || usage
		program=$2
		shift 2
		;;
	--check | --remove)
		mode=${1#--}
		shift
		;;
	-*) usage ;;
	*) break ;;
	esac
done
[ $# -eq 1 ] || usage
root=$1

refuse() {
	echo "$(basename "$0"): $root: $*" >&2
	exit 2
}

# Not the root of this Mac: it has a sbin/mount too.
[ -n "$root" ] && [ "$root" != / ] || refuse "not a root of tvOS"
[ -d "$root" ] || refuse "not a directory"
resolved=$(cd "$root" && pwd -P)
[ "$resolved" != / ] || refuse "not a root of tvOS"
[ -f "$root/sbin/launchd" ] || refuse "not a root of tvOS: no sbin/launchd"
plist=$root/System/Library/CoreServices/SystemVersion.plist
[ -f "$plist" ] || refuse "not a root of tvOS: no $plist"
product=$(/usr/bin/plutil -extract ProductName raw -o - "$plist" 2>/dev/null) || product=
[ "$product" = "Apple TVOS" ] || refuse "not a root of tvOS: SystemVersion.plist names '$product'"
[ -f "$program" ] || refuse "no program at $program (make -C tools/init shim)"

# is_mach_o FILE: a Mach-O executable or a fat one, as the programs of Apple's are
# (mach-o/loader.h, the magic numbers in the order of the bytes on the disk).
is_mach_o() {
	local magic
	[ -f "$1" ] && [ ! -L "$1" ] || return 1
	magic=$(od -An -tx1 -N4 "$1" | tr -d ' \n')
	case "$magic" in
	cffaedfe | cefaedfe | cafebabe | bebafeca | bfbafeca) return 0 ;;
	esac
	return 1
}

# state_of: "in place" (Apple's file is beside ours, ours is the program given), "absent"
# (Apple's file stands, no .real), or "conflict" (anything else).
state_of() {
	local file=$root/sbin/mount real=$root/sbin/mount.real
	if [ -f "$real" ]; then
		if [ -f "$file" ] && cmp -s "$file" "$program"; then
			echo "in place"
		else
			echo "conflict"
		fi
	elif [ -f "$file" ] && is_mach_o "$file" && ! cmp -s "$file" "$program"; then
		echo "absent"
	else
		echo "conflict"
	fi
}

state=$(state_of)
[ "$mode" = check ] && echo "sbin/mount: $state"

# A root in place has nothing to install, one absent nothing to remove; any other
# state is a conflict: a file is beside the .real, and is not the program given.
if [ "$state" = "in place" ]; then
	[ "$mode" != install ] || exit 0
elif [ "$state" = "absent" ]; then
	[ "$mode" != remove ] || exit 0
else
	refuse "neither absent nor in place: sbin/mount.real is beside a file that is not the program given, or sbin/mount is not a program of Apple's"
fi

case "$mode" in
check)
	if [ "$state" = "in place" ]; then
		exit 0
	fi
	exit 1
	;;
install)
	[ ! -e "$root/sbin/mount.real" ] || refuse "sbin/mount.real exists"
	mv "$root/sbin/mount" "$root/sbin/mount.real"
	cp "$program" "$root/sbin/mount"
	chmod 755 "$root/sbin/mount"
	echo "sbin/mount: a program of DarwinTV answers; Apple's is sbin/mount.real"
	;;
remove)
	rm "$root/sbin/mount"
	mv "$root/sbin/mount.real" "$root/sbin/mount"
	echo "sbin/mount: Apple's file back"
	;;
esac
