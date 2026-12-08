#!/usr/bin/env bash
# tvosroot-card-owners.sh: give the root on the SD card of the bench its real owners (Q88).
#
#   sudo scripts/tvosroot-card-owners.sh --reference DIR [--apply]
#
# The root of tvOS on the card of the bench (the HFS+ volume `TVOS`, partition 2; `BOOT` is
# partition 1) was copied by a plain user of the Mac, so every record of its catalog says
# 501:20.  Kernel patch 0046 then reports every file of such a root as root's
# (docs/patches.md, 0046), the user `mobile` owns nothing under /private/var/mobile and
# `accountsd` dies of it (docs/facts.md, "Why `accountsd` dies (Q88)").  The tool
# tools/tvosroot/hfsowners.py rewrites the owner and the group of every catalog record of an
# unmounted HFS+ volume, taking them from a reference tree (the system volume of the IPSW
# mounted read-only); on the card it must run on the raw device, which needs root.
#
# Only the catalog of the `TVOS` volume of that card is touched: the tool changes the ownerID
# and groupID fields of catalog records and no other byte, and without --apply it opens the
# device read-only and writes nothing.  The steps:
#
#   1. refuse unless run as root, unless --reference DIR is a directory holding
#      System/Library/CoreServices/SystemVersion.plist, and unless the card of the bench is
#      in the reader: /Volumes/BOOT/README.txt says so and /Volumes/TVOS is mounted;
#   2. read the device of /Volumes/TVOS with `diskutil info -plist` (DeviceIdentifier, e.g.
#      disk9s2) and check that its FilesystemType is hfs;
#   3. `diskutil unmount /Volumes/TVOS`;
#   4. from the repository root, .venv/bin/python -m tools.tvosroot.hfsowners --reference DIR
#      /dev/rDEVICE (a dry run; with --apply, the same again with --apply);
#   5. `fsck_hfs -fn /dev/rDEVICE`, its last line printed;
#   6. `diskutil mount DEVICE`.  On any failure after the unmount, the volume is mounted
#      back before exiting non-zero.
#
# Every external command is bounded in time by a perl alarm: the card reader of the bench
# once froze and hung the Mac.
#
#   --help       print the usage and exit 0
#   --apply      write the owners into the catalog (without it, nothing is written)
#
# macOS only (diskutil, fsck_hfs, plutil, perl).  Exit 2 on a usage error or a refusal,
# 1 on a failure after the unmount, 0 otherwise.

set -euo pipefail

name=${0##*/}

usage() {
	echo "usage: $name --reference DIR [--apply]" >&2
	exit 2
}

print_usage() {
	cat <<EOF
usage: $name --reference DIR [--apply]

Give the root of tvOS on the SD card of the bench (the TVOS volume) its real owners, taken
from the owners of a reference tree (the system volume of the IPSW mounted read-only).

  --reference DIR  a directory holding System/Library/CoreServices/SystemVersion.plist
  --apply          write the owners into the catalog of the raw device; without it the tool
                   only reads (a dry run) and nothing is written
  --help           print this usage and exit 0

Run as root:  sudo $name --reference DIR [--apply]
EOF
}

apply=0
reference=

while [ $# -gt 0 ]; do
	case "$1" in
	--help)
		print_usage
		exit 0
		;;
	--apply)
		apply=1
		shift
		;;
	--reference)
		[ $# -ge 2 ] || usage
		reference=$2
		shift 2
		;;
	*)
		usage
		;;
	esac
done
[ -n "$reference" ] || usage

refuse() {
	echo "$name: $*" >&2
	exit 2
}

fail() {
	echo "$name: $*" >&2
	exit 1
}

# bounded SECONDS cmd...: run cmd, but no longer than SECONDS.  The alarm stays armed across
# the exec, so the command itself is killed when the time is up.
bounded() {
	local seconds=$1
	shift
	/usr/bin/perl -e 'alarm shift; exec @ARGV' "$seconds" "$@"
}

# Root first: the raw device below needs it, and a plain user must not go any further.
[ "$(bounded 10 /usr/bin/id -u)" = 0 ] || refuse "needs root: run me with sudo (id -u is $(bounded 10 /usr/bin/id -u))"

[ -d "$reference" ] || refuse "--reference $reference: not a directory"
plist=$reference/System/Library/CoreServices/SystemVersion.plist
[ -f "$plist" ] || refuse "--reference $reference: no System/Library/CoreServices/SystemVersion.plist"
reference=$(cd "$reference" && pwd -P) || refuse "--reference $reference: cannot be resolved"

boot_readme=/Volumes/BOOT/README.txt
[ -f "$boot_readme" ] || refuse "no $boot_readme: is the SD card of the bench in the reader?"
bounded 30 /usr/bin/grep -qF -- 'DarwinTV — SD card of the HIL bench' "$boot_readme" ||
	refuse "$boot_readme does not name the SD card of the HIL bench"
[ -d /Volumes/TVOS ] || refuse "/Volumes/TVOS is not mounted"

info=$(bounded 60 /usr/sbin/diskutil info -plist /Volumes/TVOS) ||
	refuse "diskutil info -plist /Volumes/TVOS failed"

# plist_value KEY: the raw value of KEY in the plist on stdin.
plist_value() {
	bounded 30 /usr/bin/plutil -extract "$1" raw -o - -
}

device=$(printf '%s\n' "$info" | plist_value DeviceIdentifier 2>/dev/null) ||
	refuse "no DeviceIdentifier in the diskutil info of /Volumes/TVOS"
[ -n "$device" ] || refuse "empty DeviceIdentifier in the diskutil info of /Volumes/TVOS"
fstype=$(printf '%s\n' "$info" | plist_value FilesystemType 2>/dev/null) ||
	refuse "no FilesystemType in the diskutil info of /Volumes/TVOS"
[ "$fstype" = hfs ] || refuse "/Volumes/TVOS ($device) is of type '$fstype', not hfs"

raw=/dev/r$device
[ -c "$raw" ] || refuse "no raw (character) device $raw"

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
python=$repo/.venv/bin/python
[ -x "$python" ] || refuse "no $python (scripts/bootstrap.sh)"

# From here on, any failure must mount the volume back before exiting non-zero.
unmounted=0
on_exit() {
	if [ "$unmounted" -eq 1 ]; then
		if bounded 120 /usr/sbin/diskutil mount "$device" >/dev/null 2>&1; then
			echo "$name: $device mounted back" >&2
		else
			echo "$name: WARNING: $device not mounted back, mount it by hand" >&2
		fi
	fi
}
trap on_exit EXIT

bounded 120 /usr/sbin/diskutil unmount /Volumes/TVOS || fail "diskutil unmount /Volumes/TVOS failed"
unmounted=1
echo "$device: unmounted"

# run_owners [--apply]: the tool of the repository, from the repository root, on the raw device.
run_owners() {
	(cd "$repo" && bounded 900 "$python" -m tools.tvosroot.hfsowners --reference "$reference" "$raw" "$@") ||
		fail "hfsowners $* $raw failed"
}

echo "== dry run: nothing is written"
run_owners
if [ "$apply" = 1 ]; then
	echo "== --apply: writing the owners"
	run_owners --apply
else
	echo "== dry run only: nothing was written (rerun with --apply to write)"
fi

if ! fsck_out=$(bounded 900 /sbin/fsck_hfs -fn "$raw" 2>&1); then
	fail "fsck_hfs -fn $raw failed: $(printf '%s\n' "$fsck_out" | tail -n 1)"
fi
printf '%s\n' "$fsck_out" | tail -n 1

bounded 120 /usr/sbin/diskutil mount "$device" || fail "diskutil mount $device failed"
unmounted=0
echo "$device: mounted back"
