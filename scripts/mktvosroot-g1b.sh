#!/usr/bin/env bash
# mktvosroot-g1b.sh: the root of gate G1b on the Pi 5, in about 600 MiB: a pruned copy of
# a root of tvOS whose dyld cache keeps what `launchd` and the daemons it starts read.
#
#   scripts/mktvosroot-g1b.sh [-s SIZE] -o IMAGE MOUNTPOINT_OF_A_ROOT
#
# The source is a root made by scripts/mktvosroot.sh, mounted read-only, with the key
# _PanicOnCrash of its jobs renamed (tools/tvosroot/nopanic.py).  The firmware of the Pi 5
# gives a ramdisk about 617 MiB of room behind the payload (docs/facts.md, "The root of tvOS
# from the card"), and the cache of that root is 1.59 GiB.  So, under
# System/Library/Caches/com.apple.dyld:
#
# - nine text subcaches, `.25.dylddata` (the data of the cache, which also carries the tables
#   the kernel maps it by) and `.26.dyldlinkedit` are kept whole and stored compressed
#   (ditto --hfsCompression).  With `.01` or `.23` replaced by a stub, or `.25` or `.26`,
#   `launchd` itself does not start; with any of the other seven replaced, dyld refuses every
#   program but `launchd`: `launchd` starts its jobs through `xpcproxy`, which imports weakly
#   the trampoline of the cryptexes, whose 81 images stand in eight subcaches
#   (HIL_JOURNAL.md, 2026-12-07).
# - `.07`, `.11` and `.19` are stubs: their size, their first 224 KiB (their header and the
#   table of their images) and their code signature, zeros between (tools/tvosroot/dyldstub.py),
#   stored compressed: about 2 % of their size.  The three together leave daemons up.
# - the main file and the twelve small subcaches are copied as they are.
#
# The kernel reads compressed files when it is prelinked with Apple's
# AppleFSCompressionTypeZlib (scripts/build-tvos-qemu.sh, a roots file of two lines).  The
# image made this way boots under QEMU and on the Pi 5, behind a payload, in the file the
# firmware reads from the card: gate G1b (HIL_JOURNAL.md, 2026-12-07, 07:59).
#
# Outside the cache: the files of 1 MiB or less (their programs, /usr/libexec, /usr/sbin,
# /System/Library/LaunchDaemons, the data a first boot reads), each stored compressed when
# that gains room.  Left out: the files over 1 MiB, the applications, the stand-alone
# firmware, the tokenizer, the bundles of the interface.
#
# macOS only.  The image stays outside the repository, like the root it comes from: nothing of
# Apple's enters git.
#
#   SIZE   the volume, as hdiutil takes it (616m, the most the firmware takes)

set -euo pipefail

usage() {
	echo "usage: $0 [-s SIZE] -o IMAGE MOUNTPOINT_OF_A_ROOT" >&2
	exit 2
}

size=616m
out=
while getopts "s:o:h" opt; do
	case "$opt" in
	s) size=$OPTARG ;;
	o) out=$OPTARG ;;
	*) usage ;;
	esac
done
shift $((OPTIND - 1))
[ $# -eq 1 ] && [ -n "$out" ] || usage
src=$1
cache=System/Library/Caches/com.apple.dyld
[ -d "$src/$cache" ] || {
	echo "$0: $src: no dyld cache under it" >&2
	exit 1
}
src=$(cd "$src" && pwd)
out=$(cd "$(dirname "$out")" && pwd)/$(basename "$out")
root=$(cd "$(dirname "$0")/.." && pwd)

# The suffixes of the subcaches kept whole: what follows the dot of their name.
kept="01 03 05 09 13 15 17 21 23 25.dylddata 26.dyldlinkedit"
# The suffixes of the text subcaches replaced by a stub.
stubs="07 11 19"
# What the firmware of the Pi 5 can take behind a payload of 37 MB: 653 MiB in all.
ceiling=$((616 * 1024 * 1024))

work=$(mktemp -d)
dev=
cleanup() {
	if [ -n "$dev" ]; then
		hdiutil detach "$dev" -quiet >/dev/null 2>&1 || true
	fi
	rm -rf "$work"
}
trap cleanup EXIT

used() {
	df -k "$mnt" | tail -1 | awk '{ print $3 }'
}

echo "start $(date +%H:%M:%S)"
hdiutil create -quiet -size "$size" -layout NONE -fs "Case-sensitive Journaled HFS+" \
	-volname TVOS -o "$work/root.dmg"
dev=$(diskutil image attach --noMount "$work/root.dmg" | awk '/^\/dev\// { print $1; exit }')
[ -n "$dev" ] || {
	echo "$0: hdiutil attached no device" >&2
	exit 1
}
mnt=$work/mnt
mkdir "$mnt"
diskutil mount -mountPoint "$mnt" "$dev" >/dev/null

# 1. Outside the cache, through a staging directory.  rsync answers 23 when it could not
# read something: the copy goes on, and its errors name what was missed.
stage=$work/stage
mkdir "$stage"
rsync_status=0
rsync -a \
	--exclude '/.fseventsd/' --exclude '/.Trashes/' --exclude '/.Spotlight-V100/' \
	--exclude "/$cache/" \
	--exclude '/Applications/' \
	--exclude '/System/DriverKit/' \
	--exclude '/System/Library/AccessibilityBundles/' \
	--exclude '/System/Library/PreferenceBundles/' \
	--exclude '/System/Library/TVSystemMenuModules/' \
	--exclude '/System/Library/CoreServices/RawCameraSupport.bundle/' \
	--exclude '/System/Library/CoreServices/VoiceOverTouch.app/' \
	--exclude '/Library/Audio/' \
	--exclude '/usr/standalone/' \
	--exclude '/usr/share/tokenizer/' --exclude '/usr/share/morphun/' \
	--exclude '/usr/share/langid/' \
	"$src"/ "$stage"/ || rsync_status=$?
[ "$rsync_status" -eq 0 ] || echo "rsync exit $rsync_status: unreadable entries skipped"
left_out=$(find "$stage" -type f -size +1048576c -print | wc -l | tr -d ' ')
find "$stage" -type f -size +1048576c -delete

# 2. Onto the volume, every file that gains room stored compressed.
ditto --hfsCompression "$stage"/ "$mnt"/
find "$mnt" -name '._*' -delete
sync
echo "outside the cache: $(( ($(used) + 1023) / 1024 )) MiB, $(find "$mnt" | wc -l | tr -d ' ') entries, $left_out file(s) over 1 MiB left out, $(find "$mnt" -type f -flags +compressed | wc -l | tr -d ' ') stored compressed"

# 3. The cache.
mkdir "$mnt/$cache"
main=$cache/dyld_shared_cache_arm64
cp "$src/$main" "$mnt/$main"
for path in "$src/$main".*; do
	name=${path##*/}
	suffix=${name#dyld_shared_cache_arm64.}
	target=$mnt/$cache/$name
	case " $kept $stubs " in
	*" $suffix "*) ;;
	*)
		cp "$path" "$target"
		continue
		;;
	esac
	case " $stubs " in
	*" $suffix "*)
		(
			cd "$root"
			python3 -m tools.tvosroot.dyldstub "$path" "$work/stub"
		)
		ditto --hfsCompression "$work/stub" "$target"
		echo "$name: a stub, compressed"
		continue
		;;
	esac
	ditto --hfsCompression "$path" "$target"
done
sync
used_kib=$(used)
echo "the cache: $(( (used_kib + 1023) / 1024 )) MiB on the volume in all"

diskutil unmount "$dev" >/dev/null
hdiutil detach "$dev" -quiet
dev=

mv "$work/root.dmg" "$out"
bytes=$(stat -f %z "$out")
echo "$out: $bytes bytes ($((bytes / 1024 / 1024)) MiB), $(( (used_kib + 1023) / 1024 )) MiB of it used, at $(date +%H:%M:%S)"
[ "$bytes" -le "$ceiling" ] || {
	echo "$0: more than $((ceiling / 1024 / 1024)) MiB: behind a payload of 37 MB it does not fit the ramdisk of the Pi 5" >&2
	exit 1
}
