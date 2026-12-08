#!/usr/bin/env bash
# tvosroot-keybag.sh: the system keybag of ours on a root of tvOS (Q94).
#
#   scripts/tvosroot-keybag.sh [--check | --remove] MOUNTPOINT_OF_THE_ROOT
#
# On a root that is a block device, launchd runs `/usr/libexec/keybagd --init` as a boot task.
# keybagd opens /private/var/keybags/systembag.kb; without the file it asks a reboot into
# recovery and the kernel panics (docs/facts.md, "The wall of `keybag` on the board").  Under
# QEMU the file alone passes that boot task, the tree of the guest holding no /defaults
# (docs/facts.md, "The root of the interface by the card"); ios-sweet carries also the property
# /defaults/no-effaceable-storage of the tree (`tools.payload pack --no-effaceable-storage`),
# which the boot of the board will tell apart.  This writes the file:
#
#   private/var/keybags/systembag.kb   an XML plist: one key, `KeyBagKeys`, a data of ours
#
# This is a state of security written into a root of tvOS.  The author chose that road on
# 2026-12-07 (docs/open-questions.md, Q94), after the question was put to him with that warning.
# It is not written on a root without his go for that root.
#
# The form is that of ios-sweet (dipa-studio/ios-sweet, tools/mkiosroot.sh, MIT): read, and the
# bytes of the data are ours.
#
# The root is a copy of tvOS mounted on this Mac: the SD card of the bench, or an image.
# Only private/var/keybags is touched.  Nothing is written elsewhere.
#
#   --check    print the state of the root and change nothing: exit 0 when in place,
#              1 when absent, 2 when a conflict
#   --remove   delete the file of ours, and the directory when it is empty
#   (none)     write the file
#
# macOS only (plutil).  Exit 2 on a refusal: a root that is not tvOS, a file that is not ours.

set -euo pipefail

usage() {
	echo "usage: $0 [--check | --remove] MOUNTPOINT_OF_THE_ROOT" >&2
	exit 2
}

mode=install

while [ $# -gt 0 ]; do
	case "$1" in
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

# Not the root of this Mac: it has a private/var too.
[ -n "$root" ] && [ "$root" != / ] || refuse "not a root of tvOS"
[ -d "$root" ] || refuse "not a directory"
resolved=$(cd "$root" && pwd -P)
[ "$resolved" != / ] || refuse "not a root of tvOS"
[ -f "$root/sbin/launchd" ] || refuse "not a root of tvOS: no sbin/launchd"
plist=$root/System/Library/CoreServices/SystemVersion.plist
[ -f "$plist" ] || refuse "not a root of tvOS: no $plist"
product=$(/usr/bin/plutil -extract ProductName raw -o - "$plist" 2>/dev/null) || product=
[ "$product" = "Apple TVOS" ] || refuse "not a root of tvOS: SystemVersion.plist names '$product'"
[ -d "$root/private/var" ] || refuse "no private/var"
command -v plutil >/dev/null 2>&1 || refuse "plutil is needed (macOS)"

# Eight bytes of ours, "DarwinTV" in base64.  What keybagd does with them is read in the
# rehearsal of Q94: this is no keybag of Apple's.
KEYBAG_KEYS=RGFyd2luVFY=
dir=$root/private/var/keybags
file=$dir/systembag.kb

# keys_of FILE: `KeyBagKeys` in base64 and the number of keys of the plist, or nothing when it
# does not parse or has no such key (a data is printed in base64 by `raw`).
keys_of() {
	local value
	value=$(/usr/bin/plutil -extract KeyBagKeys raw -o - "$1" 2>/dev/null) || return 1
	echo "$value $(/usr/bin/plutil -convert xml1 -o - "$1" 2>/dev/null | grep -c '<key>' || true)"
}

# state_of: "in place" (the file is the plist of ours, alone), "absent" (no file), or
# "conflict" (anything else: a file that is not ours, a link, a directory in its place).
state_of() {
	if [ -L "$dir" ] || { [ -e "$dir" ] && [ ! -d "$dir" ]; }; then
		echo conflict
	elif [ -L "$file" ] || { [ -e "$file" ] && [ ! -f "$file" ]; }; then
		echo conflict
	elif [ ! -e "$file" ]; then
		echo absent
	elif [ "$(keys_of "$file" || true)" = "$KEYBAG_KEYS 1" ]; then
		echo "in place"
	else
		echo conflict
	fi
}

state=$(state_of)
[ "$mode" = check ] && echo "private/var/keybags/systembag.kb: $state"

# A file in place has nothing to be written, none nothing to be removed; any other state is
# a conflict: a file stands there that is not the plist of ours.
if [ "$state" = "in place" ]; then
	[ "$mode" != install ] || exit 0
elif [ "$state" = "absent" ]; then
	[ "$mode" != remove ] || exit 0
else
	refuse "neither absent nor in place: $file is not the plist of ours, or its place is taken"
fi

case "$mode" in
check)
	if [ "$state" = "in place" ]; then
		exit 0
	fi
	exit 1
	;;
install)
	# The directory is created 0700 when absent; one that stands keeps its mode.
	[ -d "$dir" ] || mkdir -m 0700 "$dir"
	(
		umask 077
		cat >"$file" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>KeyBagKeys</key>
	<data>$KEYBAG_KEYS</data>
</dict>
</plist>
EOF
	)
	chmod 0600 "$file"
	echo "private/var/keybags/systembag.kb: the keybag of ours written, 0600"
	;;
remove)
	rm "$file"
	rmdir "$dir" 2>/dev/null || true
	echo "private/var/keybags/systembag.kb: removed"
	;;
esac
