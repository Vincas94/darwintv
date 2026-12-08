#!/usr/bin/env bash
# tvosroot-card-metal.sh: install or remove DarwinTV's Metal device on the SD card of the bench.
#
#   scripts/tvosroot-card-metal.sh [--bundle DIR] [--library FILE] [--remove] [--dry-run]
#
# Run as the plain user (no sudo: macOS mounts the card with its owners ignored, so a plain user
# can write it).  Copies DtvMetal.bundle to /Volumes/TVOS/System/Library/Extensions/DtvMetal.bundle
# (replacing any existing copy) and libdtv-air.dylib to /Volumes/TVOS/usr/local/lib/libdtv-air.dylib,
# signs both copies ad hoc, syncs, and prints what is now on the card.  With --remove, deletes the
# bundle and the library from the card and syncs.
#
# No launchd job is involved (the kernel publishes the bundle's names with the boot argument
# dtvmetal=2).
#
# Every external command is bounded in time by a perl alarm: the card reader of the bench once
# froze and hung the Mac.  This script never unmounts or ejects the card.
#
#   --bundle DIR    DtvMetal.bundle directory to copy (default: build/gpu/metal/DtvMetal.bundle)
#   --library FILE  Mach-O arm64 dylib to copy (default: build/gpu/libdtv-air.dylib)
#   --remove        delete DtvMetal.bundle and libdtv-air.dylib from the card and sync
#   --dry-run       say what would be done and write nothing
#   --help          print this usage and exit 0
#
# macOS only (ditto, file, codesign, shasum, stat, perl).  Exit 2 on a usage error or a refusal,
# 1 on a failure, 0 otherwise.

set -euo pipefail

name=${0##*/}

usage() {
	echo "usage: $name [--bundle DIR] [--library FILE] [--remove] [--dry-run]" >&2
	exit 2
}

print_usage() {
	cat <<EOF
usage: $name [--bundle DIR] [--library FILE] [--remove] [--dry-run]

Install (or remove) DarwinTV's Metal device bundle and AIR library on the SD card
of the HIL bench (/Volumes/TVOS) as a plain user.  Never unmounts or ejects the card.

  --bundle DIR    DtvMetal.bundle directory (default: build/gpu/metal/DtvMetal.bundle)
  --library FILE  Mach-O arm64 dylib (default: build/gpu/libdtv-air.dylib)
  --remove        delete the bundle and library from the card and sync
  --dry-run       print what would be done without writing anything
  --help          print this usage and exit 0
EOF
}

bundle=
bundle_set=0
library=
library_set=0
remove=0
dry_run=0

while [ $# -gt 0 ]; do
	case "$1" in
	--help)
		print_usage
		exit 0
		;;
	--bundle)
		[ $# -ge 2 ] || usage
		bundle=$2
		bundle_set=1
		shift 2
		;;
	--library)
		[ $# -ge 2 ] || usage
		library=$2
		library_set=1
		shift 2
		;;
	--remove)
		remove=1
		shift
		;;
	--dry-run)
		dry_run=1
		shift
		;;
	*)
		usage
		;;
	esac
done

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

validate_bundle() {
	[ -n "$bundle" ] || refuse "--bundle requires a non-empty path"
	[ -d "$bundle" ] || refuse "bundle directory not found: $bundle"
	bundle=$(cd -- "$bundle" && pwd -P) ||
		refuse "cannot resolve bundle directory: $bundle"
	local bundle_bin=$bundle/DtvMetal
	[ -f "$bundle_bin" ] || refuse "bundle binary not found: $bundle_bin"
	[ -f "$bundle/Info.plist" ] || refuse "bundle Info.plist not found: $bundle/Info.plist"
	local file_desc
	file_desc=$(bounded 30 /usr/bin/file -b -- "$bundle_bin") ||
		fail "file failed on $bundle_bin"
	if ! printf '%s\n' "$file_desc" |
		bounded 10 /usr/bin/grep -Eq 'Mach-O 64-bit bundle arm64($|[^A-Za-z0-9_])'; then
		refuse "$bundle_bin is not a Mach-O 64-bit bundle arm64 ($file_desc)"
	fi
}

validate_library() {
	[ -n "$library" ] || refuse "--library requires a non-empty path"
	[ -f "$library" ] || refuse "library not found: $library"
	local file_desc
	file_desc=$(bounded 30 /usr/bin/file -b -- "$library") ||
		fail "file failed on $library"
	if ! printf '%s\n' "$file_desc" |
		bounded 10 /usr/bin/grep -Eq 'Mach-O 64-bit dynamically linked shared library arm64($|[^A-Za-z0-9_])'; then
		refuse "$library is not a Mach-O 64-bit dynamically linked shared library arm64 ($file_desc)"
	fi
}

# 1. Refuse if run as root.
uid=$(bounded 10 /usr/bin/id -u) || fail "id -u failed"
[ "$uid" -ne 0 ] || refuse "do not run as root (no sudo: run as a plain user)"

# 2. Validate explicitly passed source paths early (before touching the card).
if [ "$remove" -eq 0 ]; then
	if [ "$bundle_set" -eq 1 ]; then
		validate_bundle
	fi
	if [ "$library_set" -eq 1 ]; then
		validate_library
	fi
fi

case "$0" in
*/*) script_dir=${0%/*} ;;
*) script_dir=. ;;
esac
here=$(cd -- "$script_dir" && pwd)
repo=$(cd -- "$here/.." && pwd)

tvos=/Volumes/TVOS
extensions_dir=$tvos/System/Library/Extensions
bundle_target=$extensions_dir/DtvMetal.bundle
bundle_target_bin=$bundle_target/DtvMetal
library_target=$tvos/usr/local/lib/libdtv-air.dylib
library_target_dir=${library_target%/*}

# 3. Refuse unless /Volumes/TVOS is mounted and looks like a tvOS root.
[ -d "$tvos" ] || refuse "$tvos is not mounted: is the SD card of the bench in the reader?"
[ -d "$extensions_dir" ] || refuse "no $extensions_dir: $tvos is not a tvOS root"

# 4. Resolve and check default sources unless --remove.
if [ "$remove" -eq 0 ]; then
	if [ "$bundle_set" -eq 0 ]; then
		bundle=$repo/build/gpu/metal/DtvMetal.bundle
		validate_bundle
	fi
	if [ "$library_set" -eq 0 ]; then
		library=$repo/build/gpu/libdtv-air.dylib
		validate_library
	fi
fi

if [ "$remove" -eq 1 ]; then
	if [ "$dry_run" -eq 1 ]; then
		if [ -e "$bundle_target" ] || [ -L "$bundle_target" ]; then
			echo "[dry-run] would remove $bundle_target"
		else
			echo "[dry-run] $bundle_target not present (no change)"
		fi
		if [ -e "$library_target" ] || [ -L "$library_target" ]; then
			echo "[dry-run] would remove $library_target"
		else
			echo "[dry-run] $library_target not present (no change)"
		fi
		exit 0
	fi

	if [ -e "$bundle_target" ] || [ -L "$bundle_target" ]; then
		bounded 60 /bin/rm -rf -- "$bundle_target" || fail "rm -rf $bundle_target failed"
		echo "removed $bundle_target"
	else
		echo "$bundle_target: not present"
	fi
	if [ -e "$library_target" ] || [ -L "$library_target" ]; then
		bounded 30 /bin/rm -f -- "$library_target" || fail "rm $library_target failed"
		echo "removed $library_target"
	else
		echo "$library_target: not present"
	fi
else
	if [ "$dry_run" -eq 1 ]; then
		if [ -e "$bundle_target" ] || [ -L "$bundle_target" ]; then
			echo "[dry-run] would remove existing $bundle_target"
		fi
		echo "[dry-run] would copy $bundle -> $bundle_target"
		echo "[dry-run] would create $library_target_dir"
		echo "[dry-run] would copy $library -> $library_target (mode 0755)"
		echo "[dry-run] would run codesign --force --sign - $library_target"
		echo "[dry-run] would run codesign --force --sign - $bundle_target"
		exit 0
	fi

	if [ -e "$bundle_target" ] || [ -L "$bundle_target" ]; then
		bounded 60 /bin/rm -rf -- "$bundle_target" || fail "rm -rf $bundle_target failed"
	fi
	bounded 120 /usr/bin/ditto "$bundle" "$bundle_target" ||
		fail "ditto $bundle $bundle_target failed"

	bounded 30 /bin/mkdir -p -- "$library_target_dir" ||
		fail "mkdir -p $library_target_dir failed"
	bounded 60 /bin/cp -f -- "$library" "$library_target" ||
		fail "cp $library $library_target failed"
	bounded 30 /bin/chmod 0755 "$library_target" ||
		fail "chmod 0755 $library_target failed"

	bounded 60 /usr/bin/codesign --force --sign - "$library_target" ||
		fail "codesign failed on $library_target"
	bounded 30 /usr/bin/codesign -dv "$library_target" 2>&1 ||
		fail "codesign -dv failed on $library_target"

	bounded 60 /usr/bin/codesign --force --sign - "$bundle_target" ||
		fail "codesign failed on $bundle_target"
	bounded 30 /usr/bin/codesign -dv "$bundle_target" 2>&1 ||
		fail "codesign -dv failed on $bundle_target"
fi

bounded 120 /bin/sync || fail "sync failed"

echo "== on the card"
if [ -f "$bundle_target_bin" ]; then
	size=$(bounded 30 /usr/bin/stat -f '%z' "$bundle_target_bin") ||
		fail "stat $bundle_target_bin failed"
	sha256=$(bounded 60 /usr/bin/shasum -a 256 "$bundle_target_bin") ||
		fail "shasum $bundle_target_bin failed"
	echo "bundle:  $bundle_target_bin ($size bytes)"
	echo "sha256:  $sha256"
else
	echo "bundle:  $bundle_target_bin (not present)"
fi
if [ -f "$library_target" ]; then
	size=$(bounded 30 /usr/bin/stat -f '%z' "$library_target") ||
		fail "stat $library_target failed"
	sha256=$(bounded 60 /usr/bin/shasum -a 256 "$library_target") ||
		fail "shasum $library_target failed"
	echo "library: $library_target ($size bytes)"
	echo "sha256:  $sha256"
else
	echo "library: $library_target (not present)"
fi
