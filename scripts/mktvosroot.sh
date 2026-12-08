#!/usr/bin/env bash
# mktvosroot.sh: a pruned copy of the system volume of tvOS on a case-sensitive HFS+ volume, the
# raw image of the RAM-disk root that scripts/boot-tvos-qemu.sh boots.
#
#   scripts/mktvosroot.sh [-s SIZE] -o IMAGE MOUNTPOINT_OF_THE_VOLUME
#
# A plain user copies it, so every file is owned by that user: the kernel takes the two
# consequences (patches 0044 and 0046), and an image made with root's account is the clean answer
# (docs/open-questions.md, Q60).  Left out: the frameworks, whose code is in the shared cache; the
# symbol file of the cache, for debuggers alone; and data no boot needs.  What only root may read
# is left out too, and the count is printed.
#
# macOS only.  The system volume of the IPSW is mounted read-only (docs/ipsw.md), outside the
# repository, and the image stays outside it as well: nothing of Apple's enters git.
#
#   SIZE   the volume size, as hdiutil takes it (2500m)

set -euo pipefail

usage() {
	echo "usage: $0 [-s SIZE] -o IMAGE MOUNTPOINT_OF_THE_VOLUME" >&2
	exit 2
}

size=2500m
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
[ -d "$src" ] || {
	echo "$0: $src: not a directory" >&2
	exit 1
}
src=$(cd "$src" && pwd)
out=$(cd "$(dirname "$out")" && pwd)/$(basename "$out")

work=$(mktemp -d)
dev=
cleanup() {
	if [ -n "$dev" ]; then
		hdiutil detach "$dev" -quiet >/dev/null 2>&1 || true
	fi
	rm -rf "$work"
}
trap cleanup EXIT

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

# rsync answers 23 when it could not read something: the copy goes on, and its errors name
# what was missed.
rsync_status=0
rsync -a \
	--exclude '/.fseventsd/' --exclude '/.Trashes/' --exclude '/.Spotlight-V100/' \
	--exclude '/System/Library/Frameworks/' \
	--exclude '/System/Library/PrivateFrameworks/' \
	--exclude '/System/Library/SpellingKeyboardSpeechModels/' \
	--exclude '/System/Library/Fonts/' \
	--exclude '/System/Library/LinguisticData/' \
	--exclude '/System/Library/PreinstalledAssetsV2/' \
	--exclude '/System/Library/Audio/' \
	--exclude '/System/Library/Photos/' \
	--exclude '/System/Library/Assistant/' \
	--exclude '/System/Library/ScreenReader/' \
	--exclude '/System/Library/OnBoardingBundles/' \
	--exclude '/System/Library/UserNotifications/' \
	--exclude '/System/Library/Caches/com.apple.dyld/*.symbols' \
	"$src"/ "$mnt"/ || rsync_status=$?
[ "$rsync_status" -eq 0 ] || echo "rsync exit $rsync_status: unreadable entries skipped"
find "$mnt" -name '._*' -delete

sync
echo "copied $(date +%H:%M:%S): $(df -h "$mnt" | tail -1 | awk '{print $3}') on the volume, $(find "$mnt" | wc -l | tr -d ' ') entries"
diskutil unmount "$dev" >/dev/null
hdiutil detach "$dev" -quiet
dev=

mv "$work/root.dmg" "$out"
echo "$out: $(stat -f %z "$out") bytes, at $(date +%H:%M:%S)"
